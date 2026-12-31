"""Selaus: radio käy bandin tai muistipaikat läpi ja pysähtyy, kun jotain kuuluu. Vain vastaanottoa, ei koskaan lähetystä."""
import asyncio
import collections
import logging
import time

import numpy as np

from . import civ

log = logging.getLogger('selaus')

STOPS = {'freq', 'mode', 'recall', 'store', 'mems', 'split', 'swap', 'msg', 'cw', 'cwkey', 'tone', 'tuner', 'radio', 'setfix', 'give'}
SETTLE_S = 0.2          # vastaanotin ja S-mittari asettuvat uudelle taajuudelle
LISTEN_S = 0.2
OVER = 26               # näin paljon pohjakohinan yli (noin kaksi S-yksikköä) on asema
FM_FLOOR = 40           # FM:llä pohja on lähes nolla; paikallinen häiriö ei saa nostaa rajaa liikaa
QUIET_S = 3.0           # asema on ollut hiljaa näin kauan: jatketaan

SPAN = 25000            # spektri on selauksen ajan näin kapea: aseman paikka näkyy noin 100 Hz:n tarkkuudella
HOP = 40000             # SSB:llä kuunnellaan näin leveä alue kerralla
LOOK_S = 1.6            # spektriä katsotaan näin kauan ennen päätöstä
PART = 50               # puhetta on oltava puolet ajasta; rutina ei silloin jää kuvaan
CLEAR = 6               # asema erottuu spektrissä ympäristöstään vähintään näin paljon
WIDE = {'AM': 4500}     # kuinka lähellä seuraava askel kuulisi yhä samaa asemaa
SNAP = 300
SIDE = {'USB': 1, 'LSB': -1}
# FT8- ja FT4-taajuudet: leveä jatkuva signaali näyttää puheelta
DIGI = [x * 1000 for x in (1840, 3573, 3575, 5357, 7047, 7074, 10136, 10140, 14074, 14080, 18100, 18104, 21074, 21140, 24915, 24919, 28074, 28180, 50313, 50318, 70154)]


def spectrum(frames):
    """Yksi kuva monesta: hetkelliset rasahdukset jäävät pois, tavuittain vaihteleva puhe jää."""
    frames = [x for x in frames if x[:2] == frames[-1][:2]] if frames else []
    if len(frames) < 4:
        return None
    lo, hi = frames[-1][:2]
    a = np.stack([np.frombuffer(x[2], np.uint8) for x in frames]).astype(float)
    base = np.median(a, axis=1, keepdims=True)          # koko kuvan nostava rasahdus tasataan pois
    y = np.percentile(a - base + np.median(base), PART, axis=0)
    return lo, hi, np.convolve(np.pad(y, 1, 'edge'), np.ones(3) / 3, 'valid')


def voices(frames, side, ease=1.0):
    """Puheasemat spektrissä: [(virityskohta, voimakkuus)]. Puhe on 2-3 kHz leveä kaista, jonka kantoaallon puoleinen
    reuna on jyrkkä. Rutina nostaa koko spektriä, kantoaalto ja sähkötys ovat kapeita. None = kuvia on liian vähän."""
    pic = spectrum(frames)
    if pic is None:
        return None
    lo, hi, y = pic
    step, mid = (hi - lo) / len(y), float(np.median(y))
    need = max(CLEAR, 5 * (mid - float(np.percentile(y, 25)))) * ease
    total = np.concatenate([[0], np.cumsum(y)])

    def level(a, b):
        i, j = sorted(((a - lo) / step, (b - lo) / step))
        i, j = max(0, round(i)), min(len(y), round(j))
        return (total[j] - total[i]) / (j - i) if j > i else mid

    def score(f):
        a, b = f + side * 300, f + side * 2400
        if min(a, b) < lo or max(a, b) > hi:
            return 0
        inside = level(a, b)
        got = min(inside - mid, inside - level(f - side * 1000, f - side * 100))
        if got < need * 0.7 or inside - level(f + side * 3000, f + side * 3800) < 0.4 * got:
            return 0
        i, j = sorted((round((a - lo) / step), round((b - lo) / step)))
        return got if np.mean(y[i:j] > mid + 0.35 * (inside - mid)) >= 0.7 else 0

    grid = np.arange(np.ceil(lo / 100) * 100, hi, 100)
    s, out = np.array([score(f) for f in grid]), []
    while len(s) and s.max() >= need:
        i = int(s.argmax())
        f, top = int(grid[i]), float(s[i])
        whole = round(f / 1000) * 1000              # useimmat ovat tasakilohertsillä
        if abs(f - whole) <= SNAP and score(whole) >= 0.8 * top:
            f = whole
        if not any(-1000 <= f - x <= 3000 for x in DIGI):
            out.append((f, round(top)))
        s[abs(grid - grid[i]) < 2500] = 0
    return sorted(out)


def busy(frames, mode, dial, ease=1.0):
    """Muistipaikka: taajuus on jo oikea, joten riittää, että siinä on ympäristöään vahvempi signaali.
    Verrataan muihin yhtä leveisiin kaistoihin: rutina nostaa niitäkin."""
    frames = [x for x in frames if x[:2] == frames[-1][:2]] if frames else []
    if len(frames) < 4:
        return None
    lo, hi = frames[-1][:2]
    y = np.stack([np.frombuffer(x[2], np.uint8) for x in frames]).astype(float)
    y = (y - np.median(y, axis=1, keepdims=True)).mean(axis=0)
    side = SIDE.get(mode, 0)
    a, b = sorted((dial + side * 300, dial + side * 2400)) if side else (dial - 400, dial + 400) if mode in ('CW', 'CW-R') else (dial - 2500, dial + 2500)
    step = (hi - lo) / len(y)
    n, k = max(1, round((b - a) / step)), round((a - lo) / step)
    w = np.convolve(y, np.ones(n) / n, 'valid')
    if not 0 <= k < len(w):
        return None
    q1, mid, q3 = np.percentile(w, (25, 50, 75))
    return bool(w[k] - mid >= ease * max(4, 3.5 * min(q3 - mid, mid - q1) / 0.67))


def find(frames, mode, dial):
    """Onko viritetyllä kohdalla asema: (on, virityskohta). None = kuvia on liian vähän."""
    if mode in SIDE:
        v = voices(frames, SIDE[mode])
        near = [x for x in v or () if abs(x[0] - dial) <= 1500]
        return None if v is None else (True, max(near, key=lambda x: x[1])[0]) if near else (False, dial)
    pic = spectrum(frames)
    if pic is None:
        return None
    lo, hi, y = pic
    step = (hi - lo) / len(y)
    hz, wide = lo + (np.arange(len(y)) + 0.5) * step, 700 if mode in ('CW', 'CW-R') else 4000
    near = np.flatnonzero(abs(hz - dial) <= wide + step)
    if not len(near):
        return None
    q1, mid = np.percentile(y, (25, 50))
    top = int(near[np.argmax(y[near])])
    if y[top] - mid < max(8, 6 * (mid - q1)):
        return False, dial
    round_to = 1000 if mode == 'AM' else 50
    return True, int(round(hz[top] / round_to) * round_to)


class Floor:
    """Pohjakohina viimeisimmistä lukemista. Neljännes hiljaisimmista kestää asemiakin joukossa."""

    def __init__(self):
        self.s = collections.deque(maxlen=60)

    def add(self, s):
        self.s.append(s)

    def limit(self, fm):
        if not self.s:
            return FM_FLOOR + OVER if fm else None
        low = sorted(self.s)[len(self.s) // 4]
        return (min(low, FM_FLOOR) if fm else low) + OVER


class Scan:
    def __init__(self, station):
        self.st, self.task = station, None
        self.hold, self.next, self.passed = False, False, []
        self.pics, self.span = collections.deque(maxlen=200), None
        self.tape = None        # vianhakua varten: kuvat tiedostoon, jos kansio 'selaus' on tehty

    def state(self):
        return {'k': 'scan', 'on': bool(self.task), 'hold': self.hold}

    def picture(self, now, lo, hi, pts):
        if self.task:
            self.pics.append((lo, hi, pts, now))
            if self.tape is not None and len(self.tape) < 12000:
                self.tape.append((now, lo, hi, self.st.radio.state.get('s', 0) if self.st.radio else 0, pts))

    def look(self, r, since):
        return find([x for x in self.pics if x[3] >= since], r.state.get('mode'), r.state.get('freq', 0))

    def tell(self, hold):
        self.hold = hold
        self.st.broadcast(self.state())

    async def begin(self, r, m):
        await self.stop()
        if r.keyer.on or not r.state.get('link') or not r.state.get('freq'):
            return 'Selaus ei ala nyt'
        if m.get('mem'):
            places = [ch for ch, x in sorted(r.mem.items()) if not x.get('empty')]
            if len(places) < 2:
                return 'Hae ensin muistit. Selaukseen tarvitaan ainakin kaksi.'
        else:
            lo, hi, step = (m.get(k) for k in ('lo', 'hi', 'step'))
            if not all(type(x) is int for x in (lo, hi, step)) or not (30000 <= lo < hi <= 74800000 and step >= 100 and 1 <= (hi - lo) // step <= 3000):
                return 'Selaus ei ala nyt'
            places = list(range(lo, hi + 1, step))
            here = next((i for i, f in enumerate(places) if f > r.state['freq']), 0)
            places = places[here:] + places[:here]
        if r.state.get('split'):
            self.st.split_off(r)
        self.passed, self.next, self.span = [], False, None
        self.pics.clear()
        self.dir = self.st.msgs.home / 'selaus'
        self.tape = [] if self.dir.is_dir() else None
        self.task = asyncio.create_task(self.run(r, places, bool(m.get('mem'))))
        self.tell(False)
        return None

    async def stop(self):
        t, self.task = self.task, None
        if t:
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
            self.tell(False)

    def skip(self):
        self.next = True

    def ok(self, r):
        return self.st.radio is r and r.state.get('link') and not r.keyer.on and not r.state.get('tx') and self.st.clients

    async def hear(self, r, seconds):
        """S-lukemat annetulta ajalta, suurin ensin."""
        end, got = time.monotonic() + seconds, []
        while time.monotonic() < end:
            got.append(r.state.get('s', 0))
            await asyncio.sleep(0.05)
        return sorted(got, reverse=True)

    def over(self, p, mem):
        """Ohitettu asema: siihen ei pysähdytä uudelleen, ei myöskään viereiseltä askeleelta."""
        return any(p == a if mem else a <= p <= b for a, b in self.passed)

    async def run(self, r, places, mem):
        floors = collections.defaultdict(Floor)
        try:
            if mem or r.state.get('mode') != 'FM':
                await self.narrow(r)
            if not mem and r.state.get('mode') in SIDE:
                await self.hops(r, min(places), max(places))
                return
            while self.ok(r):
                left, beyond = [p for p in places if not self.over(p, mem)], None
                if not left:
                    return
                for p in left:
                    if not self.ok(r):
                        return
                    if self.over(p, mem) or beyond and beyond[0] <= p <= beyond[1]:
                        continue
                    if mem:
                        r.send(*civ.recall(p))
                    else:
                        r.send(civ.set_freq(p), freq=p)
                    while r.queue and self.ok(r):
                        await asyncio.sleep(0.02)
                    await asyncio.sleep(SETTLE_S)
                    fm, floor = r.state.get('mode') == 'FM', floors[p if mem else 0]
                    if mem and not fm:
                        t0 = time.monotonic()
                        await asyncio.sleep(1.2)
                        on = busy([x for x in self.pics if x[3] >= t0], r.state.get('mode'), r.state.get('freq', 0))
                        log.info('muisti %s: %s %s, S %s, asema %s', p, r.state.get('freq'), r.state.get('mode'), r.state.get('s'), on)
                        if on is not None:
                            if on:
                                await self.stay(r, 0, False, mem=True)
                                if self.next:
                                    self.next = False
                                    self.passed.append((p, p))
                            continue
                    s, limit = (await self.hear(r, LISTEN_S))[0], floor.limit(fm)
                    if limit is not None and s > limit and await self.station(r, p, limit, mem, fm):
                        f, wide = r.state.get('freq', 0), 0 if mem or fm else WIDE.get(r.state.get('mode'), 600)
                        await self.stay(r, limit, fm)
                        beyond = None if mem else (min(p, f - wide), max(p, f + wide))
                        if self.next:       # ohitettu: ei pysähdytä siihen enää tällä selauksella
                            self.next = False
                            self.passed.append((p, p) if mem else beyond)
                    else:
                        floor.add(s)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception('selaus')
        finally:
            if self.span and self.st.radio is r:
                r.send(civ.set_span(self.span), span=self.span)
            self.span = None
            if self.tape:
                np.savez(self.dir / ('%d.npz' % (time.time() // 60 % 20)), t=[x[0] for x in self.tape], lo=[x[1] for x in self.tape], hi=[x[2] for x in self.tape], s=[x[3] for x in self.tape], y=np.stack([np.frombuffer(x[4], np.uint8) for x in self.tape]))
            self.tape = None
            if self.task is asyncio.current_task():
                self.task = None
                self.tell(False)

    async def hops(self, r, lo, hi):
        """SSB: puheasemat haetaan spektristä, 40 kHz kerrallaan."""
        side, start = SIDE[r.state['mode']], r.state['freq']
        n = max(1, -(-(hi - lo) // HOP))
        centers = [round((lo + (hi - lo) * (i + 0.5) / n) / 1000) * 1000 for i in range(n)]
        i = min(range(n), key=lambda k: abs(centers[k] - start))
        while self.ok(r):
            c, i = centers[i % n], i + 1
            await self.go(r, c)
            t0 = time.monotonic()
            await asyncio.sleep(LOOK_S)
            found = voices([x for x in self.pics if x[3] >= t0], side)
            log.info('alue %d: %s', c // 1000, found)
            half = (hi - lo) / n / 2 + 500
            for f, _ in found or ():
                if not self.ok(r):
                    return
                if not lo <= f <= hi or f <= start < f + 1000 or abs(f - c) > half or self.over(f, False):
                    continue
                await self.go(r, f)
                await self.stay(r, 0, False, side)
                if self.next:
                    self.next = False
                    self.passed.append((f - 1500, f + 1500))
            start = 0

    async def go(self, r, f):
        r.send(civ.set_freq(f), freq=f)
        while r.queue and self.ok(r):
            await asyncio.sleep(0.02)
        await asyncio.sleep(SETTLE_S)

    async def narrow(self, r):
        end = time.monotonic() + 6
        while not r.state.get('span') and self.ok(r) and time.monotonic() < end:     # radio on juuri avattu
            await asyncio.sleep(0.1)
        if r.state.get('span', SPAN) != SPAN:
            self.span = r.state['span']
            r.send(civ.set_span(SPAN), span=SPAN)

    async def station(self, r, p, limit, mem, fm):
        """Onko täällä asema eikä yksittäinen rasahdus? Virittää samalla aseman kohdalle."""
        t0 = time.monotonic()
        await asyncio.sleep(0.15)           # vahva edellinen asema vaimenee mittarista hitaasti
        s = await self.hear(r, 0.4)
        if s[len(s) // 2] <= limit:         # rasahdus on ohi puolessa ajasta
            return False
        if fm:
            return True
        await asyncio.sleep(max(0, t0 + LOOK_S - time.monotonic()))
        seen = self.look(r, t0)
        log.info('kohta %s: S %s, raja %s, spektri %s', r.state.get('freq'), s[0], limit, seen)
        if seen is None:                    # radio ei anna spektriä: S-mittari ratkaisee
            return True
        if seen[0] and not mem and seen[1] != p and abs(seen[1] - p) <= 4000:
            r.send(civ.set_freq(seen[1]), freq=seen[1])
        return seen[0]

    async def stay(self, r, limit, fm, side=0, mem=False):
        self.next = False
        self.tell(True)
        last = time.monotonic()
        while self.ok(r) and not self.next and time.monotonic() - last < QUIET_S:
            if mem:
                if busy([x for x in self.pics if x[3] >= time.monotonic() - LOOK_S], r.state.get('mode'), r.state.get('freq', 0), 0.6) is not False:
                    last = time.monotonic()
                await asyncio.sleep(0.2)
                continue
            if side:
                f, v = r.state.get('freq', 0), voices([x for x in self.pics if x[3] >= time.monotonic() - LOOK_S], side, 0.6)
                if v and any(abs(x[0] - f) <= 700 for x in v):
                    last = time.monotonic()
                await asyncio.sleep(0.2)
                continue
            if r.state.get('s', 0) > limit - 8:
                seen = None if fm else self.look(r, time.monotonic() - LOOK_S)
                if seen is None or seen[0]:             # pelkkä rutina ei pidä radiota paikallaan
                    last = time.monotonic()
            await asyncio.sleep(0.1)
        if self.task is asyncio.current_task():
            self.tell(False)
