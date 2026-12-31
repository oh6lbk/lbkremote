"""Icom CI-V -protokolla IC-7300:lle (lähde: Icomin julkinen käyttöohje, luku "Control command")."""

from .settings import S

RADIO, PC = S['civ_address'], 0xE0
MODES = {0: 'LSB', 1: 'USB', 2: 'AM', 3: 'CW', 4: 'RTTY', 5: 'FM', 7: 'CW-R', 8: 'RTTY-R'}
MODE_CODE = {v: k for k, v in MODES.items()}
SPANS = (2500, 5000, 10000, 25000, 50000, 100000, 250000, 500000)  # spektrin puolikas leveys, Hz

# Säätimet: nimi -> (alikomento, 0-255 tasona)
LEVELS = {'af': 0x01, 'rf': 0x02, 'sql': 0x03, 'nr_level': 0x06, 'power': 0x0A, 'mic': 0x0B,
          'comp_level': 0x0E, 'nb_level': 0x12}
METERS = {'s': 0x02, 'po': 0x11, 'swr': 0x12, 'alc': 0x13}
SWITCHES = {'nb': 0x22, 'nr': 0x40, 'comp': 0x44, 'notch': 0x41}
_LEVEL_NAME = {v: k for k, v in LEVELS.items()}
_METER_NAME = {v: k for k, v in METERS.items()}
_SWITCH_NAME = {v: k for k, v in SWITCHES.items()}


def frame(*data):
    return bytes((0xFE, 0xFE, RADIO, PC, *data, 0xFD))


def bcd_le(value, size=5):
    """Taajuus: kaksi numeroa tavussa, pienin tavu ensin."""
    out = bytearray()
    for _ in range(size):
        value, low = divmod(value, 100)
        out.append(low // 10 << 4 | low % 10)
    return bytes(out)


def from_bcd_le(data):
    return from_bcd(reversed(data))


def bcd(value, size=2):
    return bytes(reversed(bcd_le(value, size)))


def from_bcd(data):
    n = 0
    for b in data:
        if b >> 4 > 9 or b & 15 > 9:
            raise ValueError('ei BCD-lukua')
        n = n * 100 + (b >> 4) * 10 + (b & 15)
    return n


def to_percent(raw):
    return round(raw * 100 / 255)


def from_percent(p):
    return round(max(0, min(100, p)) * 255 / 100)


def swr_value(raw):
    """Icomin ilmoittamat pisteet 0=1.0, 48=1.5, 80=2.0, 120=3.0; siitä ylöspäin samalla jyrkkyydellä."""
    pts = ((0, 1.0), (48, 1.5), (80, 2.0), (120, 3.0))
    for (a, x), (b, y) in zip(pts, pts[1:]):
        if raw <= b:
            return x + (raw - a) * (y - x) / (b - a)
    return 3.0 + (raw - 120) / 40


def set_freq(hz):
    return frame(0x05, *bcd_le(hz))


SPLIT_READ, TX_FREQ_READ = frame(0x0F), frame(0x25, 0x01)
SPLIT_OFF = frame(0x0F, 0x00)
SWAP_VFO = frame(0x07, 0xB0)


def set_tx_freq(hz):
    """Toinen VFO, jolla radio lähettää SPLITissä."""
    return frame(0x25, 0x01, *bcd_le(hz))


def split_on(hz):
    """Toinen VFO samaksi kuin käytössä oleva (myös lähetelaji), sitten SPLIT päälle."""
    return [frame(0x07, 0xA0), set_tx_freq(hz), frame(0x0F, 0x01)]


def set_mode(name, data=None):
    out = [frame(0x06, MODE_CODE[name])]
    if data is not None:
        out.append(frame(0x1A, 0x06, 1 if data else 0, 1 if data else 0))
    return out


def set_level(name, percent):
    return frame(0x14, LEVELS[name], *bcd(from_percent(percent)))


def set_switch(name, on):
    return frame(0x16, SWITCHES[name], 1 if on else 0)


def set_filter(mode, data, n):
    """Suodatin FIL1–FIL3 lähetelajia vaihtamatta."""
    return frame(0x26, 0x00, MODE_CODE[mode], 1 if data else 0, n)


# Radion etuaste: yksi neljästä. Vaimennin ja esivahvistin eivät ole yhtä aikaa päällä.
FRONTS = {'off': (0x00, 0), 'amp1': (0x00, 1), 'amp2': (0x00, 2), 'att': (0x20, 0)}
ATT_READ, AMP_READ, AGC_READ, WIDTH_READ = frame(0x11), frame(0x16, 0x02), frame(0x16, 0x12), frame(0x1A, 0x03)
RIT_READ = frame(0x21, 0x00), frame(0x21, 0x01)
RIT_OFF = frame(0x21, 0x01, 0)


def set_front(name):
    att, amp = FRONTS[name]
    first, last = frame(0x11, att), frame(0x16, 0x02, amp)
    return (last, first) if att else (first, last)


def set_agc(n):
    return frame(0x16, 0x12, n)


def set_rit(hz):
    return frame(0x21, 0x00, *bcd_le(abs(hz), 2), 1 if hz < 0 else 0)


def recall(ch):
    """Muisti -> VFO."""
    return frame(0x08), frame(0x08, *bcd(ch)), frame(0x0A), frame(0x07), frame(0x03)


def set_span(half):
    return frame(0x27, 0x15, 0x00, *bcd_le(half))


TX_ON, TX_OFF, TX_READ = frame(0x1C, 0, 1), frame(0x1C, 0, 0), frame(0x1C, 0)
POWER_OFF = frame(0x18, 0)
POWER_ON = b'\xfe' * 150 + frame(0x18, 1)   # herätys vaatii pitkän alun 115200 nopeudella
SCOPE_ON = (frame(0x27, 0x10, 1), frame(0x27, 0x11, 1))
CENTER_READ = frame(0x27, 0x1C)     # spektrin keskikohta: 0 = suodattimen keskellä (tehdasasetus), 1 ja 2 = viritystaajuudella


def scope_shift(state):
    """Radio ilmoittaa spektrin keskikohdaksi viritystaajuuden, vaikka se piirtäisi kuvan suodattimen keskikohdan ympärille."""
    return {'USB': 1500, 'LSB': -1500}.get(state.get('mode'), 0) if state.get('center') == 0 else 0

CW_STOP = frame(0x17, 0xFF)

# Merkit, jotka radion oma avain osaa lähettää. ^ yhdistää kirjaimet ilman väliä.
MORSE = {'.-': 'A', '-...': 'B', '-.-.': 'C', '-..': 'D', '.': 'E', '..-.': 'F', '--.': 'G', '....': 'H', '..': 'I',
         '.---': 'J', '-.-': 'K', '.-..': 'L', '--': 'M', '-.': 'N', '---': 'O', '.--.': 'P', '--.-': 'Q', '.-.': 'R',
         '...': 'S', '-': 'T', '..-': 'U', '...-': 'V', '.--': 'W', '-..-': 'X', '-.--': 'Y', '--..': 'Z',
         '-----': '0', '.----': '1', '..---': '2', '...--': '3', '....-': '4', '.....': '5', '-....': '6',
         '--...': '7', '---..': '8', '----.': '9', '..--..': '?', '-..-.': '/', '.-.-.-': '.', '--..--': ',',
         '-....-': '-', '---...': ':', '-...-': '=', '.-.-.': '+', '-.--.': '(', '-.--.-': ')', '.--.-.': '@',
         '.-.-': 'Ä', '---.': 'Ö', '.--.-': 'Å', '...-.-': 'SK'}
_JOINED = {'Ä': '^AA', 'Ö': '^OE', 'Å': '^AK', 'SK': '^SK'}


def cw_text(sign):
    return frame(0x17, *_JOINED.get(sign, sign).encode('ascii'))


def cw_raw(code):
    """Vapaa piste- ja viivasarja: E on piste ja T viiva, yhteen liitettyinä."""
    return '^' + code[:29].replace('.', 'E').replace('-', 'T')


def cw_dots(code):
    """Merkin kesto pisteinä, kirjainväli mukana."""
    return sum(4 if c == '-' else 2 for c in code) + 2


def set_wpm(w):
    return frame(0x14, 0x0C, *bcd(round((max(6, min(48, w)) - 6) * 255 / 42)))


# Radion Connectors-valikon asetukset, joita etäkäyttö tarvitsee: nimi -> (numero valikkokomennossa 1A 05, oikea arvo).
# CI-V USB Portin voi vain lukea, ja kaapelin nopeuden voi vaihtaa vain radiosta.
SETUP = {'c_out': (59, 0), 'c_mod': (66, 3), 'c_port': (74, 1), 'c_use': (76, 0), 'c_send': (78, 0), 'c_cw': (79, 0),
         'c_rtty': (80, 0)}
SETUP_ALSO = {'c_mod': 4}      # MIC,USB käy myös: silloin radion oma mikrofoni toimii puhelimen rinnalla
_SETUP_NAME = {v[0]: k for k, v in SETUP.items()}
SETUP_READ = [frame(0x1A, 0x05, *bcd(n)) for n, _ in SETUP.values()]


def setup_fix(state):
    """Komennot, jotka korjaavat väärät asetukset. Vain radion ilmoittama väärä arvo korjataan."""
    return [frame(0x1A, 0x05, *bcd(n), v) for k, (n, v) in SETUP.items() if k != 'c_port' and state.get(k, v) not in (v, SETUP_ALSO.get(k))]


class Splitter:
    """Kokoaa tavuvirrasta radion lähettämät kehykset."""

    def __init__(self):
        self.buf = bytearray()

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            end = self.buf.find(0xFD)
            if end < 0:
                if len(self.buf) > 4096:
                    self.buf.clear()
                return out
            part = bytes(self.buf[:end])
            del self.buf[:end + 1]
            start = part.rfind(b'\xfe\xfe')
            if start < 0:
                continue
            body = part[start + 2:]
            if len(body) >= 3 and body[1] == RADIO and body[0] in (PC, 0x00):
                out.append(body[2:])   # oma kaiku (lähettäjä PC) jää pois


def decode(msg):
    """Kehyksen sisältö -> {nimi: arvo}; tyhjä, jos viesti ei kerro tilaa."""
    cmd, d = msg[0], msg[1:]
    try:
        if cmd in (0x00, 0x03, 0x05) and len(d) == 5:
            return {'freq': from_bcd_le(d)}
        if cmd in (0x01, 0x04, 0x06) and d and d[0] in MODES:
            return {'mode': MODES[d[0]], **({'filter': d[1]} if len(d) > 1 else {})}
        if cmd == 0x0F and len(d) == 1 and d[0] in (0, 1):
            return {'split': d[0] == 1}
        if cmd == 0x25 and len(d) == 6 and d[0] == 1:
            return {'tx_freq': from_bcd_le(d[1:])}
        if cmd == 0x14 and len(d) == 3 and d[0] in _LEVEL_NAME:
            return {_LEVEL_NAME[d[0]]: to_percent(from_bcd(d[1:]))}
        if cmd == 0x14 and len(d) == 3 and d[0] == 0x0C:
            return {'wpm': round(6 + from_bcd(d[1:]) * 42 / 255)}
        if cmd == 0x15 and len(d) == 3 and d[0] in _METER_NAME:
            return {_METER_NAME[d[0]]: from_bcd(d[1:])}
        if cmd == 0x16 and len(d) == 2 and d[0] in _SWITCH_NAME:
            return {_SWITCH_NAME[d[0]]: d[1] == 1}
        if cmd == 0x1A and len(d) >= 2 and d[0] == 0x06:
            return {'data': d[1] == 1}
        if cmd == 0x1A and len(d) == 4 and d[0] == 0x05 and from_bcd(d[1:3]) in _SETUP_NAME:
            return {_SETUP_NAME[from_bcd(d[1:3])]: from_bcd(d[3:])}
        if cmd == 0x11 and len(d) == 1:
            return {'att': d[0] == 0x20}
        if cmd == 0x16 and len(d) == 2 and d[0] == 0x02 and d[1] <= 2:
            return {'amp': d[1]}
        if cmd == 0x16 and len(d) == 2 and d[0] == 0x12 and d[1] <= 3:
            return {'agc': d[1]}
        if cmd == 0x1A and len(d) == 2 and d[0] == 0x03:
            return {'width': from_bcd(d[1:])}       # merkitys riippuu lähetelajista
        if cmd == 0x21 and len(d) == 4 and d[0] == 0x00:
            return {'rit': from_bcd_le(d[1:3]) * (-1 if d[3] else 1)}
        if cmd == 0x21 and len(d) == 2 and d[0] == 0x01:
            return {'rit_on': d[1] == 1}
        if cmd == 0x1C and len(d) == 2 and d[0] == 0:
            return {'tx': d[1] == 1}
        if cmd == 0x1C and len(d) == 2 and d[0] == 1:
            return {'tuner': d[1]}
        if cmd == 0x27 and len(d) in (2, 3) and d[0] == 0x1C and d[-1] < 3:
            return {'center': d[-1]}
        if cmd == 0x27 and len(d) == 7 and d[0] == 0x15:
            return {'span': from_bcd_le(d[2:])}
    except ValueError:
        pass
    return {}


def memory(msg):
    """1A 00 -vastaus -> muistikanava, None jos viesti on muuta."""
    if msg[:2] != b'\x1a\x00' or len(msg) < 5:
        return None
    ch = from_bcd(msg[2:4])
    d = msg[4:]
    if d[0] == 0xFF or len(d) < 25:
        return {'ch': ch, 'empty': True}
    return {'ch': ch, 'freq': from_bcd_le(d[1:6]), 'mode': MODES.get(d[6], '?'),
            'name': d[-10:].decode('ascii', 'replace').strip()}


class Scope:
    """Kokoaa 11-osaisen spektrikuvan (475 pistettä, 0-160)."""

    def __init__(self):
        self.next = 0

    def feed(self, msg):
        if msg[:3] != b'\x27\x00\x00' or len(msg) < 5:
            return None
        try:
            i, n = from_bcd(msg[3:4]), from_bcd(msg[4:5])
            d = msg[5:]
            if i == 1:
                a, b = from_bcd_le(d[1:6]), from_bcd_le(d[6:11])
                self.lo, self.hi = (max(0, a - b), a + b) if d[0] == 0 else (a, b)
                self.pts, self.next = bytearray(), 2
                return None
        except (ValueError, IndexError):
            self.next = 0
            return None
        if i != self.next:
            self.next = 0
            return None
        self.pts += d
        self.next += 1
        if i < n:
            return None
        self.next = 0
        return (self.lo, self.hi, bytes(self.pts)) if len(self.pts) == 475 and self.hi > self.lo else None
