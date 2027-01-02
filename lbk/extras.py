"""Viestimuistit, loki ja DX-vihjeet. Tiedostot ovat käyttäjän asetuskansiossa, eivät koskaan ohjelman mukana."""
import asyncio
import fractions
import json
import logging
import os
import pathlib
import queue
import re
import shutil
import threading
import time

import av
import numpy as np
from aiohttp import ClientSession, ClientTimeout

from . import VERSION, audio, civ, renew

try:
    with open(os.environ.get('LBK_MODEL', '/proc/device-tree/model'), errors='replace') as _f:
        PI = 'Raspberry' in _f.read()
except OSError:
    PI = False              # tavallinen Linux-tietokone: sivulta ei voi sammuttaa sitä
from .settings import S

log = logging.getLogger('lisat')

BANDS = ((1.8, 2, '160m'), (3.5, 4, '80m'), (5.06, 5.45, '60m'), (7, 7.3, '40m'), (10.1, 10.15, '30m'), (14, 14.35, '20m'),
         (18.068, 18.168, '17m'), (21, 21.45, '15m'), (24.89, 24.99, '12m'), (28, 29.7, '10m'), (50, 54, '6m'), (70, 71, '4m'))
CALL = re.compile(r'(?=.*\d)(?=.*[A-Z])[A-Z0-9/]{3,20}')


def band(hz):
    return next((n for a, b, n in BANDS if a <= hz / 1e6 <= b), '')


def write(path, data):
    """Kokonaan tai ei ollenkaan: virtakatko ei jätä vajaata tiedostoa."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    with open(tmp, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


async def whole(r, limit):
    """Koko vastaus: read(n) antaa vain sen, mikä on jo ehtinyt perille."""
    data = b''
    while len(data) < limit:
        part = await r.content.read(limit - len(data))
        if not part:
            break
        data += part
    return data


class Messages:
    """Neljä CW-tekstiä ja kolme nauhoitettua puheviestiä."""
    CW, VOICE, MAX_S, TYPED = 4, 3, 20, 500
    CODES = {sign: code for code, sign in civ.MORSE.items() if len(sign) == 1}

    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.file = self.home / 'cw-viestit.json'
        me = S['callsign'].upper()
        self.cw = ['CQ CQ DE %s %s K' % (me, me) if me else 'CQ CQ', 'TU 73', '', '']
        try:
            old = json.loads(self.file.read_text())
            self.cw = [str(x) for x in old][:self.CW] + [''] * (self.CW - len(old))
        except (OSError, ValueError, TypeError):
            pass

    @classmethod
    def signs(cls, text):
        return ''.join(ch for ch in str(text).upper() if ch in cls.CODES or ch == ' ')

    @classmethod
    def clean(cls, text):
        return ' '.join(cls.signs(text).split())[:80]

    def set_cw(self, n, text):
        self.cw[n] = self.clean(text)
        write(self.file, json.dumps(self.cw, ensure_ascii=False).encode())

    def path(self, n):
        return self.home / ('puhe%d.raw' % (n + 1))

    def set_voice(self, n, blocks):
        """Painalluksen napsahdukset pois alusta ja lopusta."""
        pcm = np.concatenate(blocks) if blocks else np.zeros(0, np.int16)
        pcm = pcm[audio.RATE // 4:-audio.RATE // 5]
        if len(pcm) < audio.RATE // 2:
            return False
        write(self.path(n), pcm.astype('<i2').tobytes())
        return True

    def voice(self, n):
        try:
            return np.frombuffer(self.path(n).read_bytes(), '<i2')
        except OSError:
            return np.zeros(0, np.int16)

    def state(self):
        def seconds(n):
            try:
                return round(self.path(n).stat().st_size / 2 / audio.RATE, 1)
            except OSError:
                return 0
        return {'k': 'msgs', 'cw': self.cw, 'voice': [seconds(n) for n in range(self.VOICE)]}


class Log:
    """Yhteysloki: yksi JSON-rivi yhteyttä kohti. Ladataan ADIF-tiedostona muihin lokiohjelmiin."""

    def __init__(self, home):
        self.file = pathlib.Path(home) / 'loki.jsonl'
        self.rows = []
        try:
            for line in self.file.read_text('utf-8').splitlines():
                try:
                    self.rows.append(json.loads(line))
                except ValueError:
                    log.warning('lokissa epäselvä rivi, ohitetaan')
        except OSError:
            pass
        self.mark, self.saved = self.file.with_name('loki-kopioitu.json'), 0        # viimeisin yhteys, joka on ladattu talteen
        try:
            self.saved = int(json.loads(self.mark.read_text()))
        except (OSError, ValueError, TypeError):
            pass

    def add(self, call, hz, mode, sent='', got='', note=''):
        call = str(call).upper().strip()
        if not CALL.fullmatch(call):
            return None
        def short(x, n):
            return ''.join(ch for ch in str(x) if ch.isprintable()).strip()[:n]
        row = {'id': max([self.saved, *(r['id'] for r in self.rows)]) + 1, 't': int(time.time()), 'call': call, 'hz': hz,
               'mode': mode, 'sent': short(sent, 8), 'got': short(got, 8), 'note': short(note, 80)}
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
            f.flush()
            os.fsync(f.fileno())
        self.rows.append(row)
        return row

    def remove(self, n):
        left = [r for r in self.rows if r['id'] != n]
        if len(left) != len(self.rows):
            write(self.file, ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in left).encode())
            self.rows = left

    def state(self):
        return {'k': 'log', 'n': len(self.rows), 'l': self.rows[-100:], 'new': sum(r['id'] > self.saved for r in self.rows)}

    def copied(self):
        """Loki ladattiin toiseen laitteeseen."""
        self.saved = max([self.saved, *(r['id'] for r in self.rows)])
        write(self.mark, str(self.saved).encode())

    @staticmethod
    def base(call):
        """SM/OH2BB/P -> OH2BB: sama asema myös matkalla."""
        return max(call.split('/'), key=len)

    def worked(self, call):
        call = str(call).upper().strip()
        hits = [r for r in self.rows if self.base(r['call']) == self.base(call)]
        return {'k': 'worked', 'call': call, 'n': len(hits), 'l': hits[-1:], 'b': sorted({band(r['hz']) for r in hits} - {''}, key=[b[2] for b in BANDS].index)}

    def adif(self):
        def field(name, value):
            value = str(value)
            return '<%s:%d>%s' % (name, len(value), value) if value else ''
        out = ['LBKREMOTE\n<ADIF_VER:5>3.1.4<PROGRAMID:9>LBKREMOTE<EOH>\n']
        for r in self.rows:
            t, mode = time.gmtime(r['t']), r['mode'].removesuffix('-R')
            note = r['note'].encode('ascii', 'replace').decode()
            out.append(field('CALL', r['call']) + field('QSO_DATE', time.strftime('%Y%m%d', t)) + field('TIME_ON', time.strftime('%H%M%S', t))
                       + field('FREQ', '%.6f' % (r['hz'] / 1e6)) + field('BAND', band(r['hz']))
                       + (field('MODE', 'SSB') + field('SUBMODE', mode) if mode in ('LSB', 'USB') else field('MODE', mode))
                       + field('RST_SENT', r['sent']) + field('RST_RCVD', r['got']) + field('COMMENT', note)
                       + field('STATION_CALLSIGN', S['callsign'].upper()) + '<EOR>\n')
        return ''.join(out)


class Tape:
    """Kuunnellun äänen nauhoitus MP3-tiedostoon (noin 14 Mt tunnissa). Pakkaus ja levylle kirjoitus ovat omassa
    säikeessään, joten hidas muistikortti ei viivytä radion ohjausta. Virtakatkossa talteen jää jo kirjoitettu osa."""
    MAX_S, RATE, BITS = 7200, 16000, 32000
    SPARE = 300 * 1024 * 1024           # näin paljon kortille jätetään aina vapaata

    def __init__(self, path, past):
        self.path, self.n, self.over = path, 0, None
        self.q = queue.SimpleQueue()
        for pcm in past:
            self.add(pcm)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    @property
    def seconds(self):
        return self.n * audio.BLOCK // audio.RATE

    def add(self, pcm):
        """Kun over on asetettu, nauhoitus on päättynyt itsestään: täynnä, tila loppui tai vika."""
        if not self.over:
            self.n += 1
            self.q.put(pcm)
            if self.seconds >= self.MAX_S:
                self.over = 'pituus'

    def close(self):
        self.q.put(None)
        self.thread.join(20)

    def _run(self):
        try:
            with av.open(str(self.path), 'w', format='mp3') as out:
                s = out.add_stream('libmp3lame', rate=self.RATE)
                s.bit_rate, s.layout, s.format = self.BITS, 'mono', 's16p'
                small, heap, sec = av.AudioResampler('s16p', 'mono', self.RATE), [], 0
                at = 0
                while True:
                    pcm = self.q.get()
                    if pcm is not None:
                        heap.append(pcm)
                        if len(heap) < 50:
                            continue
                    if heap:
                        f = av.AudioFrame.from_ndarray(np.concatenate(heap).reshape(1, -1), format='s16', layout='mono')
                        f.sample_rate, f.pts, f.time_base, heap = audio.RATE, at, fractions.Fraction(1, audio.RATE), []
                        at += f.samples
                        for x in small.resample(f):
                            out.mux(s.encode(x))
                    if pcm is None:
                        break
                    sec += 1
                    if sec % 30 == 0 and shutil.disk_usage(self.path.parent).free < self.SPARE:
                        self.over = self.over or 'tila'
                for x in small.resample(None):
                    out.mux(s.encode(x))
                out.mux(s.encode(None))
            with open(self.path, 'r+b') as f:       # Windows vaatii kirjoitusluvan
                os.fsync(f.fileno())
        except Exception:
            log.exception('nauhoitus')
            self.over = self.over or 'vika'


class Keeps:
    """Nauhoitukset kuunnellusta äänestä. Tiedoston nimessä on aika, taajuus ja lähetelaji. Vanhat ovat WAV-tiedostoja.
    Ohjelma ei poista niitä itse: vain käyttäjä poistaa, ja kortin täyttyessä uutta ei aloiteta."""
    NAME = re.compile(r'(\d{9,11})_(\d{1,9})_([A-Z-]{1,8})\.(?:wav|mp3)')

    def __init__(self, home):
        self.dir, self.tape = pathlib.Path(home) / 'nauhat', None

    def files(self):
        """Valmiit nauhoitukset vanhimmasta uusimpaan; kesken oleva ei ole mukana."""
        try:
            return sorted(((int(m[1]), int(m[2]), m[3], p) for p in self.dir.iterdir()
                           if (m := self.NAME.fullmatch(p.name)) and not (self.tape and p == self.tape.path)), key=lambda x: x[0])
        except OSError:
            return []

    def start(self, past, hz, mode):
        self.dir.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self.dir).free < Tape.SPARE:
            return False
        t = max([int(time.time()), *(x[0] + 1 for x in self.files()[-1:])])
        self.tape = Tape(self.dir / ('%d_%d_%s.mp3' % (t, hz, mode or 'DATA')), past)
        return True

    def stop(self):
        """Pituus sekunteina, tai 0, jos mitään ei jäänyt talteen."""
        t = self.tape
        if not t:
            return 0
        t.close()
        self.tape = None
        try:
            if t.seconds < 1 or not t.path.stat().st_size:
                t.path.unlink()
                return 0
        except OSError:
            return 0
        return t.seconds

    def find(self, t):
        return next((x for x in self.files() if x[0] == t), None)

    def remove(self, t):
        x = self.find(t)
        if x:
            x[3].unlink(missing_ok=True)

    def state(self):
        def secs(p):
            n = p.stat().st_size
            return round(n * 8 / Tape.BITS if p.suffix == '.mp3' else (n - 44) / 32000)
        return {'k': 'keeps', 'l': [{'id': t, 'hz': hz, 'mode': mode, 's': secs(p), 'x': p.suffix[1:]} for t, hz, mode, p in self.files()]}

    def now(self):
        return {'k': 'tape', 'on': bool(self.tape), 's': self.tape.seconds if self.tape else 0}


class Spots:
    """DX-vihjeet HamQTH.comin avoimesta listasta. Haetaan vain, kun joku katsoo; mitään omia tietoja ei lähetetä."""
    URL = 'https://www.hamqth.com/dxc_csv.php?limit=100'

    def __init__(self, url=URL, every=30):
        self.url, self.every = url, every
        self.list, self.at, self.error = [], 0.0, False

    @staticmethod
    def parse(text):
        out, seen = [], set()
        for line in text.splitlines():
            w = line.split('^')
            try:
                hz, call = round(float(w[1]) * 1000), w[2].strip().upper()
                hour = w[4].split()[0]
            except (IndexError, ValueError):
                continue
            if not 1800000 <= hz <= 74800000 or not CALL.fullmatch(call) or not re.fullmatch(r'\d{4}', hour) or (call, band(hz)) in seen:
                continue
            seen.add((call, band(hz)))
            out.append({'f': hz, 'c': call, 't': hour, 'n': w[3].strip()[:40], 'l': w[9].strip()[:24] if len(w) > 9 else ''})
        return out

    def state(self):
        return {'k': 'dx', 'l': self.list, 'bad': self.error}

    async def run(self, wanted, tell):
        async with ClientSession(timeout=ClientTimeout(total=12)) as s:
            while True:
                await asyncio.sleep(0.5)
                if not wanted() or time.monotonic() - self.at < self.every and self.at:
                    continue
                self.at = time.monotonic()
                try:
                    async with s.get(self.url) as r:
                        r.raise_for_status()
                        self.list, self.error = self.parse((await whole(r, 300000)).decode('utf-8', 'replace')), False
                except Exception as e:          # verkkokatko tai sivuston vika ei saa näkyä muussa käytössä
                    log.info('DX-lista: %s', type(e).__name__)
                    self.error = True
                tell(self.state())


class Updates:
    """Kysyy GitHubista kerran päivässä uusimman version numeron. Lataus ja asennus vain käyttäjän napista (lbk.renew)."""
    URL = 'https://api.github.com/repos/oh6lbk/lbkremote/releases?per_page=5'
    FILES = 'https://github.com/oh6lbk/lbkremote/releases/download'

    def __init__(self, url=URL, every=86400):
        self.url, self.every = url, every
        self.on, self.new, self.app, self.next = False, None, None, 0.0
        self.can, self.back = renew.can(), renew.failed()       # päivitys napista; versio, joka ei käynnistynyt

    @staticmethod
    def number(text):
        m = re.fullmatch(r'v?(\d{1,4}(?:\.\d{1,4}){1,3})', str(text))
        return tuple(int(x) for x in m[1].split('.')) if m else ()

    def newest(self, releases):
        best = max((self.number(r.get('tag_name')) for r in releases if not r.get('draft')), default=())
        return '.'.join(map(str, best)) if best > self.number(VERSION) else None

    def newest_app(self, releases):
        """Android-sovelluksen uusin versio ja latausosoite. Osoite kootaan itse, ei oteta vastauksesta."""
        best = ()
        for r in releases:
            tag = self.number(r.get('tag_name'))
            for a in r.get('assets') or () if tag and not r.get('draft') else ():
                m = re.fullmatch(r'lbkremote-(\d{1,4}(?:\.\d{1,4}){1,3})\.apk', str(a.get('name')))
                if m:
                    best = max(best, (self.number(m[1]), tag, m[1], '%s/%s/%s' % (self.FILES, r['tag_name'], m[0])))
        return {'v': best[2], 'u': best[3]} if best else None

    def state(self):
        return {'k': 'ver', 'v': VERSION, 'new': self.new, 'app': self.app, 'pi': PI, 'can': self.can, 'back': self.back}

    async def run(self, wanted, tell):
        while True:
            await asyncio.sleep(0.5)
            if not self.on or not wanted() or time.monotonic() < self.next:
                continue
            self.next = time.monotonic() + self.every
            try:
                async with ClientSession(timeout=ClientTimeout(total=15)) as s, s.get(self.url) as r:
                    r.raise_for_status()
                    found = json.loads(await whole(r, 1000000))
                    self.new, self.app = self.newest(found), self.newest_app(found)
                tell(self.state())
            except Exception as e:              # ilman verkkoa ohjelma toimii kuten ennenkin
                log.info('version tarkistus: %s', type(e).__name__)
                self.next = time.monotonic() + min(3600, self.every)
