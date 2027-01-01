"""Radion USB-äänikortti Windowsissa (PortAudio, WASAPI). Ääntä ei koskaan viedä tietokoneen omaan kaiuttimeen eikä
oteta sen mikrofonista, ellei käyttäjä ole itse valinnut niin: jos radion korttia ei löydy, äänireittiä ei avata."""
import asyncio
import collections
import concurrent.futures
import ctypes
import logging
import threading

import sounddevice as sd

from . import winlevel
from .settings import S

log = logging.getLogger('aani')
NAME = 'USB Audio CODEC'
# PortAudiota käytetään aina samasta säikeestä: Windowsin äänirajapinta vaatii sen
POOL = concurrent.futures.ThreadPoolExecutor(1, thread_name_prefix='aanikortti')
using = set()
SETTING = {'input': 'audio_in', 'output': 'audio_out'}


class CardError(OSError):
    pass


def fast_clock():
    """Windowsin ajastimen tarkkuus 1 ms; muuten 20 ms:n äänipalat ja CW kulkisivat 15 ms:n hyppäyksin."""
    ctypes.windll.winmm.timeBeginPeriod(1)


def _cards(kind):
    """Windowsin äänikortit: {nimi: numero}. Samannimisistä mitään ei tarjota, koska ne menisivät sekaisin."""
    api = next((i for i, a in enumerate(sd.query_hostapis()) if 'WASAPI' in a['name']), None)
    l = [(d['name'], i) for i, d in enumerate(sd.query_devices()) if d['hostapi'] == api and d['max_%s_channels' % kind] > 0]
    return {n: i for n, i in l if [x[0] for x in l].count(n) == 1}


def _pick(kind):
    """Käyttäjän valitsema kortti, tai radion oma."""
    cards, want = _cards(kind), S[SETTING[kind]]
    hits = [n for n in cards if (n == want if want else NAME in n)]
    if len(hits) != 1:
        raise CardError('äänikorttia %s ei löydy (%s)' % (want or NAME, kind))
    return hits[0], cards[hits[0]]


def _refresh():
    """Kortti on voinut irrota ja palata: luettelo haetaan uudelleen, kun mikään ei ole auki."""
    if not using:
        sd._terminate()
        sd._initialize()


def _state():
    """Korttivalinnat sivulle. hot: kuuntelun taso desibeleinä, jos se on säädetty Windowsissa liian suureksi."""
    _refresh()
    m = {'k': 'cards', 'hot': 0}
    for kind, key in SETTING.items():
        m[key] = {'now': S[key], 'l': [n for n in _cards(kind) if NAME not in n]}
    try:
        db = winlevel.level(_pick('input')[0], 'input')
        m['hot'] = db if db and db > 3 else 0
    except OSError as e:
        log.info('äänitaso: %s', e)
    return m


def _cool():
    winlevel.level(_pick('input')[0], 'input', 0.0)


def _keep():
    """Windows palauttaa tason joskus itsestään. Kun käyttäjä on kerran korjannut sen, se pidetään oikeana."""
    try:
        name = _pick('input')[0]
        db = winlevel.level(name, 'input')
        if S['audio_fix'] and db and db > 3:
            winlevel.level(name, 'input', 0.0)
            log.info('kuuntelutaso oli %s dB, korjattu', db)
    except OSError as e:
        log.info('äänitaso: %s', e)


async def state():
    return await _do(_state)


async def cool():
    await _do(_cool)


def _open(cls, kind, **more):
    _refresh()
    try:
        s = cls(device=_pick(kind)[1], channels=1, dtype='int16', latency='low',
                extra_settings=sd.WasapiSettings(auto_convert=True), **more)
        s.start()
    except sd.PortAudioError as e:
        raise CardError('äänikortti ei aukea: %s' % e)
    using.add(s)
    return s


def _close(s):
    using.discard(s)
    try:
        s.abort()
        s.close()
    except sd.PortAudioError as e:
        log.info('äänikortin sulkeminen: %s', e)


async def _do(f, *a, **k):
    return await asyncio.get_running_loop().run_in_executor(POOL, lambda: f(*a, **k))


class In:
    """Radion ääni tietokoneeseen."""

    @classmethod
    async def open(cls, rate, block):
        me, loop = cls(), asyncio.get_running_loop()
        me.q = asyncio.Queue()

        def got(data, frames, when, status):
            b = bytes(data)
            try:
                loop.call_soon_threadsafe(me.q.put_nowait, b)
            except RuntimeError:            # ohjelma on sulkeutumassa
                pass
        await _do(_keep)
        me.n = 0
        me.s = await _do(_open, sd.RawInputStream, 'input', samplerate=rate, blocksize=block, callback=got)
        return me

    async def read(self):
        self.n += 1
        if self.n % 250 == 0:           # 5 s välein
            asyncio.get_running_loop().run_in_executor(POOL, _keep)
        return await self.q.get()

    async def close(self):
        await _do(_close, self.s)


class Out:
    """Lähetysääni radioon. Jos ääntä ei ole, radioon menee hiljaisuutta."""

    @classmethod
    async def open(cls, rate, block):
        me = cls()
        me.max, me.lock, me.heap, me.size = block * 2 * 6, threading.Lock(), collections.deque(), 0
        me.s = await _do(_open, sd.RawOutputStream, 'output', samplerate=rate, blocksize=0, callback=me._give)
        return me

    def _give(self, out, frames, when, status):
        need, got = len(out), bytearray()
        with self.lock:
            while self.heap and len(got) < need:
                b = self.heap.popleft()
                n = need - len(got)
                got += b[:n]
                if len(b) > n:
                    self.heap.appendleft(b[n:])
            self.size -= len(got)
        out[:] = bytes(got) + bytes(need - len(got))

    def write(self, data):
        with self.lock:
            if self.size + len(data) <= self.max:       # jono täynnä: pudotetaan, ei viivytetä
                self.heap.append(data)
                self.size += len(data)

    async def close(self):
        await _do(_close, self.s)
