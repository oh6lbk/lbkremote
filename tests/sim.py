"""Simuloitu IC-7300 pseudopäätteen päässä sekä valeäänikortti. Ei koske oikeaan radioon."""
import math
import os
import random
import struct
import sys
import termios
import threading
import time
import tty

from lbk import civ, settings


class FakeRadio(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.master, slave = os.openpty()
        tty.setraw(slave)
        self.slave_name = os.ttyname(slave)
        self.keep = slave
        self.freq, self.mode, self.tx, self.swr, self.mute = 3699000, 0, False, 20, False
        self.standby = False    # sammutettu radio vastaa kaapelista vain kieltävästi (0xFA)
        self.levels = {c: 128 for c in (*civ.LEVELS.values(), 9)}
        self.switches = {c: 0 for c in civ.SWITCHES.values()}
        self.data, self.tuner, self.span, self.ignore_off = 0, 0, 100000, 0
        self.leads, self.tx_at = [], 0
        self.fil, self.att, self.amp, self.agc, self.rit, self.rit_on = 2, 0, 0, 2, b'\x90\x99\x00', 0
        self.split, self.other, self.sent_on = False, (7100000, 0), None
        self.wpm, self.text, self.stopped = 85, '', 0
        self.log, self.mem, self.memch = [], {1: (145500000, 5, b'OH6 TOISTIN'[:10])}, 1
        self.cfg = {n: v for n, v in civ.SETUP.values()}; self.speed = None      # speed: radion oma nopeus, None = mikä tahansa
        self.s_at = lambda f: int(60 + 50 * abs(math.sin(time.time())))        # S-mittari taajuuden mukaan
        self.scope = False      # radio lähettää spektriä vasta pyydettäessä ja unohtaa pyynnön sammuessaan
        self.center = 0         # spektri suodattimen keskikohdan ympärillä, kuten tehdasasetuksilla
        self.voice, self.crackle = None, lambda: False        # (virityskohta, puoli +1/-1, puhuuko) ja sähkörutina
        self.start()

    def open(self):
        fd = os.open(self.slave_name, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        a = termios.tcgetattr(fd); a[4] = a[5] = termios.B115200; termios.tcsetattr(fd, termios.TCSANOW, a); termios.tcflush(fd, termios.TCIOFLUSH)      # kuten open_serial
        return fd

    def wrong_speed(self): return self.speed is not None and termios.tcgetattr(self.keep)[4] != self.speed

    def say(self, *d):
        if not self.mute and not self.wrong_speed():
            os.write(self.master, bytes((0xFE, 0xFE, civ.PC, civ.RADIO, *d, 0xFD)))

    def run(self):
        buf, pic = b'', 0
        import select
        while True:
            if select.select([self.master], [], [], 0.02)[0]:
                buf += os.read(self.master, 4096)
                while b'\xfd' in buf:
                    one, buf = buf.split(b'\xfd', 1)
                    self.got(one[one.rfind(b'\xfe\xfe') + 4:])
            if time.monotonic() > pic:
                pic = time.monotonic() + 0.07
                self.picture()

    def got(self, m):
        if self.wrong_speed() or not m: return
        c, d = m[0], m[1:]
        if len(self.log) < 5000:
            self.log.append((time.monotonic(), m))
        if c == 0x18 and d: self.standby = d[0] == 0; self.scope = self.tx = False; self.say(0xFB)
        elif self.standby: self.say(0xFA)
        elif c == 3: self.say(3, *civ.bcd_le(self.freq))
        elif c == 4: self.say(4, self.mode, self.fil)
        elif c == 5: self.freq = civ.from_bcd_le(d); self.say(0xFB)
        elif c == 6: self.mode = d[0]; self.say(0xFB)
        elif c == 7 and d == b'\xa0': self.other = (self.freq, self.mode); self.say(0xFB)
        elif c == 7 and d == b'\xb0': (self.freq, self.mode), self.other = self.other, (self.freq, self.mode); self.say(0xFB)
        elif c == 0x11 and not d: self.say(0x11, self.att)
        elif c == 0x11: self.att = d[0]; self.say(0xFB)
        elif c == 0x16 and d[0] in (2, 0x12):
            k = 'amp' if d[0] == 2 else 'agc'
            if len(d) == 1: self.say(0x16, d[0], getattr(self, k))
            else: setattr(self, k, d[1]); self.say(0xFB)
        elif c == 0x1A and d == b'\x03': self.say(0x1A, 3, {1: 0x34, 2: 0x28, 3: 0x22}[self.fil])
        elif c == 0x21 and d == b'\x00': self.say(0x21, 0, *self.rit)
        elif c == 0x21 and d == b'\x01': self.say(0x21, 1, self.rit_on)
        elif c == 0x21 and d[0] == 0: self.rit = d[1:]; self.say(0xFB)
        elif c == 0x21 and d[0] == 1: self.rit_on = d[1]; self.say(0xFB)
        elif c == 0x26 and len(d) == 4: self.mode, self.data, self.fil = d[1:]; self.say(0xFB)
        elif c == 0x0F and not d: self.say(0x0F, int(self.split))
        elif c == 0x0F: self.split = d[0] == 1; self.say(0xFB)
        elif c == 0x25 and d == b'\x01': self.say(0x25, 1, *civ.bcd_le(self.other[0]))
        elif c == 0x25 and d[0] == 1: self.other = (civ.from_bcd_le(d[1:]), self.other[1]); self.say(0xFB)
        elif c == 0x17:
            if d == b'\xff': self.stopped += 1
            elif self.tx and self.mode in (3, 7): self.text += d.decode(); self.leads.append(time.monotonic() - self.tx_at)
            self.say(0xFB)
        elif c == 0x14 and d == b'\x0c': self.say(0x14, 0x0C, *civ.bcd(self.wpm))
        elif c == 0x14 and d[0] == 0x0C: self.wpm = civ.from_bcd(d[1:]); self.say(0xFB)
        elif c == 0x14 and len(d) == 1: self.say(0x14, d[0], *civ.bcd(self.levels[d[0]]))
        elif c == 0x14: self.levels[d[0]] = civ.from_bcd(d[1:]); self.say(0xFB)
        elif c == 0x16 and len(d) == 1: self.say(0x16, d[0], self.switches[d[0]])
        elif c == 0x16: self.switches[d[0]] = d[1]; self.say(0xFB)
        elif c == 0x15:
            v = {2: self.meter(), 0x11: 143 if self.tx else 0, 0x12: self.swr if self.tx else 0, 0x13: 40 if self.tx else 0}[d[0]]
            self.say(0x15, d[0], *civ.bcd(v))
        elif c == 0x1C and len(d) == 1: self.say(0x1C, d[0], int(self.tx) if d[0] == 0 else self.tuner)
        elif c == 0x1C and d[0] == 0:
            if not d[1] and self.ignore_off: self.ignore_off -= 1; return
            if d[1] and not self.tx: self.tx_at = time.monotonic(); self.sent_on = self.other if self.split else (self.freq, self.mode)
            self.tx = bool(d[1]); self.say(0xFB)
        elif c == 0x1C: self.tuner = 1 if d[1] else 0; self.say(0xFB)
        elif c == 0x1A and d[:1] == b'\x06':
            if len(d) == 1: self.say(0x1A, 6, self.data, 1)
            else: self.data = d[1]; self.say(0xFB)
        elif c == 0x1A and d[:1] == b'\x05':
            n = civ.from_bcd(d[1:3])
            if len(d) == 3: self.say(0x1A, 5, *d[1:3], self.cfg[n])
            else: self.cfg[n] = d[3]; self.say(0xFB)
        elif c == 0x1A and d[:1] == b'\x00':
            ch = civ.from_bcd(d[1:3]); e = self.mem.get(ch)
            self.say(0x1A, 0, *d[1:3], *([0xFF] if not e else [0, *civ.bcd_le(e[0]), e[1], 1, *([0] * 21), *e[2].ljust(10)]))
        elif c == 0x08 and d: self.memch = civ.from_bcd(d)
        elif c == 0x0A and self.memch in self.mem: self.freq, self.mode = self.mem[self.memch][:2]
        elif c == 0x09: self.mem[self.memch] = (self.freq, self.mode, b'')
        elif c == 0x27 and d[:1] == b'\x11':
            if not self.mute: self.scope = d[1] == 1; self.say(0xFB)
        elif c == 0x27 and d[:1] == b'\x15':
            if len(d) == 2: self.say(0x27, 0x15, 0, *civ.bcd_le(self.span))
            else: self.span = civ.from_bcd_le(d[2:]); self.say(0xFB)
        else: self.say(0xFB)

    def meter(self):
        if self.voice and self.voice[2]():
            v = max(0, 1 - abs(self.freq - self.voice[0]) / 2400)
            if v: return max(self.s_at(self.freq), int(50 + 110 * v ** .3) - random.randint(0, 25))
        return self.s_at(self.freq) + (random.choice((0, 60, 80)) if self.crackle() else 0)

    def picture(self):
        if self.tx or self.standby or not self.scope: return
        mid = self.freq + ({0: -1500, 1: 1500}.get(self.mode, 0) if self.center == 0 else 0)
        lo, w, t = mid - self.span, 2 * self.span, time.time()
        p = [random.randint(14, 26) for _ in range(475)]
        def sig(f, width, a):
            c = (f - lo) / w * 475
            for i in range(max(0, int(c - 4 * width)), min(475, int(c + 4 * width) + 1)):
                p[i] = min(160, int(p[i] + a * math.exp(-((i - c) / width) ** 2)))
        sig(3697500, 5, 40 + 50 * abs(math.sin(2.3 * t))); sig(3655000, 1.2, 75); sig(3741000, 4, 30 + 60 * abs(math.sin(1.7 * t)))
        if t % 1.6 < .8: sig(3716000, 1.2, 110)
        if self.mode == 5 and self.s_at(self.freq) >= 60: sig(self.freq, 3, 110)
        if self.voice and self.voice[2]():
            f0, side, _ = self.voice
            for i in range(475):
                a = (lo + (i + .5) * w / 475 - f0) * side
                if 200 < a < 2700: p[i] = min(160, int(p[i] + 70 * (1 - a / 4500) * random.uniform(.1, 1)))
        if self.crackle(): p = [min(160, x + (random.randint(30, 90) if random.random() < .3 else 0)) for x in p]
        self.say(0x27, 0, 0, 1, 0x11, 0, *civ.bcd_le(mid), *civ.bcd_le(self.span), 0)
        for i in range(2, 12):
            self.say(0x27, 0, 0, *civ.bcd(i, 1), 0x11, *p[(i - 2) * 50:(i - 1) * 50])


class FakeServices:
    def __init__(self): self.other, self.used, self.calls = True, False, []
    async def other_active(self): return self.other
    async def other_in_use(self): return self.used
    async def stop_other(self): self.other = False; self.calls.append('stop'); return True
    async def start_other(self): self.other = True; self.calls.append('start'); return True
    allowed = works = True
    async def may_halt(self, how): return self.allowed
    async def halt(self, how): self.calls.append(how); return self.works
    def restart(self): self.calls.append('restart')


# 440 Hz oikeassa tahdissa / kaikki vastaan
REC = [sys.executable, '-c', '''
import math,struct,sys,time
d=struct.pack("<48000h",*(int(8000*math.sin(2*math.pi*440*i/48000)) for i in range(48000)))      # valmiiksi laskettu sekunti: hidas kone ehtii tahtiin
t=time.monotonic();n=0
while 1:
    k=n%48000*2;sys.stdout.buffer.write(d[k:k+1920]);sys.stdout.buffer.flush()
    n+=960;time.sleep(max(0,t+n/48000-time.monotonic()))''']


def morse(text, wpm=20, snr=20, hz=600, pause=1.0, fade=0, hand=0):
    """Sähkötystä kohinassa; snr on dB puhekaistalla, fade häipymisen syvyys, hand käden epätasaisuus."""
    import numpy as np
    codes, dot = {v: k for k, v in civ.MORSE.items()}, 48000 * 1.2 / wpm
    keys = [(0, 48000 * pause)]
    for word in text.split():
        for c in word:
            for x in codes[c]:
                keys += [(1, dot if x == '.' else 3 * dot), (0, dot)]
            keys.append((0, 2 * dot))
        keys.append((0, 4 * dot))
    rng = np.random.default_rng(7)
    e = np.concatenate([np.full(int(n * (1 + hand * rng.normal())), float(on)) for on, n in [*keys, (0, 120000)]])
    e = np.convolve(e, np.hanning(240) / np.hanning(240).sum(), 'same')
    e *= 1 - fade / 2 + fade / 2 * np.sin(np.arange(len(e)) * 2 * np.pi / 4 / 48000)      # 4 s:n jakso
    f = np.fft.rfft(np.random.default_rng(1).normal(size=len(e)))
    hzs = np.fft.rfftfreq(len(e), 1 / 48000)
    f[(hzs < 200) | (hzs > 2700)] = 0
    noise = np.fft.irfft(f, len(e))
    noise *= 3000 / 2 ** .5 / 10 ** (snr / 20) / noise.std()
    return np.clip(3000 * e * np.sin(2 * np.pi * hz * np.arange(len(e)) / 48000) + noise, -32000, 32000).astype(np.int16)


def play_from(pcm):
    """Äänikortti, joka toistaa annettua ääntä oikeassa tahdissa."""
    import tempfile
    path = tempfile.mktemp()
    pcm.tofile(path)
    return [sys.executable, '-c', '''
import sys,time
d=open(sys.argv[1],"rb").read();t=time.monotonic();n=0
while 1:
    b=d[n*1920:n*1920+1920] if (n+1)*1920<=len(d) else b""
    if not b: d,t,n=d,time.monotonic(),0;continue
    sys.stdout.buffer.write(b);sys.stdout.buffer.flush();n+=1;time.sleep(max(0,t+n*.02-time.monotonic()))''', path]


def play_to(path):
    return ['sh', '-c', 'cat > ' + path]


if __name__ == '__main__':      # python3 -m tests.sim : sivun kokeilu osoitteessa localhost:8721
    import logging, tempfile
    from lbk.server import Pin, Station, serve
    logging.basicConfig(level=logging.INFO)
    logging.getLogger('aiohttp.access').setLevel(logging.WARNING)
    f = FakeRadio()
    home = tempfile.mkdtemp()
    settings.PATH = home + '/asetukset.ini'
    rec = REC
    if 'uusi' in sys.argv: f.cfg.update({66: 2, 78: 2})        # radio tehdasasetuksilla
    if 'hidas' in sys.argv: f.speed = termios.B19200
    if 'asema' in sys.argv: f.s_at, f.voice = (lambda hz: 45 + int(time.time() * 7) % 9), (3706000, -1, lambda: time.time() % 20 < 14)
    if 'cw' in sys.argv:
        f.mode, rec = 3, play_from(morse('CQ CQ DE OH6LBK OH6LBK PSE K', 20, 5))
    serve(Station(FakeServices(), f.open, rec, play_to('/dev/null'), home=home), Pin(home + '/c.json'), int(sys.argv[1]) if len(sys.argv) > 1 else 8721)
