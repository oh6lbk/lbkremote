"""Radion USB-äänikortti Windowsissa (PortAudio, WASAPI). Ääntä ei koskaan viedä tietokoneen omaan kaiuttimeen eikä
oteta sen mikrofonista: jos radion korttia ei löydy tai niitä on monta, äänireittiä ei avata."""
import asyncio
import collections
import concurrent.futures
import ctypes
import logging
import threading

import sounddevice as sd

from .settings import S

log = logging.getLogger('aani')
NAME = 'USB Audio CODEC'
# PortAudiota käytetään aina samasta säikeestä: Windowsin äänirajapinta vaatii sen
POOL = concurrent.futures.ThreadPoolExecutor(1, thread_name_prefix='aanikortti')
using = set()


def fast_clock():
    """Windowsin ajastimen tarkkuus 1 ms; muuten 20 ms:n äänipalat ja CW kulkisivat 15 ms:n hyppäyksin."""
    ctypes.windll.winmm.timeBeginPeriod(1)


def device(kind):
    """Radion kortin numero. kind on 'input' tai 'output'."""
    want = S['audio_card'] if not S['audio_card'].startswith('usb-') else NAME
    api = next((i for i, a in enumerate(sd.query_hostapis()) if 'WASAPI' in a['name']), None)
    hits = [i for i, d in enumerate(sd.query_devices()) if d['hostapi'] == api and want.lower() in d['name'].lower()
            and d['max_%s_channels' % kind] > 0]
    if len(hits) != 1:
        raise OSError('radion äänikortteja löytyi %d (%s)' % (len(hits), kind))
    return hits[0]


def _open(cls, kind, **more):
    if not using:               # kortti on voinut irrota ja palata: luettelo haetaan uudelleen
        sd._terminate()
        sd._initialize()
    try:
        s = cls(device=device(kind), channels=1, dtype='int16', latency='low',
                extra_settings=sd.WasapiSettings(auto_convert=True), **more)
        s.start()
    except sd.PortAudioError as e:
        raise OSError('äänikortti ei aukea: %s' % e)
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
        me.s = await _do(_open, sd.RawInputStream, 'input', samplerate=rate, blocksize=block, callback=got)
        return me

    async def read(self):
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
