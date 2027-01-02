"""CW-lukija: etsii vastaanotosta sähkötyksen ja kirjoittaa sen tekstinä.

Merkkejä ei päätetä hetki kerrallaan, vaan muutaman sekunnin pätkästä haetaan todennäköisin jono pisteitä, viivoja
ja välejä. Siksi häipyminen, kohina ja epätasainen käsi haittaavat vähemmän; teksti tulee noin sekunnin jäljessä."""
import asyncio
import json
import os
import pathlib
import queue
import re
import signal
import struct
import subprocess
import sys
import threading
import time

import numpy as np

from .civ import MORSE

RATE, DEC = 8000, 20                # laskenta 8 kHz:llä, vaippa 2,5 ms:n välein
MS = 1000 * DEC / RATE
KEEP = 10 * RATE                    # ääntä muistissa 10 s
SPAN = 4096                         # taajuuden haku noin 0,5 s:n paloista
LOW, HIGH = 350, 1100               # Hz, mistä CW:n ääntä etsitään
OPEN, SHUT = 7.0, 4.0               # sävelen pitää erottua kohinasta: pelkkä kohina ei tuota tekstiä
FADE = 320, 500                     # ms: voimakas asema saa häipyä nopeammin, heikolla kohina sotkisi
HOLD = 5                            # s, jonka verran luettua asemaa odotetaan tauon yli ennen kuin siirrytään toiseen
NEAR = 110                          # Hz, kuinka vahvasti viritetyn kohdan asemaa suositaan viereiseen verrattuna
EDGE = 0.25                         # sävelen raja huipusta, kun asema on voimakas
TAIL = 7                            # pistettä, jonka verran tuorein ääni odottaa jatkoa
TURN = 0.3                         # s, laskennan väli
DOTS = 24 * 1.13 ** np.arange(16)   # ms, kokeiltavat nopeudet 50...7 sanaa minuutissa
GRID = 5                            # askelia pisteen aikana
LONG = 8                            # pisin merkki tai väli pisteinä; pidempi tauko lasketaan erikseen
REST = 2.2                          # pitkän tauon hinta


def costs(ideal, spread, prior):
    d = np.arange(1, LONG * GRID + 1) / GRID
    return prior + (np.log(d / ideal) / spread) ** 2 / 2


class Costs:
    """Merkkien ja välien hinnat, kun päälläolo kuuluu skew pistettä pidempänä ja väli lyhyempänä kuin pitäisi."""
    def __init__(self, skew):
        self.dot, self.dash = costs(1 + skew, .3, .7), costs(3 + skew, .25, .7)
        self.same, self.char, self.word = costs(1 - skew, .35, .5), costs(3 - skew, .28, 1.2), costs(7 - skew, .3, REST)
        self.on = np.minimum(self.dot, self.dash)[::-1]
        self.off = np.min([self.same, self.char, self.word], axis=0)[::-1]


COSTS = {k: Costs(k / 10) for k in range(-3, 6)}


def path(llr, cost=COSTS[0]):
    """Todennäköisin jono [(alku, loppu, päällä)] ja sen pisteet. llr > 0 puoltaa säveltä."""
    ON, OFF = cost.on, cost.off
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


# Sähkötyksen tavallisia sanoja: niiden avulla sanaväli löytyy, vaikka käsi olisi epätasainen
WORDS = set('''CQ DE TEST QRZ QRL QRM QRN QRP QRO QRS QRQ QRT QRU QRV QRX QSB QSK QSL QSO QSP QSX QSY QTH QTR DX ES K KN SK AR BK CL R TU TNX TKS
THX TXS FER FOR CALL RST RPRT REPORT UR URS NAME OP HR HW HWS CPY COPY CPI FB GM GA GE GN GL GB OM YL XYL DR MNI VY PSE AGN AGE WX TEMP RAIN SUN SUNNY
CLOUDY SNOW WIND COLD WARM RIG PWR WATTS WATT W ANT DIPOLE DIPOL VERT VERTICAL BEAM YAGI LOOP WIRE INV GP LW EFHW EL ELE HPE HOPE CU CUL CUAGN
SN SOON BEST BCNU INFO NICE NW NOW NO NR OK ON IN IS IT AT AND THE TO OF MY ME WE HAVE HVE HV WKD WRK WID WITH ALL ABT ABOUT FM FROM TRX TX RX
PA SIG SIGS STN SRI SORRY BTR BURO LOTW EQSL VIA DIRECT INFO ONLY OLD NEW EX ARMY MODEL KEY BUG PADDLE HAND STRAIGHT HNY HAPPY YEAR XMAS MERRY
GUD GOOD GD LUCK DAY EVE HPY FAMILY FRIEND HI HIHI SOLID UP DWN DN LID NIL RR CFM CONFIRM YES YRS YEARS HAM RADIO CLUB SOTA POTA WWFF IOTA
IC ICOM FT KENWOOD YAESU TS ELECRAFT KX K3 HOMEMADE HB HM QTHR LOC LOCATOR TIME UTC GMT MTR MTRS BAND HPE VERY MUCH THANKS PLEASE AGAIN WELL
TERVE MOI MOIKKA HEI KIITOS KIITTI KII HYVAA HYVÄÄ PAIVAA PÄIVÄÄ ILTAA HUOMENTA YOTA YÖTÄ JA ON EI SE OLE OLEN OLI NYT TAALLA TÄÄLLÄ NIMI MINUN SINUN
RAPORTTI RAPORTISTA KUSO KUSOSTA KUULUU KUULEMIIN HYVIN HYVA HYVÄ OK SAA SÄÄ ASTETTA PAKKASTA LUNTA ANTENNI RIGI TEHO WATTIA KUN NIIN MUTTA VIELA VIELÄ
HEJ GOD DAG KVALL KVÄLL MORGON TACK FOR FÖR SA SÅ VI JAG AR ÄR OCH DET EN PA PÅ HAR MED INTE NAMN RAPPORT RAPPORTEN HALSNINGAR MVH GOTT NYTT AR ÅR
73 88 72 55 599 5NN 579 589 559 569 449 339 = ? + ENN NN TT'''.split())
SPLIT = 6                           # kuinka painavasti pitkä väli on sanaväli, vaikka sanat olisivat outoja
CALLSIGN = re.compile(r'([A-Z0-9]{1,3}/)?([A-Z]{1,2}|[2-9][A-Z]|[A-Z][2-9])[0-9]{1,2}[A-Z]{1,4}(/[A-Z0-9]{1,3})?')


def strange(word, before=''):
    """Kuinka oudolta sana näyttää: tuttu sana tai kutsu 1, outo sitä enemmän, mitä pidempi se on."""
    core = word.rstrip('?') or word
    if CALLSIGN.fullmatch(core):
        return -0.5 if before in ('DE', 'CQ', 'TU', core) else 1.2
    if core in WORDS:
        return 1.0
    if re.fullmatch('[0-9NT]+', core):
        return 1.6 + 0.2 * len(core)
    return 3.0 if len(core) == 1 else 2 + 0.6 * len(core)


class Words:
    """Päättää sanavälit: painavat sekä väli itse että se, syntyykö tuttuja sanoja. Korjaa myös jo näytettyä loppua."""
    BACK = 18

    def __init__(self):
        self.signs, self.shown = [], ''                 # [(merkki, sitä edeltävä väli / sanavälin raja)], näytetty teksti

    def add(self, sign, gap):
        """Palauttaa lisättävän tekstin; '\\b' siinä pyyhkii yhden jo annetun merkin."""
        self.signs = [*self.signs, (sign, gap)][-60:]
        n = len(self.signs)
        first = max(0, n - self.BACK)
        while first and self.signs[first][1] < 2 and n - first < 30:        # aloitetaan selvästä sanavälistä
            first -= 1
        text = self._split(self.signs[first:])
        if first:
            head, keep = self.shown, sum(len(x[0]) for x in self.signs[first:-1])
            i = len(head)
            while i and keep:
                i -= 1
                keep -= head[i] != ' '
            text = head[:i].rstrip(' ') + ' ' * int(self.signs[first][1] >= 1) + text
        elif gap >= 1 and n == 1 and self.shown:
            text = self.shown + text
        return self._turn(text)

    def space(self):
        """Väli on jo varmasti sanaväli."""
        return '' if not self.shown or self.shown[-1] == ' ' else self._turn(self.shown + ' ')

    def _turn(self, text):
        k = 0
        for a, b in zip(self.shown, text):
            if a != b:
                break
            k += 1
        out = '\b' * (len(self.shown) - k) + text[k:]
        self.shown = text
        return out

    @staticmethod
    def _split(signs):
        n, best = len(signs), [(0.0, 0, '')]
        # väli muutetaan vain, kun se on lähellä rajaa
        price = [(SPLIT if g > 1 else 3) * np.log(max(g, .05)) for _, g in signs]
        for j in range(1, n + 1):
            got = (1e9, 0, '')
            inner = 0.0
            for i in range(j - 1, max(-1, j - 25), -1):
                word = ''.join(x[0] for x in signs[i:j])
                here = 0 if i == 0 else 0.5 - price[i] if price[i] < 0 else 0
                cost = best[i][0] + inner + here + strange(word, best[i][2])
                if cost < got[0]:
                    got = cost, i, word
                inner += max(0, price[i]) + 0.3 * (price[i] > 0)
                if inner > 12:
                    break
            best.append(got)
        out, j = [], n
        while j:
            out.append(best[j][2])
            j = best[j][1]
        return ' '.join(out[::-1])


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
        self.gaps = [3.0] * 3       # viime merkkivälit pisteinä: jokaisella on oma tapansa
        self.rank = np.zeros(len(DOTS))
        self.skew = 0.0             # päälläolon venymä pisteinä: suodatin, AGC ja kaiku pidentävät merkkejä
        self.trust = 0.0            # viime merkkien sovitus ääneen: epävarmaa tekstiä ei näytetä
        self.words, self.wait = Words(), 9.0    # edellisen merkin jälkeen kulunut väli / sanavälin raja
        self.known = {}             # sävel -> tuttu asema: samalla taajuudella vuorottelevat asemat luetaan heti
        self.tail = False           # merkin jälkeinen väli on vielä kesken
        self.heard, self.many = 0, 0    # nykyisen aseman viimeisin merkki (näytteen numero) ja merkkien määrä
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
        fit = s * np.exp(-((np.arange(len(s)) * hz - self.pitch) / NEAR) ** 2 / 2)
        now = int(round(self.freq / hz))
        tops = [i for i in range(lo, hi) if s[i] == s[i - 3:i + 4].max() and clear(s, i, hz) > (SHUT if self.open else OPEN)]
        i = max(tops, key=lambda i: fit[i], default=lo + int(np.argmax(fit[lo:hi])))
        if self.open and self.many > 3 and self.total - self.heard < HOLD * RATE and abs(i - now) > 4:
            # ruuhkassa pysytään luettavassa asemassa; vain selvästi paremmin viritetty asema ohittaa sen
            if abs(i * hz - self.pitch) + 50 > abs(self.freq - self.pitch):
                return True
        was, self.open = self.open, clear(s, i, hz) > (SHUT if self.open else OPEN)
        if not self.open:
            return False
        if not was or (abs(i - now) > 4 and fit[i] > 3 * fit[now]):         # uusi tai selvästi voimakkaampi asema
            if self.dot and self.trust > 11.5:
                self.known[self.freq] = self.total, self.dot, self.level, self.pace, self.gaps, self.rank, self.skew
            self.freq, self.since, self.wait, self.many = i * hz, self.total, 9.0, 0
            old = min(self.known, key=lambda f: abs(f - self.freq), default=-99)
            if abs(old - self.freq) < 12 and self.total - self.known[old][0] < 60 * RATE:
                _, self.dot, self.level, self.pace, self.gaps, self.rank, self.skew = self.known.pop(old)
            else:
                self.dot, self.level, self.pace, self.gaps, self.rank, self.skew = 0.0, 0.0, 0.0, [3.0] * 3, np.zeros(len(DOTS)), 0.0
            self.done = max(self.done, self.total - 2 * RATE)
        elif abs(i - now) <= 4:
            self.freq += 0.3 * (i * hz - self.freq)
        return True

    def _gain(self, x, n):
        """Radion AGC:n liike. Se painaa myös kohinaa, joten se näkyy aseman vierestä, missä asemaa itseään ei kuulu."""
        size, hop = 256, 80
        if len(x) < 20 * size:
            return 1.0
        rows = np.lib.stride_tricks.sliding_window_view(x, size)[::hop]
        p = np.abs(np.fft.rfft(rows * np.hanning(size), axis=1)) ** 2
        hz = np.arange(p.shape[1]) * RATE / size
        usual = np.median(p, axis=0) + 1e-6
        away = (np.abs(hz - self.freq) > 150) & (hz > 200) & (hz < 1500)
        heard = away & (usual > 0.1 * np.percentile(usual[away], 80))          # suodattimen läpi tuleva kohina
        if heard.sum() < 6 or usual[heard].max() < 10:
            return 1.0
        g = np.median(p[:, heard] / usual[heard], axis=1)
        g /= np.median(g)
        g = np.convolve(np.pad(g, 1, 'edge'), [.25, .5, .25], 'valid')
        return np.interp(np.arange(n) * DEC, np.arange(len(g)) * hop + size // 2, np.clip(1.6 * np.sqrt(g), 0.08, 1))

    def _envelope(self, start, dot):
        """Sävelen voimakkuus ja kohina näytteestä start alkaen; suodin on pisteen mittainen."""
        size = int(np.clip(dot * .85, 18, 90) / MS)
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
        gain = self._gain(x, len(out[0]))
        out = [y / gain for y in out]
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
        # radion AGC painaa viivan loppua alas: voimakkaalla asemalla raja on lähempänä kohinaa kuin huippua
        edge = np.clip(4 * noise / top, EDGE, 0.5)
        llr = snr * np.where(e > edge * top, (e / top - edge) * 0.5 / (1 - edge), (e / top - edge) * 0.5 / edge)
        llr = np.clip(llr, -9, 9) * MS / (size * MS * 0.6)              # peräkkäiset arvot riippuvat toisistaan
        t = np.arange(0, len(e), dot / GRID / MS)
        c = np.concatenate([[0], np.cumsum(llr)])
        return np.diff(np.interp(np.append(t, len(e)), np.arange(len(c)), c))

    def _speed(self):
        """Pisteen pituus: kaikkien nopeuksien pisteet kertyvät muutaman kierroksen ajalta, joten yksi outo merkki ei vaihda nopeutta."""
        self.turn += 1
        if self.total - self.since < (1.2 if self.dot else 2) * RATE or self.dot and self.turn % 2:
            return
        full = not self.dot or self.turn % (4 if self.total - self.since < 8 * RATE else 8) == 0
        env = self._envelope(max(self.since - 2 * RATE, self.total - 4 * RATE, self.total - min(KEEP, self.total)), 35)
        def score(d, cost):
            llr = self._evidence(*env, d) / 2
            return path(llr, cost)[1] + llr.sum() - (np.log(d / 58) / 0.5) ** 2 * 5     # parempi kuin hiljaisuus; tavallinen nopeus on todennäköisin
        if full:
            got = np.array([score(d, self.cost) for d in DOTS])
            if not self.dot:
                wide = np.array([score(d, COSTS[3]) for d in DOTS])
                if wide.max() > got.max():
                    got, self.skew = wide, .3
            if got.max() < 25:
                return                                                  # tauko: nopeus pysyy
            self.rank = 0.75 * self.rank + got - got.max()
            best = int(np.argmax(self.rank))
            if not self.dot or abs(np.log(DOTS[best] / self.dot)) > 0.15 and self.rank[best] > np.interp(self.dot, DOTS, self.rank) + 4:
                self.dot = float(DOTS[best])
                return
        # tarkennus: luettujen merkkien omista mitoista pisteen pituus ja se, kuinka paljon päälläolo venyy
        parts = path(self._evidence(*env, self.dot) / 2, self.cost)[0]
        c, time, units, more, n = self.cost, 0, 0, 0, 0
        for (a, b, on), (_, e, _) in zip(parts, parts[1:]):
            if on and b - a <= len(c.dot) and e - b <= len(c.dot) and c.same[e - b - 1] < c.char[e - b - 1]:
                short = c.dot[b - a - 1] < c.dash[b - a - 1]
                time, units, n = time + e - a, units + (2 if short else 4), n + 1
                more += (b - a) - (e - b) - (0 if short else 2 * GRID)
        if n >= 5:
            self.dot *= 1 + 0.2 * (np.clip(time / GRID / units, .85, 1.15) - 1)
            self.skew += 0.15 * (np.clip(more / GRID / n / 2, -.3, .5) - self.skew)

    @property
    def cost(self):
        return COSTS[int(np.clip(round(self.skew * 10), -3, 5))]

    def _word(self):
        """Tätä pidempi väli (pisteinä) on sanaväli. Useimmat välit ovat merkkivälejä, joten keskimmäinen kertoo niiden pituuden."""
        return float(np.clip(1.6 * np.median(self.gaps), 3.9, 8.5))

    def _signs(self, code, inner):
        """Merkki, tai jos sellaista ei ole, kaksi yhteen antautunutta merkkiä: ero on pisimmän välin kohdalla."""
        if code in self.table or len(code) < 2 or len(inner) != len(code) - 1:
            return [self.table.get(code, '_')]
        for k in sorted(range(len(inner)), key=lambda k: -inner[k]):
            if code[:k + 1] in self.table and code[k + 1:] in self.table:
                return [self.table[code[:k + 1]], self.table[code[k + 1:]]]
        return ['_']

    def _read(self):
        self._speed()
        if not self.dot:
            return ''
        start = max(self.done, self.total - min(KEEP, self.total))
        early = max(start - RATE, self.total - min(KEEP, self.total))   # vähän edeltävää ääntä tason arvioon
        env = self._envelope(early, self.dot)
        ratio = env[0] / env[1]
        step = self.dot / 1000 * RATE / GRID
        skip = int(round((start - early) / step))
        cost = self.cost
        proof = self._evidence(*env, self.dot)[skip:]
        parts = path(proof / 2, cost)[0]
        sure = np.concatenate([[0], np.cumsum(proof)])
        end = (self.total - start) / step - TAIL * GRID                 # tuoreimmat merkit odottavat jatkoa
        out, code, at, loud, long, fit, span, inner = '', '', None, [], 0, 0.0, 0, []
        for a, b, on in parts:
            d = b - a
            if on or code and d < 2 * GRID:
                fit, span = fit + (sure[b] - sure[a]) * (1 if on else -1), span + d
            if on:
                long += d
                loud.append(ratio[int((a + skip) * self.dot / GRID / MS):][:max(1, int(d * self.dot / GRID / MS))].max())
                code += '.' if cost.dot[min(d, len(cost.dot)) - 1] < cost.dash[min(d, len(cost.dot)) - 1] else '-'
                continue
            j = min(d, len(cost.same)) - 1
            kind = int(np.argmin([cost.same[j], cost.char[j], cost.word[j]]))
            if kind == 0 and code:
                long += d
                inner.append(d)
                continue
            if a > end:
                break
            if kind:
                space = d / GRID + self.skew
                kind = 2 if space > self._word() else 1
                if (code or self.tail) and b < len(env[0]) * MS * GRID / self.dot - skip - 2:
                    self.gaps, self.tail = [*self.gaps[-24:], min(space, 12)], False
                elif code:
                    self.tail = True
            if code:
                power = float(np.mean(loud))
                # tauon kohinasta syntyvä yksinäinen E tai T on selvästi asemaa heikompi; aivan alussa verrataan koko pätkään
                lone = kind == 2 and self.spaced and not (self.level and power > 0.7 * self.level)
                if self.level:
                    false = lone or len(code) == 1 and power < min(0.45 * self.level, 4.5)    # vain kohinan tasoinen piikki
                else:
                    false = lone or power < 0.6 * np.percentile(ratio, 97)
                # sovitus ääneen: selvä merkki 14-17, kohina ja liian heikko asema 3-11
                fit *= GRID / span
                false = len(code) < 3 and false
                if not false:
                    self.trust += 0.6 * (fit - self.trust) if self.trust else fit
                false = false or self.trust < 11.5 or fit < (7 if len(code) < 3 else 5)
                if not false:
                    for k, x in enumerate(self._signs(code, inner)):
                        out += self.words.add(x, 0.6 if k else self.wait)
                    self.spaced, self.wait, self.heard, self.many = False, 0.0, self.total, self.many + 1
                    if len(code) > 1:
                        units = sum(2 if x == '.' else 4 for x in code) - 1
                        self.pace += (0.15 if self.pace else 1) * (long * self.dot / GRID / units - self.pace)
                    self.level += (0.25 if self.level else 1) * (power - self.level)
                code, loud, long, fit, span, inner = '', [], 0, 0.0, 0, []
            if kind:
                self.wait = max(self.wait, space / self._word())
            if kind == 2 and not self.spaced:
                out, self.spaced = out + self.words.space(), True
            at = b if b < end else a + 1
        if at:
            self.done = int(start + at * step)
        elif self.total - self.done > KEEP * 0.8:
            self.done = self.total - KEEP // 2                          # yhtenäinen kantoaalto: ei luettavaa
        return out


class Listener:
    """Lukija omana ohjelmanaan, jotta laskenta käyttää toista ydintä eikä pätki ääntä. tell(teksti, nopeus) kutsutaan
    valmiista tekstistä. Ohjelma lopetetaan, kun sitä ei ole tarvittu hetkeen."""
    REST = 60                   # s

    def __init__(self, tell):
        self.tell, self.pitch, self.reader = tell, 600, None      # reader: luettavan aseman järjestysnumero, None = ei lueta
        self.blocks, self.count, self.used = [], 0, 0.0
        self.proc, self.queue, self.born = None, None, -99.0

    def feed(self, pcm):
        self.used = time.monotonic()
        if self.reader is None:
            self.count += 1
            self.reader = self.count
        self.blocks.append(pcm)
        if len(self.blocks) < 5:
            return
        data, self.blocks = np.concatenate(self.blocks).tobytes(), []
        if not self.proc or self.proc.poll() is not None:
            if self.used - self.born < 10:                          # ei käynnistetä kaatuvaa ohjelmaa yhä uudelleen
                return
            self._open()
        try:                                                        # jos laskenta jää jälkeen, uusin ääni ohitetaan
            self.queue.put_nowait(HEAD.pack(self.reader, int(self.pitch), len(data)) + data)
        except queue.Full:
            pass

    def stop(self):
        self.reader, self.blocks = None, []
        if self.proc and time.monotonic() - self.used > self.REST:
            self.close()

    def fresh(self):
        """Taajuus vaihtui: uuden aseman nopeus ja tapa opitaan alusta."""
        if self.reader is not None:
            self.stop()
            self.tell(' ', 0)

    def close(self):
        if self.proc:
            self.proc.kill()
            self.proc = None
            try:
                self.queue.put_nowait(None)
            except queue.Full:
                pass                                                # kirjoittaja huomaa katkenneen putken

    def _open(self):
        self.born, loop = time.monotonic(), asyncio.get_running_loop()
        p = self.proc = subprocess.Popen(
            [sys.executable, '-m', 'lbk.decode'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            cwd=pathlib.Path(__file__).parent.parent, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        q = self.queue = queue.Queue(100)                           # 10 s

        def write():
            try:
                while (data := q.get()) is not None:
                    p.stdin.write(data)
                    p.stdin.flush()
            except OSError:
                pass

        def listen():
            for line in p.stdout:
                try:
                    loop.call_soon_threadsafe(self._said, *json.loads(line))
                except RuntimeError:                                # palvelin on jo sulkeutunut
                    break
            p.wait()
            if q.empty():
                q.put(None)

        for f in (write, listen):
            threading.Thread(target=f, daemon=True, name='cw-lukija').start()

    def _said(self, number, text, wpm):
        if number == self.reader:
            self.tell(text, wpm)


HEAD = struct.Struct('<IHI')                # aseman järjestysnumero, sävelkorkeus, äänen pituus tavuina


def main():
    """Lukijan oma ohjelma: ääni sisään, rivit [numero, teksti, nopeus] ulos. Loppuu, kun palvelin sulkee putken."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    if hasattr(os, 'nice'):
        os.nice(5)                          # radion ohjaus ja ääni ensin
    read, number, reader = sys.stdin.buffer.read, None, None
    while len(head := read(HEAD.size)) == HEAD.size:
        n, pitch, size = HEAD.unpack(head)
        pcm = np.frombuffer(read(size), np.int16)
        if n != number:
            number, reader = n, Reader(MORSE)
        reader.pitch = pitch
        out = ''.join([reader(pcm[i:i + 960]) for i in range(0, len(pcm) - 959, 960)])
        if out:
            sys.stdout.write(json.dumps([n, out, reader.wpm]) + '\n')
            sys.stdout.flush()


if __name__ == '__main__':
    main()
