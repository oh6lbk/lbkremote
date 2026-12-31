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
LOOK_S = 1.0            # spektriä katsotaan näin kauan ennen päätöstä
CLEAR = 8               # asema erottuu spektrissä ympäristöstään vähintään näin paljon
WIDE = {'LSB': 2800, 'USB': 2800, 'AM': 4500}       # kuinka lähellä seuraava askel kuulisi yhä samaa asemaa
EDGE = 200              # puheen matalin ääni on noin näin kaukana virityskohdasta


def find(frames, mode, dial):
    """Aseman paikka spektrissä: (erottuuko se, virityskohta). Rutina nostaa koko spektriä, asema vain omaa kohtaansa.
    Palauttaa None, jos kuvia on liian vähän."""
    frames = [x for x in frames if x[:2] == frames[-1][:2]] if frames else []
    if len(frames) < 4:
        return None
    lo, hi = frames[-1][:2]
    y = np.mean([np.frombuffer(x[2], np.uint8) for x in frames], axis=0)
    step = (hi - lo) / len(y)
    y = np.convolve(y, np.ones(3) / 3, 'same')
    hz = lo + (np.arange(len(y)) + 0.5) * step
    side = {'USB': 1, 'LSB': -1}.get(mode, 0)
    a, b = sorted((dial, dial + side * 3000)) if side else (dial - 700, dial + 700) if mode in ('CW', 'CW-R') else (dial - 4000, dial + 4000)
    near = np.flatnonzero((hz >= a - step) & (hz <= b + step))
    if not len(near):
        return None
    q1, mid = np.percentile(y, (25, 50))
    top = int(near[np.argmax(y[near])])
    if y[top] - mid < max(CLEAR, 6 * (mid - q1)):       # alapuolinen hajonta: muut asemat eivät kasvata sitä
        return False, dial
    if not side:
        round_to = 1000 if mode == 'AM' else 50
        return True, int(round(hz[top] / round_to) * round_to)
    # puheen kantoaallon puoleinen reuna on jyrkkä: siitä nähdään, mihin asema on viritetty
    half, i = mid + (y[top] - mid) * 0.4, top
    while 0 < i < len(y) - 1 and y[i] > half:
        i -= side
    f = hz[i] + side * step / 2 - side * EDGE
    whole = round(f / 1000) * 1000              # useimmat ovat tasakilohertsillä
    return True, int(whole if abs(f - whole) <= 350 or step > 150 else round(f / 100) * 100)


class Floor:
    """Pohjakohina viimeisimmistä lukemista. Neljännes hiljaisimmista kestää asemiakin joukossa."""

    def __init__(self):
        self.s = collections.deque(maxlen=60)

    def add(self, s):
        self.s.append(s)

    def limit(self, fm):
        if not self.s:
            return None
        low = sorted(self.s)[len(self.s) // 4]
        return (min(low, FM_FLOOR) if fm else low) + OVER


class Scan:
    def __init__(self, station):
        self.st, self.task = station, None
        self.hold, self.next, self.passed = False, False, []
        self.pics, self.span = collections.deque(maxlen=60), None

    def state(self):
        return {'k': 'scan', 'on': bool(self.task), 'hold': self.hold}

    def picture(self, now, lo, hi, pts):
        if self.task:
            self.pics.append((lo, hi, pts, now))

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
            if not mem and r.state.get('mode') != 'FM':
                await self.narrow(r)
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
            if self.task is asyncio.current_task():
                self.task = None
                self.tell(False)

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

    async def stay(self, r, limit, fm):
        self.next = False
        self.tell(True)
        last = time.monotonic()
        while self.ok(r) and not self.next and time.monotonic() - last < QUIET_S:
            if r.state.get('s', 0) > limit - 8:
                seen = None if fm else self.look(r, time.monotonic() - LOOK_S)
                if seen is None or seen[0]:             # pelkkä rutina ei pidä radiota paikallaan
                    last = time.monotonic()
            await asyncio.sleep(0.1)
        if self.task is asyncio.current_task():
            self.tell(False)
