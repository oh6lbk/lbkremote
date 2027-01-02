"""Palvelin: verkkosivu, kirjautuminen, komennot (WebSocket) ja ääni (WebRTC)."""
import argparse
import asyncio
import collections
import hashlib
import hmac
import json
import logging
import os
import pathlib
import re
import secrets
import struct
import time

import numpy as np
from aiohttp import WSMsgType, web
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from aiortc.mediastreams import MediaStreamError

from . import audio, civ, decode, extras, ownnet, renew, scan, trial
from .radio import Radio
from .settings import S, save

log = logging.getLogger('palvelin')
WEB = pathlib.Path(__file__).parent.parent / 'web'
OTHER = S['other_service']      # valinnainen toinen ohjelma, jonka kanssa radio jaetaan
IDLE_S = 180                    # radio palautetaan, kun kukaan ei ole ollut yhteydessä näin pitkään
SESSION_S = 60 * 86400
WIN = os.name == 'nt'
# Windowsissa ulkoisen osoitepalvelimen odotus viivyttäisi äänen alkua 5 s; Tailscale ei tarvitse sitä
RTC = RTCConfiguration(iceServers=[]) if WIN else None


class Pin:
    """PIN tallennetaan vain tiivisteenä. Käyttäjä valitsee sen itse ensimmäisellä kerralla."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.d = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.fails, self.wait_until = 0, 0.0

    @property
    def is_set(self):
        return 'hash' in self.d

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump(self.d, f)
        os.replace(tmp, self.path)

    @staticmethod
    def _hash(pin, salt):
        return hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()

    def choose(self, pin):
        if self.is_set or not (pin.isdigit() and 6 <= len(pin) <= 12):
            return False
        salt = secrets.token_hex(16)
        self.d = {'salt': salt, 'hash': self._hash(pin, salt), 'sessions': {}}
        self._save()
        return True

    def check(self, pin, now=None):
        """True / False / 'lukossa'"""
        now = time.monotonic() if now is None else now
        if now < self.wait_until:
            return 'lukossa'
        ok = self.is_set and hmac.compare_digest(self._hash(pin[:64], self.d['salt']), self.d['hash'])
        self.fails = 0 if ok else self.fails + 1
        if self.fails >= 5:
            self.wait_until = now + min(3600, 60 * 2 ** (self.fails - 5))
        return ok

    def new_session(self):
        token = secrets.token_urlsafe(32)
        now = time.time()
        s = {k: v for k, v in self.d['sessions'].items() if v > now}
        s[hashlib.sha256(token.encode()).hexdigest()] = now + SESSION_S
        self.d['sessions'] = s
        self._save()
        return token

    def valid(self, token):
        end = self.d.get('sessions', {}).get(hashlib.sha256((token or '').encode()).hexdigest(), 0)
        return end > time.time()

    def logout(self, token):
        if self.d.get('sessions', {}).pop(hashlib.sha256((token or '').encode()).hexdigest(), None):
            self._save()


def outside_user(lines):
    """Onko `ss -Htnp` -listassa yhteys muualta: suoraan toisesta laitteesta tai Tailscalen kautta."""
    for line in lines:
        w = line.split()
        if 'tailscaled' in line or len(w) > 3 and not w[3].startswith(('127.', '[::1]', '[::ffff:127.')):
            return True
    return False


class Services:
    """Vaihto toisen ohjelman kanssa: vain yksi ohjaa radiota kerrallaan. Ilman toista ohjelmaa ei tee mitään."""

    async def _run(self, *cmd):
        p = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.DEVNULL)
        out, _ = await p.communicate()
        return p.returncode, out.decode(errors='replace')

    async def other_active(self):
        return bool(OTHER) and (await self._run('systemctl', 'is-active', OTHER))[1].strip() in ('active', 'activating')

    async def other_in_use(self):
        ports = [p for p in S['other_ports'].replace(',', ' ').split() if p.isdigit()]
        if not ports:
            return True             # ei tiedetä, joten kysytään käyttäjältä
        rule = ' or '.join('sport = :%s or dport = :%s' % (p, p) for p in ports)
        code, out = await self._run('sudo', '-n', 'ss', '-Htnp', 'state', 'established', '( %s )' % rule)
        return code != 0 or outside_user(out.splitlines())

    async def stop_other(self):
        return (await self._run('sudo', '-n', 'systemctl', 'stop', OTHER))[0] == 0

    async def start_other(self):
        return not OTHER or (await self._run('sudo', '-n', 'systemctl', 'start', OTHER))[0] == 0

    HALT = {'off': ('/usr/bin/systemctl', 'poweroff'), 'boot': ('/usr/bin/systemctl', 'reboot')}    # samat rivit ovat asennuksen tekemässä sudo-luvassa

    async def may_halt(self, how):
        return (await self._run('sudo', '-n', '-l', *self.HALT[how]))[0] == 0

    async def halt(self, how):
        return (await self._run('sudo', '-n', *self.HALT[how]))[0] == 0

    def restart(self):
        """Lopettaa ohjelman siististi; systemd tai lbk.winrun käynnistää sen heti uudelleen."""
        def stop():
            raise web.GracefulExit
        asyncio.get_running_loop().call_later(0.5, stop)        # ilmoitus ehtii sivuille


class Client:
    def __init__(self, ws):
        self.ws, self.id = ws, secrets.token_hex(4)
        self.pc = self.track = None
        self.boost, self.clean, self.save, self.dx, self.read = 1.0, False, False, False, False
        self.cut = self.loud = 0                                     # leikkautuneet ja kaikki kuuluvat näytteet
        self.amp, self.raw = audio.Limiter(1.0, 0.9), 0.0         # tämän laitteen mikrofonin vahvistus ja puheen huippu
        self.bright, self.tint = audio.Bright(), np.zeros(2)         # tämän laitteen mikrofonin kirkkaus ja puheen sävy lokiin
        self.trying, self.tried = False, []                          # mikrofonin kokeilu: nauhoitus käynnissä, puhe vain muistissa
        self.rec, self.hold_at, self.last_pic, self.last_lvl = None, 0.0, 0.0, 0.0
        self.typed, self.typed_n, self.typed_at = '', 0, 0.0         # kirjoitettu CW: lähettämättä, lähetettyjen määrä
        self.out = collections.deque(maxlen=200)
        self.scope = None
        self.wake = asyncio.Event()

    def send(self, obj):
        self.out.append(json.dumps(obj, separators=(',', ':')))
        self.wake.set()

    def picture(self, data):
        self.scope = data           # vain uusin kuva: hidas verkko ei kerää jonoa
        self.wake.set()

    async def pump(self):
        while True:
            await self.wake.wait()
            self.wake.clear()
            while self.out:
                await self.ws.send_str(self.out.popleft())
            pic, self.scope = self.scope, None
            if pic:
                await self.ws.send_bytes(pic)


def trial_ok(gain, bright, hush):
    return all(type(x) is int for x in (gain, bright, hush)) and 0 <= gain <= 30 and 0 <= bright <= audio.Bright.MAX and hush in audio.Hush.KINDS


LIMITS = {'freq': (30000, 74800000)}
TYPE_WAIT_S = 2.0               # kirjoitettu CW odottaa näin kauan seuraavaa kirjainta ennen kuin lähetys loppuu
SPLIT_MAX = 1000000             # SPLIT pois, jos vastaanotto viedään näin kauas: lähetys ei jää vahingossa toiselle bandille


class Station:
    def __init__(self, services=None, opener=None, rec=None, play=None, idle=IDLE_S, home=None):
        self.sv, self.opener, self.idle = services or Services(), opener, idle
        self.capture, self.playback = audio.Capture(rec), audio.Playback(play)
        self.clients, self.radio, self.loop = {}, None, None
        self.lock = asyncio.Lock()
        home = home or os.path.expanduser('~/.config/lbkremote')
        self.msgs, self.log, self.spots = extras.Messages(home), extras.Log(home), extras.Spots()
        self.updates, self.keeps, self.renewing = extras.Updates(), extras.Keeps(home), False
        self.scan, self.playback.scale = scan.Scan(self), self._speech_scale
        self.msg_task, self.msg_owner = None, None
        self.last_seen, self.last_pic = time.monotonic(), 0.0
        self.tasks, self.tone_task = [], None
        self.cw_heard, self.capture.on_level = [], self._cw_level
        self.quiet_until, self.capture.quiet = 0.0, self._quiet
        self.tape_lock, self.tape_task, self.capture.on_tape = asyncio.Lock(), None, self._tape
        self.cw_past, self.zero_task = collections.deque(maxlen=75), None      # CW-haku: viime äänet
        self.cw_side, self.cw_sure = -1, False                                  # mihin suuntaan viritys siirtää säveltä, onko varmistettu
        self.cw_place = 0                           # taajuus, jolla CW-lukija kuuntelee
        self.reading, self.capture.on_pcm = decode.Listener(self._heard), self._read

    # --- radion otto ja palautus ---
    async def take(self, force=False):
        async with self.lock:
            if self.radio:
                return None
            if await self.sv.other_active():
                if not force and await self.sv.other_in_use():
                    return 'varattu'
                if not await self.sv.stop_other():
                    return 'Toinen radio-ohjelma ei pysähtynyt'
            self.last_seen = time.monotonic()
            call = self.loop.call_soon_threadsafe
            self.radio = Radio(lambda d: call(self._state, d), lambda *a: call(self._scope, *a),
                               lambda w: call(self._event, w), self.opener)
            self.radio.start()
            self.capture.start()
        self.tell_owner()
        return None

    async def give(self, start_other=True):
        async with self.lock:
            r, self.radio = self.radio, None
            if not r:
                return
            await self.scan.stop()
            await self.msg_stop()
            await self.playback.stop()
            await asyncio.to_thread(r.stop)
            await self.capture.stop()
            await self.tape_end()
            if start_other:
                await self.sv.start_other()
        self.tell_owner()

    async def halt(self, c, how):
        """Sammuttaa koko Raspberryn tai käynnistää sen uudelleen. Radio vapautetaan ensin."""
        if self.radio and self.radio.keyer.on:
            why = 'Lähetys on päällä. Lopeta se ensin.'
        elif not await self.sv.may_halt(how):
            why = 'Tähän ei ole lupaa. Päivitä ohjelma Raspberryssä asennuskomennolla.'
        else:
            log.info('sivu %s: Raspberry %s', c.id, how)
            await self.give(start_other=False)
            self.broadcast({'k': 'halt', 'how': how})
            await asyncio.sleep(0.5)                # ilmoitus ehtii sivuille ennen kuin palvelin pysähtyy
            if await self.sv.halt(how):
                return
            self.broadcast({'k': 'halt', 'how': None})
            why = 'Raspberry ei totellut'
        c.send({'k': 'err', 't': why})

    async def renew(self, c, version):
        """Päivittää ohjelman. Radiota voi kuunnella latauksen ajan; se vapautetaan vasta vaihdon hetkellä."""
        def busy():
            if self.radio and (self.radio.keyer.on or self.radio.state.get('tx')):
                return 'Lähetys on päällä. Lopeta se ensin.'
            if any(x is not c for x in self.clients.values()):
                return 'Toinen laite on yhteydessä. Sulje LBKREMOTE siitä ensin.'

        def check():
            if why := busy():
                raise renew.Fail(why)

        u = self.updates
        if self.renewing or not u.can or not u.new or version != u.new:
            return
        self.renewing = True
        try:
            check()
            log.info('sivu %s: päivitys versioon %s', c.id, version)
            self.broadcast({'k': 'renew', 's': 'load'})
            data = await asyncio.to_thread(renew.fetch, version)
            self.broadcast({'k': 'renew', 's': 'try'})
            await asyncio.to_thread(renew.unpack, data)
            await asyncio.to_thread(renew.check, version)
            check()
            await self.give(start_other=False)
            await asyncio.to_thread(renew.swap, version)
            self.broadcast({'k': 'renew', 's': 'boot'})
            self.sv.restart()
        except renew.Fail as e:
            log.info('päivitys: %s (%s)', e, e.__cause__)
            self.renewing = False
            self.broadcast({'k': 'renew', 's': None})
            c.send({'k': 'err', 't': str(e)})
        except BaseException:
            self.renewing = False
            self.broadcast({'k': 'renew', 's': None})
            raise

    def tell_owner(self):
        self.broadcast({'k': 'own', 'on': bool(self.radio)})

    async def watch(self):
        """Palauttaa radion, jos kukaan ei käytä tätä tai toinen ohjelma on käynnistetty muualta."""
        while True:
            await asyncio.sleep(2)
            if self.clients:
                self.last_seen = time.monotonic()
            if not self.radio:
                continue
            try:
                if time.monotonic() - self.last_seen > self.idle:
                    log.info('kukaan ei ole yhteydessä: radio vapautetaan')
                    await self.give()
                elif await self.sv.other_active():
                    log.info('toinen ohjelma käynnistyi: radio vapautetaan sille')
                    await self.give(start_other=False)
            except OSError as e:
                log.warning('valvonta: %s', e)

    async def meters(self):
        n = 0
        while True:
            await asyncio.sleep(0.1)
            n += 1
            if n % 20 == 0:                 # sivu huomaa tästä hiljaa kuolleen yhteyden
                self.broadcast({'k': 'up'})
            if self.clients and self.radio:
                for c in self.clients.values():
                    if not c.save or n % 5 == 0:
                        c.send({'k': 'lvl', 'rx': self.capture.level, 'tx': self.playback.level})

    # --- radiolta ---
    def broadcast(self, obj):
        for c in self.clients.values():
            c.send(obj)

    def tell_dx(self, state):
        for c in self.clients.values():
            if c.dx:
                c.send(state)

    def _state(self, d):
        if 'mem' in d:
            self.broadcast({'k': 'mem', 'm': d['mem']})
        else:
            if 'link' in d and not d['link']:
                asyncio.ensure_future(self.playback.stop())
            if any(k in d for k in civ.SETUP) or d.get('why'):
                log.info('radion asetukset: %s', d)
            self.broadcast({'k': 'st', 'd': d})

    @staticmethod
    def fm_level():
        try:
            return max(10, min(100, int(S['fm_level'])))
        except ValueError:
            return 50

    def _speech_scale(self):
        r = self.radio
        return self.fm_level() / 100 if r and r.state.get('mode') == 'FM' else 1.0

    def _quiet(self):
        r, now = self.radio, time.monotonic()
        if r and r.cw_end and r.keyer.on:
            self.quiet_until = max(self.quiet_until, now + 0.3)
        return now < self.quiet_until

    def _read(self, pcm):
        """CW-lukija kuuntelee vain vastaanottoa ja vain, kun joku haluaa tekstin."""
        r = self.radio
        on = r and r.state.get('mode') in ('CW', 'CW-R') and not r.state.get('tx') and not self._quiet()
        if on:
            self.cw_past.append(pcm)
        else:
            self.cw_past.clear()
        place = (r.state.get('freq') or 0) if on else 0
        if on and abs(place - self.cw_place) > 30:
            self.cw_place = place
            self.reading.fresh()
        if on and any(c.read for c in self.clients.values()):
            self.reading.pitch = r.state.get('pitch') or 600
            self.reading.feed(pcm)
        else:
            self.reading.stop()

    async def _tone(self, pitch, fresh=False, wait=3.0):
        """Kuuluvan CW-aseman sävel; fresh: vain tästä hetkestä eteenpäin tulleesta äänestä."""
        if fresh:
            await asyncio.sleep(0.25)               # taajuuden vaihto ehtii kuulua
            self.cw_past.clear()
        end = time.monotonic() + wait
        while True:
            if len(self.cw_past) >= 50:
                hz = await asyncio.to_thread(decode.tone, np.concatenate(self.cw_past), pitch)
                if hz or time.monotonic() > end:
                    return hz
            elif time.monotonic() > end:
                return None
            await asyncio.sleep(0.15)

    async def zero(self, c, r):
        """Virittää kuuluvan CW-aseman kohdalleen, kuten radion AUTO TUNE."""
        pitch, start, mode = r.state.get('pitch') or 600, r.state.get('freq'), r.state.get('mode')
        hz, place = await self._tone(pitch), start
        if not hz or not start:
            return c.send({'k': 'err', 't': 'CW-asemaa ei kuulu'})
        off = hz - pitch

        def free():                                 # käyttäjä ei ole ehtinyt tehdä muuta
            return r is self.radio and not r.keyer.on and (r.state.get('freq'), r.state.get('mode')) == (place, mode)

        for side in (self.cw_side, -self.cw_side) if abs(off) > 12 else ():
            if not free():
                return
            turn = side * (1 if mode == 'CW' else -1)
            place = round((start + turn * off) / 10) * 10
            r.send(civ.set_freq(place), freq=place)
            hz = await self._tone(pitch, fresh=True)
            if not free():
                return
            left = hz - pitch if hz else None
            if left is not None and abs(left) < abs(off) / 2 + 8 or left is None and self.cw_sure:
                self.cw_side, self.cw_sure = side, left is not None     # jos asema katosi, suunta varmistetaan ensi kerralla
                if left is None:
                    return c.send({'k': 'err', 't': 'Taajuus siirretty, asema ei enää kuulu'})
                if left and abs(left) > 12:
                    place = round((place + turn * left) / 10) * 10
                    r.send(civ.set_freq(place), freq=place)
                break
            # sävel meni poispäin tai katosi: radiossa voi olla valittuna toinen CW-sivunauha
        else:
            if place != start:
                place = start
                r.send(civ.set_freq(start), freq=start)
                return c.send({'k': 'err', 't': 'CW-asemaa ei kuulu'})
        c.send({'k': 'err', 't': 'Asema on kohdallaan'})

    def _heard(self, text, wpm):
        for c in self.clients.values():
            if c.read:
                c.send({'k': 'rd', 't': text, 'w': wpm})

    def _cw_level(self, level):
        """Lokiin radion oma sivuääni CW-lähetyksessä: merkkien (+) ja välien (-) pituudet, ms."""
        r = self.radio
        if r and r.cw_end and r.keyer.on:
            self.cw_heard.append(level)
        elif self.cw_heard:
            h, self.cw_heard = self.cw_heard, []
            runs = [[h[0] > max(h) / 3, 0]]
            for x in h:
                if (x > max(h) / 3) != runs[-1][0]:
                    runs.append([not runs[-1][0], 0])
                runs[-1][1] += 20
            log.info('CW radiosta, huippu %d, alku %s: %s', max(h), h[:25], ' '.join(('+' if a else '-') + str(n) for a, n in runs[:80]))

    def _event(self, why):
        asyncio.ensure_future(self.playback.stop())
        self.broadcast({'k': 'cut', 'why': why})

    def _scope(self, lo, hi, pts):
        now = time.monotonic()
        self.scan.picture(now, lo, hi, pts)
        if now - self.last_pic < 0.06:
            return
        self.last_pic = now
        data = struct.pack('<BII', 1, lo, hi) + pts
        for c in self.clients.values():
            if not c.save or now - c.last_pic > 0.35:
                c.last_pic = now
                c.picture(data)

    # --- selaimelta ---
    async def command(self, c, m):
        a, v = m.get('a'), m.get('v')
        if a == 'take':
            why = await self.take(bool(m.get('force')))
            if why:
                c.send({'k': 'busy'} if why == 'varattu' else {'k': 'err', 't': why})
            return
        if a == 'rtc':
            await self.rtc(c, m)
            return
        if a == 'halt' and v in ('off', 'boot'):
            await self.halt(c, v)
            return
        if a == 'renew' and isinstance(v, str):
            await self.renew(c, v)
            return
        if a == 'mboost' and isinstance(v, (int, float)):
            c.amp.gain = float(max(1.0, min(audio.MAX_BOOST, v)))
            return
        if a == 'mbright' and type(v) is int:
            c.bright.set(v)
            return
        if a == 'trial' and isinstance(v, bool):
            await self.trial(c, v, m)
            return
        if a == 'boost' and isinstance(v, (int, float)):
            c.boost = max(1.0, min(audio.MAX_BOOST, v))
            if c.track:
                c.track.boost = c.boost
            return
        if a == 'clean' and isinstance(v, bool):
            c.clean = v
            if c.track:
                c.track.clean = v
            return
        if a == 'save' and isinstance(v, bool):         # äänen tiivistys vaihtuu, kun sivu avaa ääniyhteyden uudelleen
            c.save = v
            return
        if a == 'read' and isinstance(v, bool):
            c.read = v
            return
        if a == 'dx' and isinstance(v, bool):
            c.dx = v
            if v and self.spots.at:
                c.send(self.spots.state())
            return
        if a == 'mhold':
            c.hold_at = time.monotonic()
            if self.msg_owner == c.id and self.radio and not self.radio.cw_end:
                self.radio.hold(c.id)
            return
        if a in ('cwset', 'rec', 'recend', 'qso', 'qsodel', 'qsos', 'worked'):
            self.note(c, a, v, m)
            return
        if a == 'fmlevel' and type(v) is int and 10 <= v <= 100:
            S['fm_level'] = str(v)              # heti voimaan, myös kesken lähetyksen
            self.broadcast({'k': 'fml', 'v': v})
            await asyncio.to_thread(save, 'fm_level', str(v))
            return
        if a in ('card', 'cool') and WIN:
            await self.card(c, a, v)
            return
        if a in ('keep', 'keepdel'):
            await self.keep(c, a, v)
            return
        if a == 'back':
            log.info('sivu %s palasi: tauko %s s, %s', c.id, int(v) if isinstance(v, (int, float)) else '?',
                     ', '.join(k for k in ('hidden', 'listening', 'loaded', 'discarded') if m.get(k)) or 'näkyvissä')
            return
        if a == 'call' and isinstance(v, str):
            v = v.strip().upper()
            if not re.fullmatch('[A-Z0-9/]{0,12}', v):
                c.send({'k': 'err', 't': 'Kutsumerkki ei kelpaa'})
                return
            await asyncio.to_thread(save, 'callsign', v)
            self.broadcast({'k': 'call', 'call': v})
            return
        r = self.radio
        if not r:
            return
        if a in scan.STOPS or a == 'ptt' and v:
            await self.scan.stop()              # käyttäjän oma säätö tai lähetys lopettaa selauksen
        if self.msg_owner == c.id and (a in ('cw', 'cwkey', 'msgstop') or a == 'ptt' and v):
            await self.msg_stop()               # oma avain tai PTT keskeyttää viestin
            if a in ('ptt', 'msgstop'):
                return
        if a == 'msg':
            self.msg_start(c, r, v)
        elif a == 'type' and isinstance(v, str):
            self.typing(c, r, v, m.get('n'), m.get('go') is True)
        elif a == 'ptt':
            if v:
                await self.key(c, r)
            else:
                await self.unkey(c, r)
        elif a == 'scan':
            why = await self.scan.begin(r, m) if v else await self.scan.stop()
            if why:
                c.send({'k': 'err', 't': why})
        elif a == 'skip':
            self.scan.skip()
        elif a == 'hold':
            r.hold(c.id)
        elif a == 'give':
            await self.give()
        elif a == 'cw' and isinstance(v, str):
            self.cw(c, r, v)
        elif a == 'cwkey':                  # avain painettu: vastaanotto hiljaa jo ennen ensimmäistä merkkiä
            if r.state.get('mode') in ('CW', 'CW-R'):
                self.quiet_until = max(self.quiet_until, time.monotonic() + 1.2)
                if isinstance(v, (int, float)) and v > 0:
                    r.cw_keying(c.id, v / 1000)
        elif a == 'cwlog' and isinstance(v, str):
            log.info('CW puhelin %r', v[:900])
        elif a == 'hush' and v in audio.Hush.KINDS:
            self.playback.hush.kind = v
        elif a == 'wpm' and isinstance(v, int) and 6 <= v <= 48:
            r.send(civ.set_wpm(v), wpm=v)
        elif a == 'tone':
            if not self.tone_task or self.tone_task.done():
                self.tone_task = asyncio.create_task(self.tone(c, r))
        elif a == 'zero' and r.state.get('mode') in ('CW', 'CW-R') and not r.keyer.on:
            if not self.zero_task or self.zero_task.done():
                self.zero_task = asyncio.create_task(self.zero(c, r))
        elif a == 'freq' and isinstance(v, int) and LIMITS['freq'][0] <= v <= LIMITS['freq'][1]:
            if not r.keyer.on:
                if r.state.get('split') and abs(v - r.state.get('tx_freq', v)) > SPLIT_MAX:
                    self.split_off(r)
                r.send(civ.set_freq(v), freq=v)
        elif a == 'split' and isinstance(v, bool) and not r.keyer.on:
            hz = r.state.get('freq')
            if not v:
                self.split_off(r)
            elif hz:
                r.send(*civ.split_on(hz), split=True, tx_freq=hz)
        elif a == 'txfreq' and isinstance(v, int) and LIMITS['freq'][0] <= v <= LIMITS['freq'][1]:
            if not r.keyer.on and r.state.get('split') and abs(v - r.state.get('freq', 0)) <= SPLIT_MAX:
                r.send(civ.set_tx_freq(v), tx_freq=v)
        elif a == 'swap' and not r.keyer.on:
            hz, other = r.state.get('freq'), r.state.get('tx_freq')
            if r.state.get('split') and hz and other:
                r.send(civ.SWAP_VFO, freq=other, tx_freq=hz)
        elif a == 'mode' and v in civ.MODE_CODE:
            if not r.keyer.on:
                data = bool(m.get('data'))
                if r.state.get('split'):        # toinen VFO jäisi vanhalle lähetelajille
                    self.split_off(r)
                fresh = v in ('CW', 'CW-R') and r.state.get('mode') not in ('CW', 'CW-R')
                r.send(*civ.set_mode(v, data), mode=v, data=data)
                if fresh:                       # CW alkaa aina leveimmällä suotimella; kapeamman voi sitten valita
                    r.send(civ.set_filter(v, data, 1), civ.WIDTH_READ, filter=1)
        elif a in civ.LEVELS and isinstance(v, (int, float)):
            v = round(max(0, min(100, v)))
            r.send(civ.set_level(a, v), **{a: v})
        elif a in civ.SWITCHES and isinstance(v, bool):
            r.send(civ.set_switch(a, v), **{a: v})
        elif a == 'fil' and v in (1, 2, 3) and not r.keyer.on:
            if r.state.get('mode'):
                r.send(civ.set_filter(r.state['mode'], r.state.get('data'), v), civ.WIDTH_READ, filter=v)
        elif a == 'front' and v in civ.FRONTS:
            att, amp = civ.FRONTS[v]
            r.send(*civ.set_front(v), att=bool(att), amp=amp)
        elif a == 'agc' and v in (1, 2, 3):
            r.send(civ.set_agc(v), agc=v)
        elif a == 'rit' and v is False:
            r.send(civ.RIT_OFF, rit_on=False)
        elif a == 'rit' and type(v) is int and abs(v) <= 9990:
            r.send(civ.set_rit(v), civ.frame(0x21, 0x01, 1), rit=v, rit_on=True)
        elif a == 'span' and v in civ.SPANS:
            self.scan.span = None               # käyttäjän oma valinta jää voimaan selauksen jälkeen
            r.send(civ.set_span(v), span=v)
        elif a == 'tuner' and v in (0, 1, 2) and not r.keyer.on:
            r.send(civ.frame(0x1C, 0x01, v))
        elif a == 'radio' and isinstance(v, bool) and not r.keyer.on:
            if v:
                r.send(civ.POWER_ON)
            else:
                r.off = True
                r.send(civ.POWER_OFF)
        elif a in ('setup', 'setfix') and not r.keyer.on:
            r.send(*(civ.setup_fix(r.state) if a == 'setfix' else ()), *civ.SETUP_READ)
        elif a == 'mems':
            r.send(*(civ.frame(0x1A, 0x00, *civ.bcd(ch)) for ch in range(1, 100)))
        elif a == 'recall' and isinstance(v, int) and 1 <= v <= 99 and not r.keyer.on:
            # muisti -> VFO, jolloin toistinero ja alaääni tulevat mukana
            if r.state.get('split'):
                self.split_off(r)
            r.send(*civ.recall(v))
        elif a == 'store' and isinstance(v, int) and 1 <= v <= 99 and not r.keyer.on:
            r.send(civ.frame(0x08, *civ.bcd(v)), civ.frame(0x07), civ.frame(0x09),
                   civ.frame(0x1A, 0x00, *civ.bcd(v)))

    async def card(self, c, a, v):
        """Windowsin äänikortit: valinta ja liian suuren kuuntelutason korjaus."""
        m = await audio.winaudio.state()
        if a == 'cool':
            await audio.winaudio.cool()
            await asyncio.to_thread(save, 'audio_fix', '1')
        else:
            key, name = (v or {}).get('key'), (v or {}).get('name')
            if key not in ('audio_in', 'audio_out') or name and name not in m[key]['l']:
                return
            if self.radio and self.radio.keyer.on:
                c.send({'k': 'err', 't': 'Vapauta PTT ensin'})
                return
            await asyncio.to_thread(save, key, name or '')
            if key == 'audio_in' and self.radio:
                await self.capture.stop()
                self.capture.start()
        self.broadcast(await audio.winaudio.state())

    async def keep(self, c, a, v):
        if a == 'keepdel' and isinstance(v, int):
            self.keeps.remove(v)
            self.broadcast(self.keeps.state())
        elif a == 'keep' and v is False:
            await self.tape_end()
        elif a == 'keep' and not self.keeps.tape:
            st = self.radio.state if self.radio else {}
            if not st.get('freq'):
                c.send({'k': 'err', 't': 'Ota ensin radio käyttöön'})
            elif not self.keeps.start(list(self.capture.past), st['freq'], '' if st.get('data') else st.get('mode')):
                c.send({'k': 'err', 't': 'Muistikortilla ei ole tilaa nauhoitukselle'})
            else:
                self.broadcast(self.keeps.now())

    def _tape(self, pcm):
        t = self.keeps.tape
        if t:
            t.add(pcm)
            if t.over and not self.tape_task:
                self.tape_task = asyncio.create_task(self.tape_end())

    async def tape_end(self):
        """Sulkee nauhoituksen. Se jatkuu, vaikka puhelimen yhteys katkeaa, ja loppuu viimeistään, kun radio vapautetaan."""
        async with self.tape_lock:
            t = self.keeps.tape
            if not t:
                return
            s = await asyncio.to_thread(self.keeps.stop)
            self.tape_task = None
        self.broadcast(self.keeps.now())
        self.broadcast(self.keeps.state())
        if t.over == 'vika':
            self.broadcast({'k': 'err', 't': 'Nauhoitus katkesi vikaan'})
        elif not s:
            self.broadcast({'k': 'err', 't': 'Nauhoitus oli liian lyhyt'})
        else:
            self.broadcast({'k': 'kept', 's': s, 'why': t.over})

    # --- viestit ja loki ---
    def note(self, c, a, v, m):
        if a == 'cwset' and v in range(extras.Messages.CW):
            self.msgs.set_cw(v, m.get('t', ''))
            self.broadcast(self.msgs.state())
        elif a == 'rec' and v in range(extras.Messages.VOICE):
            if c.pc and not (self.radio and self.radio.keyer.on):
                c.rec = (v, [])
            else:
                c.send({'k': 'err', 't': 'Paina ensin Kuuntele ja salli mikrofoni'})
        elif a == 'recend' and c.rec:
            (n, blocks), c.rec = c.rec, None
            if v is not False and not self.msgs.set_voice(n, blocks):
                c.send({'k': 'err', 't': 'Nauhoitus oli liian lyhyt'})
            self.broadcast(self.msgs.state())
        elif a == 'qso':
            st = self.radio.state if self.radio else {}
            if not st.get('freq') or not st.get('mode'):
                c.send({'k': 'err', 't': 'Ota ensin radio käyttöön'})
                return
            hz = st.get('tx_freq') if st.get('split') else None
            row = self.log.add(m.get('call', ''), hz or st['freq'], '' if st.get('data') else st['mode'], m.get('sent', ''), m.get('got', ''), m.get('note', ''))
            c.send({'k': 'saved', 'call': row['call']} if row else {'k': 'err', 't': 'Kutsumerkki ei kelpaa'})
            if row:
                self.broadcast(self.log.state())
        elif a == 'qsodel' and isinstance(v, int):
            self.log.remove(v)
            self.broadcast(self.log.state())
        elif a == 'qsos':
            c.send(self.log.state())
        elif a == 'worked':
            c.send(self.log.worked(v))

    def msg_start(self, c, r, n):
        if self.msg_task or r.keyer.on or type(n) is not int:
            return
        cw = r.state.get('mode') in ('CW', 'CW-R')
        if not 0 <= n < (extras.Messages.CW if cw else extras.Messages.VOICE):
            return
        c.hold_at, self.msg_owner = time.monotonic(), c.id
        self.msg_task = asyncio.create_task(self.msg_run(c, r, n, cw))

    def typing(self, c, r, text, n, go):
        """Kirjoitettu CW. text on sivun vielä lähettämätön teksti ja n sivulle ehtineiden kuittausten määrä:
        niiden jälkeen lähteneet merkit ovat vielä tekstin alussa."""
        text = extras.Messages.signs(text[:extras.Messages.TYPED])
        if go:
            if self.msg_task or r.keyer.on or r.state.get('mode') not in ('CW', 'CW-R') or not text.strip():
                return
            c.typed, c.typed_n = text.lstrip(), 0
            c.hold_at, self.msg_owner = time.monotonic(), c.id
            self.msg_task = asyncio.create_task(self.msg_run(c, r, 'type', True))
        elif self.msg_owner == c.id and type(n) is int and 0 <= n <= c.typed_n:
            c.typed = text[c.typed_n - n:]
        c.typed_at = time.monotonic()

    async def msg_run(self, c, r, n, cw):
        """Viesti lähtee vain, kun sivu vahvistaa sen koko ajan: verkkokatko katkaisee sen sekunnissa."""
        try:
            done = False
            self.broadcast({'k': 'msg', 'id': c.id, 'n': n})
            if n == 'type':
                done = await self.msg_typed(c, r)
            else:
                await (self.msg_cw if cw else self.msg_voice)(c, r, n)
        except Exception:
            log.exception('viesti')
        finally:
            r.release(c.id)
            if not cw:
                await self.playback.stop()
            self.msg_task = self.msg_owner = None
            self.broadcast({'k': 'msg', 'id': c.id, 'n': None, 'done': bool(done)})
            self.broadcast({'k': 'who', 'id': None})

    def msg_alive(self, c):
        return c.id in self.clients and time.monotonic() - c.hold_at < 1

    async def msg_cw(self, c, r, n):
        for i, ch in enumerate(self.msgs.cw[n]):
            if not await self.msg_room(c, r, i > 0) or not self.msg_char(c, r, ch):
                return
        await self.msg_end(c, r)

    async def msg_typed(self, c, r):
        """Lähettää tekstiä sitä mukaa kuin sitä kirjoitetaan. Loppuu, kun teksti on lähetetty eikä uutta kirjoiteta."""
        started = False
        while await self.msg_room(c, r, started):
            if c.typed:
                ch, c.typed = c.typed[0], c.typed[1:]
                if not self.msg_char(c, r, ch):
                    return
                c.typed_n += 1
                started = True
            elif started and time.monotonic() - c.typed_at < TYPE_WAIT_S:
                r.cw_keying(c.id, 0.3)
                await asyncio.sleep(0.03)
            else:
                await self.msg_end(c, r)
                return self.msg_alive(c)        # teksti loppui, eikä mikään katkaissut lähetystä
        return False

    async def msg_room(self, c, r, started):
        """Odottaa, että radiolla on enää puoli sekuntia lähetettävää. False: lähetys on katkennut."""
        while started and r.keyer.owner == c.id and self.msg_alive(c) and r.cw_end and r.cw_end - time.monotonic() > 0.5:
            await asyncio.sleep(0.03)
        return self.msg_alive(c) and (not started or r.keyer.owner == c.id)

    @staticmethod
    def msg_char(c, r, ch):
        why = r.cw(c.id, ch, 4 if ch == ' ' else civ.cw_dots(extras.Messages.CODES[ch]))
        c.send({'k': 'err', 't': why} if why else {'k': 'cw', 't': ch})
        return not why

    async def msg_end(self, c, r):
        while r.keyer.owner == c.id and self.msg_alive(c):
            await asyncio.sleep(0.03)

    async def msg_voice(self, c, r, n):
        pcm = await asyncio.to_thread(self.msgs.voice, n)
        if not len(pcm):
            return
        await self.playback.start()
        await asyncio.sleep(audio.OPEN_S)
        why = r.press(c.id)
        if why:
            c.send({'k': 'err', 't': why})
            return
        self.broadcast({'k': 'who', 'id': c.id})
        quiet = np.zeros(int(audio.RATE * (audio.START_MUTE_S + audio.FADE_S)) // audio.BLOCK * audio.BLOCK, np.int16)
        pcm = np.concatenate([quiet, pcm])
        t0 = time.monotonic()
        for i in range(0, len(pcm) - audio.BLOCK + 1, audio.BLOCK):
            if r.keyer.owner != c.id or not self.msg_alive(c):
                return
            self.playback.mic(pcm[i:i + audio.BLOCK])
            await asyncio.sleep(max(0, t0 + i / audio.RATE - time.monotonic()))
        await asyncio.sleep(0.25)               # varasto ehtii radioon

    async def msg_stop(self):
        t = self.msg_task
        if t:
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)

    @staticmethod
    def split_off(r):
        r.send(civ.SPLIT_OFF, split=False)

    async def key(self, c, r):
        if not r.keyer.on:                    # äänireitti auki hiljaisena ennen lähetystä: avauksen napsahdus ei lähde ilmaan
            await self.playback.start()
            await asyncio.sleep(audio.OPEN_S)
        why = r.press(c.id)
        if why:
            if not r.keyer.on:
                await self.playback.stop()
            c.send({'k': 'err', 't': why})
            return
        self.broadcast({'k': 'who', 'id': c.id})

    async def unkey(self, c, r):
        if r.keyer.owner == c.id:
            # viimeinen tavu ehtii matkalta ja varastosta radioon; huonolla verkolla varasto on kasvanut
            await asyncio.sleep(0.25 + 0.02 * max(0, self.playback.hold - 4))
        r.release(c.id)
        if not r.keyer.on:
            if self.playback.p:
                log.info('puhe: mikrofonista %.3f, leikkautuu %.2f %%, vahvistus %.1f, kirkkaus %d, sävy %.1f dB, %s, taso %.2f', c.raw, 100 * c.cut / max(1, c.loud), c.amp.gain, c.bright.db, 10 * np.log10((c.tint[1] + 1) / (c.tint[0] + 1)), r.state.get('mode'), self._speech_scale())
                c.raw, c.cut, c.loud, c.tint = 0.0, 0, 0, np.zeros(2)
                log.info('puhe: huippu %.3f, taustakohina %.4f, vaimennus %d, katkoja %d, varasto %d', self.playback.hush.peak, self.playback.hush.noise, self.playback.hush.kind, self.playback.gaps, self.playback.hold)
            await self.playback.stop()
            self.broadcast({'k': 'who', 'id': None})

    def cw(self, c, r, code):
        """code on yksi merkki pisteinä ja viivoina, tai välilyönti"""
        if r.state.get('mode') not in ('CW', 'CW-R'):
            return
        if code == ' ':
            r.cw_space(c.id)
            c.send({'k': 'cw', 't': ' '})
            return
        if not code or len(code) > 200 or code.strip('.-'):
            return
        sign = civ.MORSE.get(code) or civ.cw_raw(code)
        log.info('CW %s %s', code, sign)
        why = r.cw(c.id, sign, civ.cw_dots(code[:29]))
        c.send({'k': 'err', 't': why} if why else {'k': 'cw', 't': code[:29] if sign[0] == '^' else sign})

    async def tone(self, c, r):
        if r.state.get('mode') != 'FM':
            c.send({'k': 'err', 't': '1750 Hz toimii vain FM:llä'})
            return
        own = not (r.keyer.owner == c.id)
        if own:
            if not r.keyer.on:
                await self.playback.start()
                await asyncio.sleep(audio.OPEN_S)
            why = r.press(c.id + '-aani', 2.0)
            if why:
                if not r.keyer.on:
                    await self.playback.stop()
                c.send({'k': 'err', 't': why})
                return
        try:
            await self.playback.play_tone(1.0)
            await asyncio.sleep(0.2)
        finally:
            if own:
                r.release(c.id + '-aani')
                await self.playback.stop()

    async def rtc(self, c, m):
        if c.pc:
            await self.close_rtc(c)
        pc = c.pc = RTCPeerConnection(RTC)
        c.track = audio.RadioTrack()
        c.track.boost = c.boost
        c.track.clean = c.clean
        sender = pc.addTrack(c.track)
        if c.save:
            try:
                sender._RTCRtpSender__encoder = audio.LowOpus()
            except Exception:                           # kirjasto muuttunut: ääni kulkee silti, vain tiivistämättä
                log.exception('säästötilan ääni')
        self.capture.tracks.add(c.track)

        @pc.on('track')
        def on_track(track):
            asyncio.ensure_future(self.listen_mic(c, track))

        await pc.setRemoteDescription(RTCSessionDescription(m['sdp'], 'offer'))
        await pc.setLocalDescription(await pc.createAnswer())
        c.send({'k': 'rtc', 'sdp': pc.localDescription.sdp})

    async def trial(self, c, on, m):
        """Mikrofonin kokeilu. Puhe ei mene radioon missään vaiheessa."""
        if on:
            if c.pc and not (self.radio and self.radio.keyer.on):
                c.trying, c.tried = True, []
            return
        was, c.trying = c.trying, False
        if not was or m.get('drop'):
            c.tried = []
            return
        now = [m.get(k) for k in 'gbh']
        if not trial_ok(*now):
            return
        pcm = np.concatenate(c.tried) if c.tried else np.zeros(0, np.int16)
        c.tried = [pcm]
        d = await asyncio.to_thread(trial.advise, pcm, *now)
        log.info('mikrofonin kokeilu: nyt %s, %s', now, d)
        c.send({'k': 'trial', **d})

    @staticmethod
    def speech(c, pcm):
        """Hiljaisen (Bluetooth-)mikrofonin vahvistus; oletuksena ääni kulkee koskematta."""
        a = np.abs(pcm.astype(np.int32))
        c.raw = max(c.raw, float(np.max(a)) / 32768 if len(a) else 0.0)
        c.cut, c.loud = c.cut + int(np.sum(a > 32400)), c.loud + int(np.sum(a > 1000))
        if len(a) and np.max(a) > 1000:
            c.tint += audio.balance(pcm)            # mikrofonin oma sävy, ennen kirkastusta
        if c.bright.db:
            pcm = c.bright(pcm)
        return c.amp(pcm) if c.amp.gain > 1 or c.bright.db else pcm

    async def listen_mic(self, c, track):
        try:
            while True:
                f = await track.recv()
                r = self.radio
                tone_on = self.tone_task and not self.tone_task.done()
                if c.rec:
                    if len(c.rec[1]) < extras.Messages.MAX_S * audio.RATE // audio.BLOCK:
                        c.rec[1].append(self.speech(c, audio.to_mono(f)))
                elif r and r.keyer.owner == c.id and not tone_on and not self.msg_task:
                    self.playback.mic(self.speech(c, audio.to_mono(f)))
                elif c.trying and len(c.tried) < trial.MAX_S * audio.RATE // audio.BLOCK:
                    c.tried.append(audio.to_mono(f))
        except MediaStreamError:
            pass

    async def close_rtc(self, c):
        pc, c.pc = c.pc, None
        self.capture.tracks.discard(c.track)
        if pc:
            await pc.close()

    async def leave(self, c):
        self.clients.pop(c.id, None)
        self.last_seen = time.monotonic()
        r = self.radio
        if self.msg_owner == c.id:
            await self.msg_stop()
        if r and r.keyer.owner == c.id:
            r.release(c.id)
            await self.playback.stop()
            self.broadcast({'k': 'who', 'id': None})
        await self.close_rtc(c)


def serve(station, pin, port):
    """Sulkeutuu aina: radio pysäytetään, vaikka siisti sulkeminen keskeytyisi."""
    try:
        app = make_app(station, pin)

        async def own(app):
            station.tasks.append(asyncio.create_task(ownnet.run(S, pin.path.parent, port)))
        app.on_startup.append(own)
        web.run_app(app, host='127.0.0.1', port=port, print=None)
    except Exception:
        log.exception("palvelin")
    finally:
        if station.radio:
            station.radio.stop()
        os._exit(0)


def make_app(station, pin):
    app = web.Application(client_max_size=65536)

    def token(req):
        return req.cookies.get('lbk')

    def same_site(req):
        o = req.headers.get('Origin')
        return o is None or o.split('://', 1)[-1] == req.host

    async def page(req):
        return web.FileResponse(WEB / 'index.html', headers={
            'Cache-Control': 'no-cache', 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'no-referrer',
            'Content-Security-Policy': "default-src 'self'; media-src 'self' blob:; img-src 'self' data:; style-src 'self' 'unsafe-inline'"})

    async def me(req):
        return web.json_response({'set': pin.is_set, 'in': pin.valid(token(req))})

    async def login(req):
        if not same_site(req):
            raise web.HTTPForbidden()
        try:
            d = await req.json()
            code = str(d.get('pin', ''))
        except (ValueError, AttributeError):
            raise web.HTTPBadRequest()
        if not pin.is_set:
            ok = await asyncio.to_thread(pin.choose, code)
        else:
            ok = await asyncio.to_thread(pin.check, code)
        if ok is not True:
            return web.json_response({'ok': False, 'locked': ok == 'lukossa'}, status=403)
        res = web.json_response({'ok': True})
        res.set_cookie('lbk', pin.new_session(), max_age=SESSION_S, httponly=True, samesite='Strict',
                       secure=req.headers.get('X-Forwarded-Proto') == 'https' or req.headers.get('Origin', '').startswith('https://'))
        return res

    async def logout(req):
        if not same_site(req):
            raise web.HTTPForbidden()
        pin.logout(token(req))
        return web.json_response({'ok': True})

    def private(req):
        if not pin.valid(token(req)):
            raise web.HTTPForbidden()

    async def adif(req):
        private(req)
        if req.method == 'GET':
            station.log.copied()
            station.broadcast(station.log.state())
        return web.Response(text=station.log.adif(), content_type='text/plain', charset='utf-8', headers={
            'Content-Disposition': 'attachment; filename="lbkremote-%s.adi"' % time.strftime('%Y%m%d', time.gmtime())})

    async def speech(req):
        private(req)
        n = int(req.match_info['n']) - 1
        pcm = await asyncio.to_thread(station.msgs.voice, n)
        return web.Response(body=audio.wav(pcm), content_type='audio/wav', headers={'Cache-Control': 'no-store'})

    async def tried(req):
        private(req)
        c, q = station.clients.get(req.query.get('c')), [req.query.get(k, '') for k in 'gbh']
        now = [int(x) if x.isascii() and x.isdigit() else None for x in q]
        if not c or c.trying or not c.tried or not trial_ok(*now):
            raise web.HTTPNotFound()
        pcm = await asyncio.to_thread(trial.render, c.tried[0], *now)
        return web.Response(body=audio.wav(pcm, trial.RATE), content_type='audio/wav', headers={'Cache-Control': 'no-store'})

    async def kept(req):
        private(req)
        x = station.keeps.find(int(req.match_info['n']))
        if not x:
            raise web.HTTPNotFound()
        name = 'lbkremote-%s-%dkHz-%s%s' % (time.strftime('%Y%m%d-%H%M', time.gmtime(x[0])), x[1] // 1000, x[2], x[3].suffix)
        return web.FileResponse(x[3], headers={'Cache-Control': 'no-store', 'Content-Type': 'audio/mpeg' if x[3].suffix == '.mp3' else 'audio/wav',
                                               **({'Content-Disposition': 'attachment; filename="%s"' % name} if 'lataa' in req.query else {})})

    async def socket(req):
        if not same_site(req) or not pin.valid(token(req)):
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(heartbeat=5, max_msg_size=65536)
        await ws.prepare(req)
        c = Client(ws)
        station.clients[c.id] = c
        log.info('sivu %s auki', c.id)
        pump = asyncio.create_task(c.pump())
        r = station.radio
        c.send({'k': 'hi', 'id': c.id, 'own': bool(r), 'call': S['callsign'], 'd': dict(r.state) if r else {},
                'mem': list(r.mem.values()) if r else []})
        c.send(station.msgs.state())
        c.send(station.log.state())
        c.send(station.keeps.state())
        c.send(station.keeps.now())
        if WIN:
            c.send(await audio.winaudio.state())
        c.send(station.scan.state())
        c.send({'k': 'fml', 'v': station.fm_level()})
        c.send(station.updates.state())
        jobs = set()
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    m = json.loads(msg.data)
                    if not isinstance(m, dict):
                        continue
                except ValueError:
                    continue
                if m.get('a') in ('rtc', 'take', 'give', 'halt', 'renew'):   # hitaat: PTT ei saa jäädä niiden taakse
                    t = asyncio.create_task(safe(c, m))
                    jobs.add(t)
                    t.add_done_callback(jobs.discard)
                else:
                    await safe(c, m)
        finally:
            log.info('sivu %s kiinni, koodi %s', c.id, ws.close_code)
            pump.cancel()
            await station.leave(c)
        return ws

    async def safe(c, m):
        try:
            await station.command(c, m)
        except audio.CardError as e:
            log.warning('%s', e)
            c.send({'k': 'err', 't': 'Äänikortti ei aukea. Tarkista valinta: Säädöt → Radio.'})
        except Exception:
            log.exception('komento %s', m.get('a'))
            c.send({'k': 'err', 't': 'Komento ei onnistunut'})

    async def up(app):
        station.loop = asyncio.get_running_loop()
        station.tasks = [asyncio.create_task(station.watch()), asyncio.create_task(station.meters()),
                         asyncio.create_task(station.spots.run(lambda: any(c.dx for c in station.clients.values()), station.tell_dx)),
                         asyncio.create_task(station.updates.run(lambda: bool(station.clients), station.broadcast))]

    async def down(app):
        for t in station.tasks:
            t.cancel()
        await station.give()                # radio ensin
        station.reading.close()
        for c in list(station.clients.values()):
            await c.ws.close()

    app.router.add_get('/', page)
    app.router.add_get('/me', me)
    app.router.add_post('/login', login)
    app.router.add_post('/logout', logout)
    app.router.add_get('/ws', socket)
    app.router.add_get('/loki.adi', adif)
    app.router.add_get('/puhe/{n:[1-3]}.wav', speech)
    app.router.add_get('/kokeilu.wav', tried)
    app.router.add_get(r'/nauha/{n:\d{9,11}}.{x:wav|mp3}', kept)
    app.router.add_static('/', WEB)

    async def fresh(req, res):
        if req.path.endswith('.apk') and res.status == 200:
            res.content_type = 'application/vnd.android.package-archive'      # puhelin tunnistaa ladatun sovelluksen
        res.headers.setdefault('Cache-Control', 'no-cache')     # päivitys näkyy heti puhelimessa

    app.on_response_prepare.append(fresh)
    app.on_startup.append(up)
    app.on_shutdown.append(down)
    return app


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--port', type=int, default=8720)
    p.add_argument('--config', default=os.path.expanduser('~/.config/lbkremote/config.json'))
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(name)s: %(message)s')
    for name in ('aiohttp.access', 'aioice'):
        logging.getLogger(name).setLevel(logging.WARNING)
    if WIN:
        audio.winaudio.fast_clock()
    station = Station(home=pathlib.Path(a.config).parent)
    if WIN:
        from . import winrun
        winrun.watch(lambda: station.radio and station.radio.stop())
    station.updates.on = S['update_check'].lower() not in ('no', 'ei', '0', 'off', 'false')
    renew.watch(a.port)
    serve(station, Pin(a.config), a.port)


if __name__ == '__main__':
    main()
