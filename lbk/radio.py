"""Radion ohjaus omassa säikeessään: komennot, kysely ja lähetyksen suojat.

Lähetys on päällä vain niin kauan kuin käyttäjän laite vahvistaa sen (hold). Suojat ovat samassa säikeessä
kuin sarjaportti, joten ne toimivat, vaikka muu ohjelma jumittuisi.
"""
import collections
import logging
import os
import threading
import time

from . import civ, port
from .settings import S

log = logging.getLogger('radio')

HOLD_S = 1.0        # näin kauan lähetys jatkuu ilman uutta vahvistusta
MAX_TX_S = 180      # yhtäjaksoisen lähetyksen enimmäispituus
MAX_SWR = 3.0
SWR_MIN_PO = 12     # SWR-lukema on luotettava vasta, kun tehoa lähtee
ANSWER_S = 0.12     # radion vastausta odotetaan enintään näin kauan ennen seuraavaa komentoa
CW_LEAD_S = 0.2     # radio vaihtuu ensin lähetykselle; muuten ensimmäinen piste venyy pitkäksi
CW_HANG_S = 0.2     # lähetys jatkuu näin kauan viimeisen CW-merkin jälkeen, ellei avainta paineta
MUTE_TX_S = 1.0     # lähetys loppuu, jos radio ei sen aikana vastaa: USB-yhteys voi olla katkennut
STALL_S = 0.35      # lähetyksen aikana radio vastaa 50 ms välein: tämän hiljaisuuden jälkeen portti avataan heti uudelleen
STALLS = 5          # näin monta pysähdystä STALLS_IN_S sisällä: lähetys lopetetaan
STALLS_IN_S = 20
RUSH_S = 60         # katkon jälkeen porttia yritetään avata tiheästi näin kauan, kunnes lähetys on varmasti loppunut
SILENT_S = 8        # radio on tämän verran hiljaa: portti avataan uudelleen
SCOPE_S = 3         # spektrikuvaa ei tule: se pyydetään uudelleen (radio unohtaa pyynnön sammuessaan)
LATE_S = 0.6        # käyttäjän juuri muuttamaa arvoa ei korvata vanhalla vastauksella
USB_ASK = os.path.expanduser(S['usb_restart_file'])   # valinnainen: erillinen valvoja käynnistää radion USB:n tästä


class Keyer:
    """Lähetysluvan tila. Kaikki ajat monotonisia sekunteja."""

    def __init__(self):
        self.until = self.since = 0.0
        self.owner = None
        self.locked = None      # syy, jonka takia lähetys on lukittu, kunnes PTT vapautetaan
        self.high = 0

    @property
    def on(self):
        return self.owner is not None

    def press(self, owner, now, length=HOLD_S):
        if self.on or self.locked:
            return False
        self.owner, self.since, self.until, self.high = owner, now, now + length, 0
        return True

    def hold(self, owner, now):
        if self.owner == owner:
            self.until = max(self.until, now + HOLD_S)

    def release(self, owner=None):
        """Lopettaa lähetyksen; owner=None lopettaa kenen tahansa."""
        if owner is None or self.owner == owner or not self.on:
            self.locked = None
        if self.on and (owner is None or self.owner == owner):
            self.owner = None
            return True
        return False

    def check(self, now, swr=None, po=0):
        """Palauttaa syyn, jos lähetys pitää lopettaa nyt."""
        if not self.on:
            return None
        why = None
        if now > self.until:
            why = 'yhteys'
        elif now - self.since > MAX_TX_S:
            why = 'aika'
        elif swr is not None:
            self.high = self.high + 1 if swr > MAX_SWR and po >= SWR_MIN_PO else 0
            if self.high >= 2:
                why = 'swr'
        if why:
            self.owner = None
            self.locked = why if why != 'yhteys' else None
        return why


FAST = (civ.frame(0x15, 0x02),)
FAST_TX = (civ.frame(0x15, 0x12), civ.frame(0x15, 0x11), civ.frame(0x15, 0x13), civ.TX_READ)
SLOW = [civ.frame(0x03), civ.TX_READ, civ.frame(0x04), civ.frame(0x1A, 0x06), civ.frame(0x03),
        *(civ.frame(0x14, c) for c in civ.LEVELS.values()), civ.frame(0x14, 0x0C), civ.frame(0x14, 0x09), civ.frame(0x03),
        *(civ.frame(0x16, c) for c in civ.SWITCHES.values()), civ.TX_READ,
        civ.ATT_READ, civ.AMP_READ, civ.AGC_READ, civ.WIDTH_READ, *civ.RIT_READ, civ.frame(0x03),
        civ.SPLIT_READ, civ.TX_FREQ_READ, civ.frame(0x1C, 0x01), civ.frame(0x27, 0x15, 0x00)]


class Radio(threading.Thread):
    """on_state(dict), on_scope(lo, hi, bytes), on_event(str) kutsutaan tästä säikeestä."""

    def __init__(self, on_state, on_scope, on_event, opener=None):
        super().__init__(daemon=True, name='radio')
        self.on_state, self.on_scope, self.on_event = on_state, on_scope, on_event
        self.opener = opener or (lambda: port.open_serial(port.find_port()))
        self.lock = threading.Lock()
        self.queue = collections.deque()
        self.keyer = Keyer()
        self.state = {'link': False, 'tx': False, 'why': ''}   # why: miksi radio ei ole vielä kertaakaan vastannut
        self.known = False
        self.fresh = {}
        self.mem = {}
        self.run_flag = True
        self.fd = None
        self.cw_end = None        # milloin radio on lähettänyt annetut CW-merkit; None = ei CW-lähetystä
        self.cw_from = 0.0
        self.unkey_at = None      # seuraava lähetyksen lopetuskomento, kunnes radio kuittaa vastaanoton
        self.lost_at = None       # yhteys katkesi lähetyksen aikana eikä radio ole vielä vahvistanut vastaanottoa
        self.cut = None           # [teho %, seuraava pyyntö, luovutusaika]: katkon jälkeen teho puoleen, ettei sama toistu heti
        self.off = False          # käyttäjä sammutti radion
        self.repairs = collections.deque(maxlen=STALLS)    # milloin portti avattiin uudelleen kesken lähetyksen
        self.swr_at = 0.0

    # --- kutsut muista säikeistä ---
    def send(self, *frames, **expect):
        now = time.monotonic()
        with self.lock:
            self.queue.extend(frames)
            for k in expect:
                self.fresh[k] = now + LATE_S
        if expect:
            self._merge(expect)

    def press(self, owner, length=HOLD_S):
        with self.lock:
            if not self.state['link'] or self.fd is None:
                return 'Radio ei vastaa'
            if self.keyer.locked:
                return 'Vapauta PTT ensin'
            if self.cut:
                return 'Tehoa pienennetään, odota hetki'
            if not self.keyer.press(owner, time.monotonic(), length):
                return 'Joku muu lähettää'
            self.cw_end = self.unkey_at = None
            self.queue.appendleft(civ.TX_ON)
        return None

    def cw(self, owner, sign, dots):
        """Radion oma avain lähettää merkin. Lähetys päättyy itsestään, joten verkkokatko ei jätä sitä päälle."""
        why = None
        if not (self.keyer.owner == owner and self.cw_end):
            why = self.press(owner, CW_HANG_S)
        if why:
            return why
        with self.lock:
            now = time.monotonic()
            if self.keyer.owner != owner:
                return None
            if not self.cw_end:
                self.cw_from = now + CW_LEAD_S
            self.cw_end = max(now, self.cw_end or self.cw_from) + dots * 1.2 / self.state.get('wpm', 20)
            self.keyer.until = max(self.keyer.until, self.cw_end + CW_HANG_S)
            i = 0                   # muiden komentojen ohi, mutta omassa järjestyksessä
            while i < len(self.queue) and (self.queue[i] == civ.TX_ON or self.queue[i][4] == 0x17):
                i += 1
            self.queue.insert(i, civ.cw_text(sign))
        return None

    def cw_keying(self, owner, seconds):
        """Avainta painetaan: jo alkanut lähetys ei katkea kirjainten välissä. Ei koskaan aloita lähetystä."""
        with self.lock:
            if self.keyer.owner == owner and self.cw_end:
                self.keyer.until = max(self.keyer.until, time.monotonic() + min(1.5, seconds))

    def cw_space(self, owner):
        """Sanaväli tarvitaan vain, jos radio on vielä lähettämässä aiempia merkkejä."""
        with self.lock:
            busy = self.keyer.owner == owner and self.cw_end and self.cw_end > time.monotonic()
        if busy:
            self.cw(owner, ' ', 4)

    def hold(self, owner):
        with self.lock:
            self.keyer.hold(owner, time.monotonic())

    def release(self, owner=None):
        with self.lock:
            if self.keyer.release(owner):
                self._unkey()

    def stop(self):
        self.release()
        self.run_flag = False
        self.join(3)

    # --- säie ---
    def _unkey(self):
        """Lukko päällä: lopetus ohittaa jonon, eikä jonossa oleva lähetyskomento pääse enää läpi."""
        self.queue = collections.deque(f for f in self.queue if f != civ.TX_ON and f[4] != 0x17)
        if self.cw_end:
            self.queue.appendleft(civ.CW_STOP)
        self.queue.appendleft(civ.TX_OFF)
        self.unkey_at = time.monotonic() + 0.15

    def _merge(self, new):
        now = time.monotonic()
        with self.lock:
            diff = {k: v for k, v in new.items() if self.state.get(k) != v}
            self.state.update(diff)
        if diff:
            self.on_state(diff)

    def _message(self, msg):
        now = time.monotonic()
        m = civ.memory(msg) if msg[:2] == b'\x1a\x00' else None
        if m:
            self.mem[m['ch']] = m
            self.on_state({'mem': m})
            return
        new = {k: v for k, v in civ.decode(msg).items() if now >= self.fresh.get(k, 0)}
        if new.get('tx') is False:
            with self.lock:
                if not self.keyer.on:
                    self.unkey_at = self.lost_at = None
        if new:
            self._merge(new)
        if self.cut and self.lost_at is None and self.state['tx'] is False:
            self._less_power(now, 'power' in new)
        if 'swr' in new:
            self.swr_at = now
        if 'swr' in new or 'po' in new:
            self._guard(now, civ.swr_value(new['swr']) if 'swr' in new else None)

    def _less_power(self, now, asked):
        """USB katkesi lähetyksen aikana, yleensä oman lähetteen vuoksi. Radio vastaa taas: teho puoleen ennen seuraavaa lähetystä."""
        want, again, end = self.cut
        if asked and self.state['power'] <= want + 1:
            self.cut = None
            log.warning('teho pudotettiin USB-katkon jälkeen: %d %%', self.state['power'])
            self.on_event('teho')
        elif end and now > end:
            self.cut = None
            log.warning('tehoa ei saatu pudotettua')
        elif now >= again:
            self.cut = [want, now + 0.5, end or now + 4]
            self.send(civ.set_level('power', want), civ.frame(0x14, civ.LEVELS['power']))

    def _guard(self, now, swr=None):
        with self.lock:
            why = self.keyer.check(now, swr, self.state.get('po', 0))
            if why:
                done = why == 'yhteys' and self.cw_end     # CW loppuu näin aina
                self._unkey()
        if why and not done:
            log.warning('lähetys lopetettu: %s', why)
            self.on_event(why)

    def _lost(self):
        """Yhteys radioon katkesi. Jos radio oli lähettämässä, lopetuskäsky yritetään saada perille mahdollisimman pian."""
        with self.lock:
            if self.lost_at or self.off or not (self.keyer.on or self.state['tx']):
                return
            self.lost_at = time.monotonic()
            if self.state.get('power', 0) > 5:
                self.cut = [max(5, self.state['power'] // 2), 0, 0]
            if self.keyer.on:
                self.keyer.owner, self.keyer.locked = None, 'usb'
            self._unkey()
        log.warning('yhteys radioon katkesi lähetyksen aikana')
        self.on_event('usb')

    def _repair(self, now):
        """Lähete häiritsi USB:tä: radiolta tuleva tieto pysähtyi, mutta komennot menevät yleensä perille. Portti avataan heti uudelleen
        lähetystä katkaisematta. Jos radio ei vastaa MUTE_TX_S:n sisällä, lähetys loppuu kuten muissakin katkoissa."""
        with self.lock:
            fd, self.fd = self.fd, None
        try:
            port.close(fd)
        except OSError:
            pass
        self.fd = self.opener()
        log.warning('USB pysähtyi lähetyksen aikana: portti avattiin uudelleen, %d ms', (time.monotonic() - now) * 1000)

    def _pause(self, length):
        rush = self.lost_at and time.monotonic() - self.lost_at < RUSH_S
        time.sleep(0.05 if rush else length)

    def _write(self, data):
        port.write(self.fd, data)

    def _close(self):
        if self.fd is not None:
            try:
                port.close(self.fd)
            except OSError:
                pass
        self.fd = None
        if self.state.get('link'):
            self._merge({'link': False})

    def run(self):
        silent_since, asks = time.monotonic(), 0
        while self.run_flag:
            try:
                self.fd = self.opener()
            except OSError as e:
                log.info('portti ei aukea: %s', e)
                if not self.known:
                    self._merge({'why': 'cable' if isinstance(e, FileNotFoundError) else 'silent'})
                self._guard(time.monotonic())
                self._pause(0.5)
                continue
            try:
                heard = self._session(silent_since)
            except OSError as e:
                log.warning('portti: %s', e)
                heard = self.heard
            except Exception:       # ohjelmavirhe ei saa pysäyttää ohjausta; lähetys on jo lopetettu
                log.exception('ohjaus')
                heard = self.heard
            if self.run_flag:
                self._lost()
            if not heard and not self.known and self.run_flag:
                self._merge({'why': 'speed' if self._slower() else 'silent'})
            self._close()
            if heard:
                silent_since, asks = heard, 0
            quiet = time.monotonic() - silent_since
            if USB_ASK and self.run_flag and not self.off and quiet > 10 * 2 ** asks and asks < 3 and port.find_port():
                asks += 1
                log.warning('radio ei vastaa: pyydetään USB:n uudelleenkäynnistys')
                try:
                    open(USB_ASK, 'w').close()
                except OSError as e:
                    log.warning('pyyntö epäonnistui: %s', e)
                time.sleep(3)
            elif self.run_flag:
                self._pause(0.2)

    def _slower(self):
        """Vastaako radio jollakin muulla nopeudella? Kysyy vain taajuutta, joten mikään ei muutu radiossa."""
        try:
            for speed in port.OTHER_SPEEDS:
                port.set_speed(self.fd, speed)
                split = civ.Splitter()
                self._write(civ.frame(0x03))
                end = time.monotonic() + 0.4
                while self.run_flag and time.monotonic() < end:
                    data = port.read(self.fd, 0.05)
                    if data and split.feed(data):
                        return True
        except OSError as e:
            log.info('nopeuden haku: %s', e)
        return False

    def _session(self, silent_since):
        """Yksi portin aukiolo. Palauttaa ajan, jolloin radio viimeksi vastasi."""
        self.heard = None
        split, scope = civ.Splitter(), civ.Scope()
        opened = time.monotonic()
        # Uusi yhteys alkaa aina vastaanotolla, myös katkon jälkeen
        self._write(civ.TX_OFF + civ.CW_STOP)
        with self.lock:
            if self.keyer.on:
                self.keyer.release()
            self.queue = collections.deque(f for f in self.queue if f != civ.TX_ON)
            self.queue.extend(civ.SCOPE_ON)
            self.unkey_at = opened + 0.15
            if self.cut:
                self.cut = [self.cut[0], 0, 0]
        next_poll, turn, slow, wait_until = 0.0, 0, 0, 0.0
        last = b''
        scope_at = opened       # viimeisin spektrikuva tai sen pyyntö
        tried, tries = 0.0, 0   # portin avaukset tämän hiljaisuuden aikana
        try:
            while self.run_flag:
                now = time.monotonic()
                self._guard(now)
                if self.keyer.on and self.heard and now - max(self.heard, self.keyer.since) > MUTE_TX_S:
                    self._lost()
                if self.heard and (self.keyer.on or self.unkey_at) and not self.off:
                    if self.heard > tried:
                        tries = 0
                    if tries < 2 and now - max(self.heard, self.keyer.since if self.keyer.on else 0, tried) > STALL_S:
                        if self.keyer.on and not tries:
                            # SWR on nähtävä pysähdysten välissä, eikä jatkuvasti katkeilevalla yhteydellä lähetetä
                            often = len(self.repairs) == STALLS and now - self.repairs[0] < STALLS_IN_S
                            if often or self.repairs and now - self.repairs[-1] < STALLS_IN_S and self.swr_at < self.repairs[-1]:
                                self._lost()
                            self.repairs.append(now)
                        self._repair(now)
                        split, wait_until = civ.Splitter(), 0.0
                        tried, tries = time.monotonic(), tries + 1
                        continue
                with self.lock:
                    if self.unkey_at and now >= self.unkey_at:
                        self.queue.appendleft(civ.TX_READ)
                        self.queue.appendleft(civ.TX_OFF)
                        self.unkey_at = now + 0.2
                    # Lähetyskomennot heti; muut vasta, kun radio on vastannut edelliseen
                    ready = now >= wait_until
                    early = self.queue and self.queue[0][4] == 0x17 and self.queue[0] != civ.CW_STOP and now < self.cw_from
                    cmd = self.queue.popleft() if self.queue and not early and (ready or self.queue[0] in (civ.TX_ON, civ.TX_OFF, civ.CW_STOP)) else None
                    keyed = self.keyer.on
                if keyed or self.state['tx']:
                    scope_at = now      # lähetyksen aikana kuvaa ei odoteta
                elif self.state['link'] and now - scope_at > SCOPE_S:
                    log.info('spektri puuttuu: pyydetään uudelleen, viimeisin vastaus %s', last[:12].hex(' '))
                    scope_at = now
                    with self.lock:
                        self.queue.extend(civ.SCOPE_ON)
                if cmd is None and ready and now >= next_poll:
                    if keyed:
                        cmd = FAST_TX[turn % len(FAST_TX)]
                    elif turn % 2:
                        cmd = SLOW[slow % len(SLOW)]
                        slow += 1
                    else:
                        cmd = FAST[0]
                    turn += 1
                    next_poll = now + 0.05
                if cmd:
                    self._write(cmd)
                    wait_until = now + ANSWER_S
                data = port.read(self.fd, 0.01)
                if data:
                    real = False
                    for msg in split.feed(data):
                        last = msg
                        if msg[0] not in (0xFA, 0xFB):  # pelkkä kuittaus ei kerro, että radio on päällä: sammutettukin voi vastata niin
                            self.heard, real = time.monotonic(), True
                        pic = scope.feed(msg)
                        if pic:
                            scope_at = now
                            self.on_scope(*pic)
                        elif msg[0] != 0x27 or msg[1:2] != b'\x00':
                            if msg[0] not in (0x00, 0x01):   # nämä radio lähettää myös kysymättä
                                wait_until = 0.0
                            self._message(msg)
                    if real and not self.state['link']:
                        self.off, self.known = False, True
                        with self.lock:
                            self.queue.extend(civ.SETUP_READ)
                        self._merge({'link': True, 'why': ''})
                if now - (self.heard or opened) > 2.5:
                    if self.state['link']:
                        self._merge({'link': False})
                    if now - (self.heard or opened) > SILENT_S and not self.off:
                        return self.heard   # avataan portti uudelleen
            return self.heard
        finally:
            # Portti ei koskaan sulkeudu niin, että radio jäisi lähettämään
            try:
                if self.fd is not None:
                    self._write(civ.TX_OFF + civ.CW_STOP)
                    port.drain(self.fd)
            except OSError:
                pass
