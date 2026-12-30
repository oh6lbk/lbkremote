"""CW-lukija: etsii vastaanotosta sähkötyksen, seuraa sen nopeutta ja kirjoittaa sen tekstinä."""
import asyncio
import collections

import numpy as np

RATE, STEP = 8000, 20               # laskenta 8 kHz:llä, vaippa 2,5 ms:n välein
MS = 1000 * STEP / RATE
SPAN = 4096                         # taajuuden haku noin 0,5 s:n palasta
LOW, HIGH = 350, 1100               # Hz, mistä CW:n ääntä etsitään
FADE = 0.996                        # tason lasku 2,5 ms:ssa, noin 0,6 s
LEARN = 15                          # uutta asemaa kuunnellaan ensin 1,5 s: nopeus selviää
OPEN, SHUT = 9.0, 6.0               # sävelen pitää erottua kohinasta: pelkkä kohina ei tuota tekstiä


class Reader:
    def __init__(self, table):
        """table: '.-' -> 'A'"""
        self.table = table
        self.audio = np.zeros(5 * SPAN)            # viimeiset 2,5 s
        self.spec, self.count = None, 0
        self.freq, self.open, self.ready = 0.0, False, 0
        self.phase, self.tail = 0.0, np.zeros(0, complex)
        self.env = collections.deque(maxlen=int(3000 / MS))
        self.peak = self.floor = self.high = self.lost = 0.0
        self.ticks = 0
        self.down, self.run = False, 0.0        # sävel päällä ja nykyisen jakson kesto ms
        self.mark, self.marks = 0.0, collections.deque(maxlen=20)
        self.dot, self.code, self.spaced = 60.0, '', True

    @property
    def wpm(self):
        return round(1200 / self.dot)

    def __call__(self, pcm):
        """48 kHz:n ääni sisään, valmis teksti ulos."""
        x = pcm.astype(np.float64).reshape(-1, 6).mean(axis=1)
        self.audio = np.concatenate([self.audio[len(x):], x])
        self.count += len(x)
        if self.count >= RATE // 10:
            self.count = 0
            if self._tune():                                # sävel varmistui: luetaan alku talteen jääneestä äänestä
                return self._replay()
        return ''.join([self._step(m) for m in self._envelope(x)]) if self.ready == LEARN else ''

    def _replay(self):
        """Ensin selvitetään nopeus, sitten luetaan teksti."""
        self.dot = 40.0                                     # lyhyt ikkuna erottaa myös nopean sähkötyksen
        for _ in range(2):
            self._reset()
            env = self._envelope(self.audio)
            real = [m for m in env if m > 1e-6] or [0.0]
            self.floor, self.high = np.percentile(real, 15), np.percentile(real, 95)
            out = ''.join([self._step(m) for m in env])
        return out.lstrip()

    def _tune(self):
        p = np.abs(np.fft.rfft(self.audio[-SPAN:] * np.hanning(SPAN))) ** 2 + 1e-9
        self.spec = p if self.spec is None else self.spec * 0.94 + p * 0.06
        hz = RATE / SPAN
        a, b = int(LOW / hz), int(HIGH / hz)
        s = np.convolve(self.spec, np.ones(5) / 5, 'same')
        i = a + int(np.argmax(s[a:b]))
        now = int(round(self.freq / hz))
        clear = s[i] / np.median(s[a:b])
        was, self.open = self.open, clear > (SHUT if self.open else OPEN)
        moved = abs(i - now) > 3 and s[i] > 2 * s[now]                    # toinen asema on nyt voimakkaampi
        if not self.open:
            self.ready = 0
            return False
        if moved or not was:
            self.freq, self.ready = i * hz, 0
        elif abs(i - now) <= 3:
            self.freq += 0.2 * (i * hz - self.freq)
        if self.ready == LEARN:
            return False
        self.ready += 1
        return self.ready == LEARN

    def _reset(self):
        self.env.clear()
        self.tail, self.peak, self.floor, self.high, self.ticks = np.zeros(0, complex), 0.0, 0.0, 0.0, 0
        self.marks.clear()
        self.down, self.run, self.mark, self.code, self.spaced = False, 0.0, 0.0, '', True

    def _envelope(self, x):
        n = np.arange(1, len(x) + 1)
        z = x * np.exp(1j * (self.phase + 2 * np.pi * self.freq / RATE * n))
        self.phase = (self.phase + 2 * np.pi * self.freq / RATE * len(x)) % (2 * np.pi)
        size = int(np.clip(self.dot * 0.55, 10, 40) * RATE / 1000)       # nopealle lyhyt, hitaalle pitkä keskiarvo
        z = np.concatenate([self.tail, z])
        w = np.hanning(size + 2)[1:-1]
        w /= w.sum()
        ends = np.arange(size, len(z) + 1, STEP)
        out = np.abs(np.lib.stride_tricks.sliding_window_view(z, size)[::STEP] @ w).tolist() if len(ends) else []
        used = ends[-1] + STEP - size if len(ends) else 0
        self.tail = z[max(0, used):]
        return out

    def _step(self, m):
        self.env.append(m)
        self.ticks += 1
        if self.ticks % 40 == 0 and len(self.env) > 400:
            e = np.fromiter(self.env, float)
            self.floor = np.percentile(e, 15)
            self.high = np.percentile(e, 92)
        self.peak = max(self.peak + 0.25 * (m - self.peak), self.peak * FADE)     # häipyvä signaali: taso laskee mukana
        top = max(self.peak, 4 * self.floor, 0.25 * self.high)
        limit = self.floor + (0.42 if self.down else 0.55) * (top - self.floor)
        on = m > limit
        self.run += MS
        if on == self.down:
            return '' if on else self._gap()
        old, self.down = self.run, on
        self.run = 0.0
        if on:                                                           # väli päättyi
            if old < 0.35 * self.dot and self.mark:
                self.run = self.mark + old                               # pätkähdys merkin sisällä
                self.mark = 0.0
            else:
                self._take()
        elif old < 0.3 * self.dot:
            self.run = self.lost + old                                   # häiriöpiikki välissä
        else:
            self.mark = old
        if on:
            self.lost = old
        return ''

    def _take(self):
        """Merkki on varma: piste vai viiva."""
        if self.mark > max(700, 8 * self.dot):                           # kantoaalto tai viritys, ei sähkötystä
            self.mark, self.code = 0.0, ''
        if self.mark:
            self.marks.append(self.mark)
            self._speed()
            self.code += '.' if self.mark < 2 * self.dot else '-'
            self.mark, self.spaced = 0.0, False
            if len(self.code) > 8:
                self.code = ''

    def _speed(self):
        d = np.sort(np.fromiter(self.marks, float))
        if len(d) > 2:
            r = d[1:] / d[:-1]
            i = int(np.argmax(r)) + 1                                    # suurin hyppy erottaa pisteet ja viivat
            a, b = d[:i], d[i:]
            if 1.8 < np.median(b) / np.median(a) < 5:
                guess = (np.median(a) + np.median(b) / 3) / 2
            else:
                m = np.median(d)                                         # vain toista lajia: verrataan nykyiseen nopeuteen
                guess = m if m < 1.8 * self.dot else m / 3
            self.dot += (0.5 if len(d) < 8 else 0.25) * (float(np.clip(guess, 22, 200)) - self.dot)

    def _gap(self):
        out = ''
        if self.run > 0.35 * self.dot:
            self._take()
        if self.code and self.run > 2.1 * self.dot:
            out, self.code = self.table.get(self.code, '_'), ''
        if not self.spaced and not self.code and self.run > 5 * self.dot:
            out, self.spaced = out + ' ', True
        return out


class Listener:
    """Ajaa lukijaa omassa säikeessään, jottei laskenta pätki ääntä. tell(teksti, nopeus) kutsutaan valmiista tekstistä."""

    def __init__(self, table, tell):
        self.table, self.tell = table, tell
        self.reader, self.blocks, self.task = None, [], None

    def feed(self, pcm):
        self.blocks = [*self.blocks[-100:], pcm]        # jos laskenta jää jälkeen, vanhin ääni ohitetaan
        if len(self.blocks) >= 5 and not self.task:
            self.reader = self.reader or Reader(self.table)
            self.task = asyncio.create_task(self._run(self.reader))

    def stop(self):
        self.reader, self.blocks = None, []

    async def _run(self, reader):
        blocks, self.blocks = self.blocks, []
        try:
            out = await asyncio.to_thread(lambda: ''.join([reader(b) for b in blocks]))
        finally:
            self.task = None
        if out and reader is self.reader:
            self.tell(out, reader.wpm)
