"""Selaus: radio käy bandin tai muistipaikat läpi ja pysähtyy, kun jotain kuuluu. Vain vastaanottoa, ei koskaan lähetystä."""
import asyncio
import collections
import logging
import time

from . import civ

log = logging.getLogger('selaus')

STOPS = {'freq', 'mode', 'recall', 'store', 'mems', 'split', 'swap', 'msg', 'cw', 'cwkey', 'tone', 'tuner', 'radio', 'setfix', 'give'}
SETTLE_S = 0.2          # vastaanotin ja S-mittari asettuvat uudelle taajuudelle
LISTEN_S = 0.2
OVER = 26               # näin paljon pohjakohinan yli (noin kaksi S-yksikköä) on asema
FM_FLOOR = 40           # FM:llä pohja on lähes nolla; paikallinen häiriö ei saa nostaa rajaa liikaa
QUIET_S = 3.0           # asema on ollut hiljaa näin kauan: jatketaan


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
        self.hold, self.next, self.passed = False, False, set()

    def state(self):
        return {'k': 'scan', 'on': bool(self.task), 'hold': self.hold}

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
        self.passed, self.next = set(), False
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
        """Suurin S-lukema annetussa ajassa."""
        end, top = time.monotonic() + seconds, 0
        while time.monotonic() < end:
            top = max(top, r.state.get('s', 0))
            await asyncio.sleep(0.05)
        return top

    async def run(self, r, places, mem):
        floors = collections.defaultdict(Floor)
        try:
            while self.ok(r):
                left = [p for p in places if p not in self.passed]
                if not left:
                    return
                for p in left:
                    if not self.ok(r):
                        return
                    if mem:
                        r.send(*civ.recall(p))
                    else:
                        r.send(civ.set_freq(p), freq=p)
                    while r.queue and self.ok(r):
                        await asyncio.sleep(0.02)
                    await asyncio.sleep(SETTLE_S)
                    fm, floor = r.state.get('mode') == 'FM', floors[p if mem else 0]
                    s, limit = await self.hear(r, LISTEN_S), floor.limit(fm)
                    # vahva asema vaimenee mittarista hitaasti: varmistetaan, että tämä kuuluu yhä
                    if limit is not None and s > limit and await self.hear(r, 0.15) and await self.hear(r, 0.25) > limit:
                        await self.stay(r, p, limit)
                    else:
                        floor.add(s)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception('selaus')
        finally:
            if self.task is asyncio.current_task():
                self.task = None
                self.tell(False)

    async def stay(self, r, p, limit):
        self.next = False
        self.tell(True)
        last = time.monotonic()
        while self.ok(r) and not self.next and time.monotonic() - last < QUIET_S:
            if r.state.get('s', 0) > limit - 8:
                last = time.monotonic()
            await asyncio.sleep(0.05)
        if self.next:               # ohitettu (esim. häiriö): ei pysähdytä siihen enää tällä selauksella
            self.next = False
            self.passed.add(p)
        if self.task is asyncio.current_task():
            self.tell(False)
