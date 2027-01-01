"""CW-lukija: etsii vastaanotosta sähkötyksen ja kirjoittaa sen tekstinä.

Merkkejä ei päätetä hetki kerrallaan, vaan muutaman sekunnin pätkästä haetaan todennäköisin jono pisteitä, viivoja
ja välejä. Siksi häipyminen, kohina ja epätasainen käsi haittaavat vähemmän; teksti tulee noin sekunnin jäljessä."""
import asyncio

import numpy as np

RATE, DEC = 8000, 20                # laskenta 8 kHz:llä, vaippa 2,5 ms:n välein
MS = 1000 * DEC / RATE
KEEP = 10 * RATE                    # ääntä muistissa 10 s
SPAN = 4096                         # taajuuden haku noin 0,5 s:n paloista
LOW, HIGH = 350, 1100               # Hz, mistä CW:n ääntä etsitään
OPEN, SHUT = 7.0, 4.0               # sävelen pitää erottua kohinasta: pelkkä kohina ei tuota tekstiä
FADE = 320, 500                     # ms: voimakas asema saa häipyä nopeammin, heikolla kohina sotkisi
NEAR = 110                          # Hz, kuinka vahvasti viritetyn kohdan asemaa suositaan viereiseen verrattuna
TURN = 0.4                          # s, laskennan väli
DOTS = 24 * 1.13 ** np.arange(16)   # ms, kokeiltavat nopeudet 50...7 sanaa minuutissa
GRID = 5                            # askelia pisteen aikana
LONG = 8                            # pisin merkki tai väli pisteinä; pidempi tauko lasketaan erikseen
REST = 2.2                          # pitkän tauon hinta


def costs(ideal, spread, prior):
    d = np.arange(1, LONG * GRID + 1) / GRID
    return prior + (np.log(d / ideal) / spread) ** 2 / 2


DOT, DASH = costs(1, .3, .7), costs(3, .25, .7)
SAME, CHAR, WORD = costs(1, .35, .5), costs(3, .28, 1.2), costs(7, .3, REST)
ON = np.minimum(DOT, DASH)[::-1]
OFF = np.min([SAME, CHAR, WORD], axis=0)[::-1]


def path(llr):
    """Todennäköisin jono [(alku, loppu, päällä)] ja sen pisteet. llr > 0 puoltaa säveltä."""
    n, k, far = len(llr), LONG * GRID, 7 * GRID
    c = [0.0] * k + np.concatenate([[0], np.cumsum(llr)]).tolist()      # alussa tyhjää, jotta ikkuna on aina täysi
    # c[i] on kertymä; mark ja gap ovat valmiin merkin / välin pisteet, joihin jatkon kertymä on jo sovitettu
    mark, gap = np.full(n + k + 1, -1e9), np.full(n + k + 1, -1e9)
    gap[k] = 0.0
    rest, begun = 0.0, k                                                # meneillään oleva pitkä tauko ja sen alku
    a, b, x, y = [k] * (n + k + 1), [k] * (n + k + 1), np.empty(k), np.empty(k)
    for i in range(k + 1, n + k + 1):
        np.subtract(gap[i - k:i], ON, x)
        np.subtract(mark[i - k:i], OFF, y)
        p, q, w = x.argmax(), y.argmax(), 2 * c[i]
        a[i], b[i] = i - k + p, i - k + q
        mark[i] = x[p] + w
        new = mark[i - far] - REST
        if new > rest:
            rest, begun = new, i - far
        if rest >= y[q]:
            gap[i], b[i] = rest - w, begun
        else:
            gap[i] = y[q] - w
    i = n + k
    ends = mark[i] - c[i], gap[i] + c[i]
    on, out = ends[0] > ends[1], []
    while i > k:
        s = max(int(a[i] if on else b[i]), k)
        out.append((s - k, i - k, bool(on)))
        i, on = s, not on
    return out[::-1], max(ends)


def clear(s, i, hz):
    """Kuinka paljon kohta i erottuu vierestään. Kapean suodattimen ulkopuolella on hiljaista, joten kohina mitataan läheltä."""
    a, b = int(15 / hz), int(110 / hz)
    return s[i] / max(np.median(s[i - b:i - a]), np.median(s[i + a:i + b]))


def tone(pcm, pitch=600):
    """CW-aseman sävel 48 kHz:n äänestä, Hz; None, jos asemaa ei kuulu. Lähellä sävelkorkeutta pitch oleva voittaa."""
    x = pcm.astype(np.float64)[:len(pcm) // 6 * 6].reshape(-1, 6).mean(axis=1)
    if len(x) < SPAN:
        return None
    w, hz = np.hanning(SPAN), RATE / SPAN
    s = sum(np.abs(np.fft.rfft(x[i:i + SPAN] * w)) ** 2 for i in range(0, len(x) - SPAN + 1, SPAN // 4)) + 1e-9
    s = np.convolve(s, np.ones(5) / 5, 'same')
    f = np.arange(len(s)) * hz
    lo, hi = int(200 / hz), int(1400 / hz)
    i = lo + int(np.argmax((s * np.exp(-((f - pitch) / 200) ** 2 / 2))[lo:hi]))
    if clear(s, i, hz) < OPEN:
        return None
    k = slice(i - 4, i + 5)
    return float((s[k] * f[k]).sum() / s[k].sum())


class Reader:
    def __init__(self, table):
        """table: '.-' -> 'A'"""
        self.table = table
        self.audio, self.total = np.zeros(KEEP), 0
        self.count, self.spec = 0, None
        self.freq, self.open, self.dot = 0.0, False, 0.0
        self.done = 0               # näytteen numero, johon asti teksti on annettu
        self.since, self.spaced, self.turn, self.level = 0, True, 0, 0.0
        self.pitch = 600            # Hz, radion CW-sävel: tähän viritetty asema kuuluu
        self.pace = 0.0             # mitattu pisteen pituus nopeusnäyttöön, ms

    @property
    def wpm(self):
        return round(1200 / self.pace) if self.pace else 0

    def __call__(self, pcm):
        """48 kHz:n ääni sisään, valmis teksti ulos."""
        x = pcm.astype(np.float64).reshape(-1, 6).mean(axis=1)
        self.audio = np.concatenate([self.audio[len(x):], x])
        self.total += len(x)
        self.count += len(x)
        if self.count < TURN * RATE:
            return ''
        self.count = 0
        return self._read() if self._tune() else ''

    def _tune(self):
        w = np.hanning(SPAN)
        for a in (SPAN * 5 // 4, SPAN):
            p = np.abs(np.fft.rfft(self.audio[-a:][:SPAN] * w)) ** 2 + 1e-9
            self.spec = p if self.spec is None else self.spec * 0.87 + p * 0.13
        hz = RATE / SPAN
        lo, hi = int(LOW / hz), int(HIGH / hz)
        s = np.convolve(self.spec, np.ones(5) / 5, 'same')
        fit = s * np.exp(-((np.arange(len(s)) * hz - self.pitch) / NEAR) ** 2 / 2 * 0.5)
        i, now = lo + int(np.argmax(fit[lo:hi])), int(round(self.freq / hz))
        was, self.open = self.open, clear(s, i, hz) > (SHUT if self.open else OPEN)
        if not self.open:
            return False
        if not was or (abs(i - now) > 4 and fit[i] > 3 * fit[now]):         # uusi tai selvästi voimakkaampi asema
            self.freq, self.dot, self.since, self.level, self.pace = i * hz, 0.0, self.total, 0.0, 0.0
            self.done = max(self.done, self.total - 2 * RATE)
        elif abs(i - now) <= 4:
            self.freq += 0.3 * (i * hz - self.freq)
        return True

    def _envelope(self, start, dot):
        """Sävelen voimakkuus ja kohina näytteestä start alkaen; suodin on pisteen mittainen."""
        size = int(np.clip(dot * 0.85, 18, 90) / MS)
        w = np.hanning(size + 2)[1:-1]
        w /= w.sum()
        x = self.audio[-(self.total - start):]
        x = x[:len(x) // DEC * DEC]
        n = np.arange(len(x))
        out = []
        side = 2600 / (size * MS)                                       # viereinen kohta, johon oma sävel ei enää kuulu
        for f in (self.freq, self.freq - side, self.freq + side):
            z = (x * np.exp(-2j * np.pi * f / RATE * n)).reshape(-1, DEC).mean(axis=1)
            out.append(np.abs(np.convolve(z, w, 'same')))
        e = out[0]
        noise = np.median([np.median(out[1]) / 1.18, np.median(out[2]) / 1.18, np.percentile(e, 20) / 0.9]) + 1e-6
        # radion AGC nostaa kohinan tauolla: verrataan myös saman hetken kohinaan aseman vieressä
        k = int(400 / MS)
        if len(e) >= 2 * k:
            m = len(e) // k
            near = np.min([np.median(y[:m * k].reshape(m, k), axis=1) for y in out[1:]], axis=0) / 1.18
            noise = np.maximum(noise, np.interp(np.arange(len(e)), (np.arange(m) + .5) * k, near))
        return e, noise, size

    def _evidence(self, e, noise, size, dot):
        """Kuinka vahvasti kukin hetki puoltaa säveltä (+) tai hiljaisuutta (-)."""
        # häipyminen: taso on lähin voimakas kohta kumpaankin suuntaan, ja se unohtuu FADE ms:ssa
        s, h = np.log(e + 1e-6), np.arange(len(e)) * MS / FADE[int(np.percentile(e, 95) < 8 * np.median(noise))]
        top = np.maximum(np.maximum.accumulate(s + h) - h, np.maximum.accumulate((s - h)[::-1])[::-1] + h)
        top = np.maximum(np.exp(top) * 0.95, 3.8 * noise)
        snr = np.minimum((top / noise) ** 2, 40)
        llr = snr * (e / top - 0.5)
        llr = np.clip(llr, -9, 9) * MS / (size * MS * 0.6)              # peräkkäiset arvot riippuvat toisistaan
        t = np.arange(0, len(e), dot / GRID / MS)
        c = np.concatenate([[0], np.cumsum(llr)])
        return np.diff(np.interp(np.append(t, len(e)), np.arange(len(c)), c))

    def _speed(self):
        start = max(self.since - 2 * RATE, self.total - 4 * RATE, self.total - min(KEEP, self.total))
        self.turn += 1
        if self.total - self.since < (1.2 if self.dot else 2) * RATE or self.dot and self.turn % 3:
            return
        near = self.dot and self.turn % 12
        env = self._envelope(start, 35)
        tries = [d for d in (self.dot * np.array([1, .92, 1.08]) if near else [self.dot, *DOTS]) if 20 < d < 190]
        got = []
        for d in tries:
            llr = self._evidence(*env, d) / 2
            got.append(path(llr)[1] + llr.sum())                        # paljonko parempi kuin pelkkä hiljaisuus
        best = int(np.argmax(got))
        if got[best] < 25:
            return                                                      # tauko: nopeus pysyy
        if near:
            self.dot += 0.5 * (tries[best] - self.dot)
        elif not self.dot or got[best] > 1.25 * max(got[0], 0) + 10:     # numerosarja voi hetken näyttää toiselta nopeudelta
            self.dot = tries[best]

    def _read(self):
        self._speed()
        if not self.dot:
            return ''
        start = max(self.done, self.total - min(KEEP, self.total))
        early = max(start - RATE, self.total - min(KEEP, self.total))   # vähän edeltävää ääntä tason arvioon
        env = self._envelope(early, self.dot)
        step = self.dot / 1000 * RATE / GRID
        skip = int(round((start - early) / step))
        parts = path(self._evidence(*env, self.dot)[skip:] / 2)[0]
        end = (self.total - start) / step - 9 * GRID                    # tuoreimmat merkit odottavat jatkoa
        out, code, at, loud, long = '', '', None, [], 0
        for a, b, on in parts:
            d = b - a
            if on:
                long += d
                loud.append(env[0][int((a + skip) * self.dot / GRID / MS):][:max(1, int(d * self.dot / GRID / MS))].max())
                code += '.' if DOT[min(d, len(DOT)) - 1] < DASH[min(d, len(DASH)) - 1] else '-'
                continue
            j = min(d, len(SAME)) - 1
            kind = int(np.argmin([SAME[j], CHAR[j], WORD[j]]))
            if kind == 0 and code:
                long += d
                continue
            if a > end:
                break
            if code:
                power = float(np.mean(loud))
                # tauon kohinasta syntyvä yksinäinen E tai T on selvästi asemaa heikompi; aivan alussa verrataan koko pätkään
                lone = kind == 2 and self.spaced and not (self.level and power > 0.7 * self.level)
                if len(code) > 2 or not (lone if self.level else lone or power < 0.6 * np.percentile(env[0], 97)):
                    out += self.table.get(code, '_')
                    self.spaced = False
                    if len(code) > 1:
                        units = sum(2 if x == '.' else 4 for x in code) - 1
                        self.pace += (0.15 if self.pace else 1) * (long * self.dot / GRID / units - self.pace)
                    self.level += (0.15 if self.level else 1) * (power - self.level)
                code, loud, long = '', [], 0
            if kind == 2 and not self.spaced:
                out, self.spaced = out + ' ', True
            at = b if b < end else a + 1
        if at:
            self.done = int(start + at * step)
        elif self.total - self.done > KEEP * 0.8:
            self.done = self.total - KEEP // 2                          # yhtenäinen kantoaalto: ei luettavaa
        return out


class Listener:
    """Ajaa lukijaa omassa säikeessään, jottei laskenta pätki ääntä. tell(teksti, nopeus) kutsutaan valmiista tekstistä."""

    def __init__(self, table, tell):
        self.table, self.tell = table, tell
        self.reader, self.blocks, self.task, self.pitch = None, [], None, 600

    def feed(self, pcm):
        self.blocks = [*self.blocks[-100:], pcm]        # jos laskenta jää jälkeen, vanhin ääni ohitetaan
        if len(self.blocks) >= 5 and not self.task:
            self.reader = self.reader or Reader(self.table)
            self.reader.pitch = self.pitch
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
