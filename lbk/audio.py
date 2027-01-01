"""Ääni: radion USB-äänikortti <-> WebRTC. Kaikki 48 kHz, 16 bittiä."""
import asyncio
import collections
import fractions
import logging
import os
import struct
import time

import av
import numpy as np
from aiortc import MediaStreamTrack
from aiortc.codecs.opus import OpusEncoder

from .clean import Clean
from .settings import S

if os.name == 'nt':
    from . import winaudio
    CardError = winaudio.CardError
else:
    import fcntl

    class CardError(OSError):
        pass

log = logging.getLogger('aani')

RATE, BLOCK = 48000, 960            # 20 ms
# PipeWire pitää kortin itsellään, joten ääni kulkee sen kautta
CARD = S['audio_card']
PW = ['--raw', '--rate', str(RATE), '--channels', '1', '--format', 's16', '--latency', '20ms']
OPEN_S = 0.15                       # äänireitti ehtii auki ennen kuin radio alkaa lähettää
FADE_S = 0.1
START_MUTE_S = 0.4                 # lähetyksen alku hiljaa: kaiuttimen loppuääni ei ehdi mikrofoniin
MIC_GAIN, MIC_TOP = 0.6, 0.3        # sama taso, joka on todettu sopivaksi radion MIC GAIN -arvolla 56
SILENCE = np.zeros(BLOCK, np.int16)
MAX_BOOST = 32.0                    # +30 dB: radion USB-ääni voi olla hyvin hiljainen


def record_cmd():
    return ['pw-record', '--target', 'alsa_input.' + CARD, *PW, '-']


def play_cmd():
    return ['pw-play', '--target', 'alsa_output.' + CARD, *PW, '-']


def parts(pcm, n=120):
    """2,5 ms:n palat; pehmennykset laskevat vahvistuksen paloittain ja liukuvat palasta toiseen."""
    return [pcm[i:i + n] for i in range(0, len(pcm), n)]


class Limiter:
    """Vaimentaa huiput ja palautuu hitaasti; ei koskaan nosta tasoa. Näkee yhden palan eteenpäin, joten
    vahvistus ehtii liukua alas ennen huippua eikä puheen alku särähdä."""

    def __init__(self, gain=MIC_GAIN, top=MIC_TOP):
        self.gain, self.top, self.now = gain, top, 1.0
        self.held = np.zeros(120, np.float32)

    def __call__(self, pcm):
        out = []
        for new in parts(pcm.astype(np.float32) / 32768 * self.gain):
            peak = max(float(np.max(np.abs(new))), float(np.max(np.abs(self.held))))
            want = min(1.0, self.top / peak) if peak else 1.0
            nxt = min(want, self.now + (1 - self.now) * 0.02 + 1e-5)
            out.append(self.held * np.linspace(self.now, nxt, len(self.held), dtype=np.float32))
            self.held, self.now = new, nxt
        return (np.clip(np.concatenate(out), -self.top, self.top) * 32767).astype(np.int16)


class Wind:
    """Poistaa tuulen ja käsittelyn jyrinän: ylipäästö 150 Hz, 24 dB/oktaavi. Puheen taajuudet jäävät ennalleen."""

    def __init__(self, hz=150):
        k = np.tan(np.pi * hz / RATE)
        a = np.zeros((4, 4)); b = np.zeros(4); c = np.ones(4); d = 1.0
        for i, q in enumerate((0.5412, 1.3066)):                # Butterworth kahtena osana peräkkäin
            n = 1 / (1 + k / q + k * k)
            a1, a2 = 2 * (k * k - 1) * n, (1 - k / q + k * k) * n
            j = 2 * i
            ci, bi = np.array([-2 * n - a1 * n, n - a2 * n]), np.array([1.0, 0.0])
            a[j:j + 2, j:j + 2] = [[-a1, -a2], [1, 0]]
            if i:
                a[j:j + 2, 0:2] = np.outer(bi, c0)
                c = np.concatenate([c0 * n, ci])
                b[j:j + 2] = bi * d
            else:
                c0 = ci
                b[0:2] = bi
            d *= n
        self.a, self.b, self.c, self.d = a, b, c, d
        self.s, self.sizes = np.zeros(4), {}

    def _tables(self, n):
        """Yhden palan laskenta matriiseina, jotta Raspberry ei laske näyte kerrallaan."""
        if n not in self.sizes:
            h, seen, into = np.empty(n), np.empty((n, 4)), np.empty((4, n))
            h[0], p, v = self.d, np.eye(4), self.b.copy()
            for i in range(n):
                seen[i] = self.c @ p
                p = self.a @ p
                into[:, n - 1 - i] = v
                if i + 1 < n:
                    h[i + 1] = self.c @ v
                v = self.a @ v
            self.sizes[n] = h, seen, into, p
        return self.sizes[n]

    def __call__(self, pcm):
        n, x = len(pcm), pcm.astype(np.float64)
        h, seen, into, p = self._tables(n)
        y = np.convolve(x, h)[:n] + seen @ self.s
        self.s = p @ self.s + into @ x
        return np.clip(y, -32768, 32767).astype(np.int16)


class Bright:
    """Kirkastaa tumman mikrofonin: matalat ennallaan, 700 Hz:stä liukuen täyteen nostoon 2000 Hz:ssä. Viive 2 ms."""
    MAX = 15

    def __init__(self):
        self.db, self.h, self.old = 0, None, np.zeros(192)

    def set(self, db):
        self.db = max(0, min(self.MAX, db))
        f = np.fft.rfftfreq(4096, 1 / RATE)
        up = np.clip(np.log2(np.maximum(f, 1) / 700) / np.log2(2000 / 700), 0, 1)
        up *= np.clip((9000 - f) / 4000, 0, 1)              # radio ei lähetä näin korkeita ääniä: kohinaa ei nosteta
        h = np.roll(np.fft.irfft(10 ** (self.db * up / 20), 4096), 96)[:193] * np.hanning(195)[1:-1]
        self.h = h / h.sum()

    def __call__(self, pcm):
        x = np.concatenate([self.old, pcm.astype(np.float64)])
        self.old = x[-192:]
        return np.convolve(x, self.h, 'valid')


def balance(pcm):
    """Puheen matalien (300-900 Hz) ja kirkkaiden (1500-2700 Hz) äänien teho."""
    p = np.abs(np.fft.rfft(pcm * np.hanning(len(pcm)))) ** 2
    k = len(pcm) / RATE
    return np.array([p[int(300 * k):int(900 * k)].sum(), p[int(1500 * k):int(2700 * k)].sum()])


class Hush:
    """Vaimentaa puhetaukojen taustamelun. Raja seuraa puhujan omaa voimakkuutta ja tasaista kohinaa.
    Ääni viipyy 10 ms, jotta vahvistus liukuu auki ennen sanan alkua."""
    KINDS = {0: None, 1: (0.10, 0.15), 2: (0.20, 0.04)}      # osuus puheen huipusta, vaimennus tauolla
    AHEAD = 4

    def __init__(self):
        self.kind, self.peak, self.noise = 1, 0.15, 0.003
        self.env, self.gain, self.wait = 0.0, 1.0, 0
        self.held = [np.zeros(120, np.float32)] * self.AHEAD

    def __call__(self, pcm):
        k, out = self.KINDS[self.kind], []
        for new in parts(pcm.astype(np.float32)):
            want = self._want(k, float(np.max(np.abs(new))) / 32768) if k else 1.0
            nxt = min(want, self.gain + 1 / self.AHEAD) if want > self.gain else max(want, self.gain * 0.95)
            old = self.held.pop(0)
            self.held.append(new)
            out.append(old * np.linspace(self.gain, nxt, len(old), dtype=np.float32))
            self.gain = nxt
        return np.concatenate(out).astype(np.int16)

    def _want(self, k, now):
        self.env = max(now, self.env * 0.98)
        self.peak = max(0.15, now, self.peak * 0.9998)          # puolittuu noin 9 sekunnissa
        if self.env > 1e-4:
            self.noise = min(self.env, self.noise * 1.0005)
        limit = min(max(k[0] * self.peak, 3 * self.noise), 0.1)
        if self.env >= limit:
            self.wait = 64                                      # sanan loppu ei katkea
            return 1.0
        if self.wait:
            self.wait -= 1
            return 1.0
        return max(k[1], (self.env / limit) ** 2)


def tone(start, n=BLOCK, hz=1750, level=0.3):
    t = (np.arange(n) + start) / RATE
    ramp = np.minimum(1, (np.arange(n) + start) / 240)
    return (np.sin(2 * np.pi * hz * t) * ramp * level * 32767).astype(np.int16)


PAST_S = 30


def wav(pcm, rate=RATE):
    size = len(pcm) * 2
    return struct.pack('<4sI8sIHHIIHH4sI', b'RIFF', 36 + size, b'WAVEfmt ', 16, 1, 1, rate, rate * 2, 2, 16, b'data', size) + pcm.astype('<i2').tobytes()


class RadioTrack(MediaStreamTrack):
    """Radion vastaanottoääni yhdelle kuuntelijalle. Jono on lyhyt: vanha ääni pudotetaan, viive ei kasva."""
    kind = 'audio'

    def __init__(self):
        super().__init__()
        self.q = asyncio.Queue(maxsize=5)
        self.pts = 0
        self.clean = False
        self.boost, self.limit = 1.0, Limiter(1.0, 0.9)      # kuuntelijan pyytämä vahvistus; huiput eivät säröydy

    def push(self, pcm):
        if self.boost > 1:
            self.limit.gain = self.boost
            pcm = self.limit(pcm)
        if self.q.full():
            self.q.get_nowait()
        self.q.put_nowait(pcm)

    async def recv(self):
        try:
            pcm = await asyncio.wait_for(self.q.get(), 0.1)
        except asyncio.TimeoutError:
            pcm = SILENCE
        f = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format='s16', layout='mono')
        f.sample_rate, f.pts, f.time_base = RATE, self.pts, fractions.Fraction(1, RATE)
        self.pts += len(pcm)
        return f


class PipeIn:
    """Radion ääni toisesta ohjelmasta (pw-record)."""

    def __init__(self, p):
        self.p = p

    async def read(self):
        return await self.p.stdout.readexactly(BLOCK * 2)

    async def close(self):
        await end(self.p)


class PipeOut:
    """Lähetysääni toiselle ohjelmalle (pw-play)."""

    def __init__(self, p):
        self.p = p
        try:
            fcntl.fcntl(p.stdin.transport.get_extra_info('pipe'), fcntl.F_SETPIPE_SZ, 8192)   # lyhyt putki, jotta viive ei kasva
        except OSError:
            pass

    def write(self, data):
        t = self.p.stdin.transport
        if self.p.returncode is None and not t.is_closing() and t.get_write_buffer_size() <= BLOCK * 2 * 4:
            self.p.stdin.write(data)                      # jono täynnä: pudotetaan, ei viivytetä

    async def close(self):
        await end(self.p)


async def open_in(cmd):
    if os.name == 'nt':
        return await winaudio.In.open(RATE, BLOCK)
    return PipeIn(await asyncio.create_subprocess_exec(*cmd or record_cmd(), stdout=asyncio.subprocess.PIPE))


async def open_out(cmd):
    if os.name == 'nt':
        return await winaudio.Out.open(RATE, BLOCK)
    return PipeOut(await asyncio.create_subprocess_exec(*cmd or play_cmd(), stdin=asyncio.subprocess.PIPE))


class Capture:
    """Lukee radion ääntä ja jakaa sen kuuntelijoille; käynnistyy itse uudelleen, jos kortti katoaa."""

    def __init__(self, cmd=None):
        self.cmd = cmd
        self.tracks, self.task, self.level = set(), None, 0
        self.cleaner = None
        self.on_level = lambda level: None
        self.on_pcm = lambda pcm: None
        self.past = collections.deque(maxlen=PAST_S * RATE // BLOCK)     # viimeiset sekunnit nauhoitusta varten, vain muistissa
        self.on_tape = lambda pcm: None
        self.quiet = lambda: False      # CW:n aikana kuuntelijalle hiljaisuutta

    def start(self):
        if not self.task:
            self.task = asyncio.create_task(self._run())

    async def stop(self):
        t, self.task = self.task, None
        self.past.clear()
        if t:
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)

    async def _run(self):
        while True:
            try:
                p = await open_in(self.cmd)
            except OSError as e:
                log.warning('%s', e)
                await asyncio.sleep(3)
                continue
            try:
                while True:
                    data = await asyncio.wait_for(p.read(), 2)
                    pcm = np.frombuffer(data, np.int16)
                    self.level = int(np.max(np.abs(pcm.astype(np.int32))))
                    self.on_level(self.level)
                    self.on_pcm(pcm)
                    if self.quiet():
                        pcm = SILENCE
                    self.past.append(pcm)
                    self.on_tape(pcm)
                    if any(t.clean for t in self.tracks):       # lasketaan kerran, vaikka kuuntelijoita olisi monta
                        self.cleaner = self.cleaner or Clean()
                        soft = self.cleaner(pcm)
                    else:
                        self.cleaner = None
                    for t in tuple(self.tracks):
                        t.push(soft if t.clean else pcm)
            except (asyncio.IncompleteReadError, asyncio.TimeoutError):
                log.warning('äänen luku loppui, avataan uudelleen')
                self.level = 0
            finally:
                await p.close()
            await asyncio.sleep(0.5)


async def end(p):
    if p.returncode is None:
        p.kill()
    await p.wait()


class Playback:
    """Lähetysääni radioon. Toisto on käynnissä vain lähetyksen ajan."""

    def __init__(self, cmd=None):
        self.cmd = cmd
        self.p, self.t0, self.level, self.limit = None, 0.0, 0, Limiter()
        self.hush, self.wind = Hush(), Wind()
        self.wind._tables(BLOCK)
        self.scale = lambda: 1.0        # FM:llä radio ei hillitse liian voimakasta puhetta, joten taso on oma
        self.q, self.task, self.hold, self.ready, self.gaps = collections.deque(), None, 4, False, 0

    async def start(self):
        await self.stop()
        self.limit = Limiter()
        p = await open_out(self.cmd)
        self.p, self.t0 = p, time.monotonic()
        self._write(np.zeros(BLOCK * 3, np.int16))
        self.q.clear()
        self.hold, self.ready, self.gaps = 4, False, 0
        self.task = asyncio.create_task(self._feed(p))

    def _next(self):
        """Seuraava 20 ms radioon. Puhetta kerätään ensin varastoon (80 ms), jotta verkon heilahtelu ei kuulu."""
        if not self.ready and len(self.q) >= self.hold:
            self.ready = True
        if self.ready and not self.q:
            self.ready, self.gaps, self.hold = False, self.gaps + 1, min(8, self.hold + 2)
        if not self.ready:
            return SILENCE
        if len(self.q) > self.hold + 6:                   # viive ei jää kasvamaan ruuhkan jälkeen
            self.q.popleft()
        return self.q.popleft()

    async def _feed(self, p):
        """Syöttää radiota tasaisella kellolla koko lähetyksen ajan."""
        due = time.monotonic()
        while self.p is p:
            pcm = self._next()
            self._write(pcm)
            due = max(due + len(pcm) / RATE, time.monotonic() - 0.04)
            await asyncio.sleep(max(0, due - time.monotonic()))

    def _write(self, pcm):
        if self.p:
            self.p.write(pcm.tobytes())

    def mic(self, pcm):
        """Puhe selaimesta (int16 mono 48 kHz)."""
        if not self.p:
            return
        k = min(1, (time.monotonic() - self.t0 - START_MUTE_S) / FADE_S)
        if k < 1:
            pcm = (pcm * max(0, k)).astype(np.int16)
        out = self.limit(self.hush(self.wind(pcm)))
        self.level = int(np.max(np.abs(out.astype(np.int32)))) if len(out) else 0
        k = self.scale()
        self.q.append(out if k == 1 else (out * k).astype(np.int16))

    async def play_tone(self, seconds):
        n = 0
        t0 = time.monotonic()
        while n < seconds * RATE and self.p:
            self.q.append(tone(n))
            n += BLOCK
            await asyncio.sleep(max(0, t0 + n / RATE - time.monotonic()))

    async def stop(self):
        p, self.p, self.level = self.p, None, 0
        t, self.task = self.task, None
        if t:
            t.cancel()
        if p:
            await p.close()


class LowOpus(OpusEncoder):
    """Säästötila: enintään noin 24 kbit/s."""

    def __init__(self):
        super().__init__()
        if hasattr(self, 'cdata'):
            self.whole = self.cdata
            self.cdata = self.whole[0:60]
        else:                               # uudempi aiortc (Ubuntu 26.04, Windows)
            self._low()

    def _low(self):
        if self.codec is None:              # uusin aiortc loisi pakkaajan vasta ensimmäisellä äänellä, täydellä nopeudella
            self.application = 'voip'
            self.codec = c = av.CodecContext.create('libopus', 'w')
            c.format, c.layout, c.sample_rate = 's16', 'stereo', RATE
            c.options, c.time_base = {'application': 'voip'}, fractions.Fraction(1, RATE)
        self.codec.bit_rate = 24000

    def reset(self):
        super().reset()
        self._low()


def to_mono(frame):
    """aiortc antaa stereona lomitettua s16-ääntä."""
    a = frame.to_ndarray()
    ch = len(frame.layout.channels)
    a = a.reshape(-1, ch) if a.shape[0] == 1 else a.T
    return a.astype(np.int32).mean(axis=1).astype(np.int16) if ch > 1 else a.reshape(-1).astype(np.int16)
