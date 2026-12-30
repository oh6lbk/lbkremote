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
import secrets
import struct
import time

from aiohttp import WSMsgType, web
from aiortc import RTCPeerConnection, RTCSessionDescription
from aiortc.mediastreams import MediaStreamError

from . import audio, civ
from .radio import Radio
from .settings import S

log = logging.getLogger('palvelin')
WEB = pathlib.Path(__file__).parent.parent / 'web'
OTHER = S['other_service']      # valinnainen toinen ohjelma, jonka kanssa radio jaetaan
IDLE_S = 180                    # radio palautetaan, kun kukaan ei ole ollut yhteydessä näin pitkään
SESSION_S = 60 * 86400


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


class Client:
    def __init__(self, ws):
        self.ws, self.id = ws, secrets.token_hex(4)
        self.pc = self.track = None
        self.boost = 1.0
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


LIMITS = {'freq': (30000, 74800000)}
SPLIT_MAX = 1000000             # SPLIT pois, jos vastaanotto viedään näin kauas: lähetys ei jää vahingossa toiselle bandille


class Station:
    def __init__(self, services=None, opener=None, rec=None, play=None, idle=IDLE_S):
        self.sv, self.opener, self.idle = services or Services(), opener, idle
        self.capture, self.playback = audio.Capture(rec), audio.Playback(play)
        self.clients, self.radio, self.loop = {}, None, None
        self.lock = asyncio.Lock()
        self.last_seen, self.last_pic = time.monotonic(), 0.0
        self.tasks, self.tone_task = [], None
        self.cw_heard, self.capture.on_level = [], self._cw_level
        self.quiet_until, self.capture.quiet = 0.0, self._quiet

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
            await self.playback.stop()
            await asyncio.to_thread(r.stop)
            await self.capture.stop()
            if start_other:
                await self.sv.start_other()
        self.tell_owner()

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
                self.broadcast({'k': 'lvl', 'rx': self.capture.level, 'tx': self.playback.level})

    # --- radiolta ---
    def broadcast(self, obj):
        for c in self.clients.values():
            c.send(obj)

    def _state(self, d):
        if 'mem' in d:
            self.broadcast({'k': 'mem', 'm': d['mem']})
        else:
            if 'link' in d and not d['link']:
                asyncio.ensure_future(self.playback.stop())
            self.broadcast({'k': 'st', 'd': d})

    def _quiet(self):
        r, now = self.radio, time.monotonic()
        if r and r.cw_end and r.keyer.on:
            self.quiet_until = max(self.quiet_until, now + 0.3)
        return now < self.quiet_until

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
        if now - self.last_pic < 0.06:
            return
        self.last_pic = now
        data = struct.pack('<BII', 1, lo, hi) + pts
        for c in self.clients.values():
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
        if a == 'boost' and isinstance(v, (int, float)):
            c.boost = max(1.0, min(audio.MAX_BOOST, v))
            if c.track:
                c.track.boost = c.boost
            return
        if a == 'back':
            log.info('sivu %s palasi: tauko %s s, %s', c.id, int(v) if isinstance(v, (int, float)) else '?',
                     ', '.join(k for k in ('hidden', 'listening', 'loaded', 'discarded') if m.get(k)) or 'näkyvissä')
            return
        r = self.radio
        if not r:
            return
        if a == 'ptt':
            if v:
                await self.key(c, r)
            else:
                await self.unkey(c, r)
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
                r.send(*civ.set_mode(v, data), mode=v, data=data)
        elif a in civ.LEVELS and isinstance(v, (int, float)):
            v = round(max(0, min(100, v)))
            r.send(civ.set_level(a, v), **{a: v})
        elif a in civ.SWITCHES and isinstance(v, bool):
            r.send(civ.set_switch(a, v), **{a: v})
        elif a == 'span' and v in civ.SPANS:
            r.send(civ.set_span(v), span=v)
        elif a == 'tuner' and v in (0, 1, 2) and not r.keyer.on:
            r.send(civ.frame(0x1C, 0x01, v))
        elif a == 'radio' and isinstance(v, bool) and not r.keyer.on:
            if v:
                r.send(civ.POWER_ON)
            else:
                r.off = True
                r.send(civ.POWER_OFF)
        elif a == 'mems':
            r.send(*(civ.frame(0x1A, 0x00, *civ.bcd(ch)) for ch in range(1, 100)))
        elif a == 'recall' and isinstance(v, int) and 1 <= v <= 99 and not r.keyer.on:
            # muisti -> VFO, jolloin toistinero ja alaääni tulevat mukana
            if r.state.get('split'):
                self.split_off(r)
            r.send(civ.frame(0x08), civ.frame(0x08, *civ.bcd(v)), civ.frame(0x0A), civ.frame(0x07), civ.frame(0x03))
        elif a == 'store' and isinstance(v, int) and 1 <= v <= 99 and not r.keyer.on:
            r.send(civ.frame(0x08, *civ.bcd(v)), civ.frame(0x07), civ.frame(0x09),
                   civ.frame(0x1A, 0x00, *civ.bcd(v)))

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
            await asyncio.sleep(0.25)         # viimeinen tavu ehtii matkalta ja varastosta radioon
        r.release(c.id)
        if not r.keyer.on:
            if self.playback.p:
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
        pc = c.pc = RTCPeerConnection()
        c.track = audio.RadioTrack()
        c.track.boost = c.boost
        pc.addTrack(c.track)
        self.capture.tracks.add(c.track)

        @pc.on('track')
        def on_track(track):
            asyncio.ensure_future(self.listen_mic(c, track))

        await pc.setRemoteDescription(RTCSessionDescription(m['sdp'], 'offer'))
        await pc.setLocalDescription(await pc.createAnswer())
        c.send({'k': 'rtc', 'sdp': pc.localDescription.sdp})

    async def listen_mic(self, c, track):
        try:
            while True:
                f = await track.recv()
                r = self.radio
                tone_on = self.tone_task and not self.tone_task.done()
                if r and r.keyer.owner == c.id and not tone_on:
                    self.playback.mic(audio.to_mono(f))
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
        if r and r.keyer.owner == c.id:
            r.release(c.id)
            await self.playback.stop()
            self.broadcast({'k': 'who', 'id': None})
        await self.close_rtc(c)


def serve(station, pin, port):
    """Sulkeutuu aina: radio pysäytetään, vaikka siisti sulkeminen keskeytyisi."""
    try:
        web.run_app(make_app(station, pin), host='127.0.0.1', port=port, print=None)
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
            'Content-Security-Policy': "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"})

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
                       secure=req.headers.get('X-Forwarded-Proto') == 'https')
        return res

    async def logout(req):
        if not same_site(req):
            raise web.HTTPForbidden()
        pin.logout(token(req))
        return web.json_response({'ok': True})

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
                if m.get('a') in ('rtc', 'take', 'give'):   # hitaat: PTT ei saa jäädä niiden taakse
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
        except Exception:
            log.exception('komento %s', m.get('a'))
            c.send({'k': 'err', 't': 'Komento ei onnistunut'})

    async def up(app):
        station.loop = asyncio.get_running_loop()
        station.tasks = [asyncio.create_task(station.watch()), asyncio.create_task(station.meters())]

    async def down(app):
        for t in station.tasks:
            t.cancel()
        await station.give()                # radio ensin
        for c in list(station.clients.values()):
            await c.ws.close()

    app.router.add_get('/', page)
    app.router.add_get('/me', me)
    app.router.add_post('/login', login)
    app.router.add_post('/logout', logout)
    app.router.add_get('/ws', socket)
    app.router.add_static('/', WEB)
    async def fresh(req, res):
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
    serve(Station(), Pin(a.config), a.port)


if __name__ == '__main__':
    main()
