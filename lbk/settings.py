"""Käyttäjän asetukset tiedostosta ~/.config/lbkremote/asetukset.ini. Puuttuva tai tyhjä arvo = oletus."""
import configparser
import os
import re

PATH = os.environ.get('LBKREMOTE_SETTINGS') or os.path.expanduser('~/.config/lbkremote/asetukset.ini')
DEFAULTS = {
    'callsign': '',
    'serial_port': '',
    'civ_address': '94',
    'audio_card': 'usb-Burr-Brown_from_TI_USB_Audio_CODEC-00.analog-stereo',
    'audio_in': '',
    'audio_out': '',
    'audio_fix': '',
    'other_service': '',
    'other_ports': '',
    'usb_restart_file': '',
    'update_check': 'yes',
    'fm_level': '50',
    'listen': '',
    'listen_port': '8443',
    'cert': '',
    'cert_key': '',
}


def load(path=PATH):
    p = configparser.ConfigParser(interpolation=None)
    p.read(path, encoding='utf-8')
    s = p['lbkremote'] if p.has_section('lbkremote') else {}
    d = {k: (s.get(k) or '').strip() or v for k, v in DEFAULTS.items()}
    try:
        d['civ_address'] = int(d['civ_address'].rstrip('hH'), 16)
    except ValueError:
        d['civ_address'] = 0
    if not 0 < d['civ_address'] < 0xE0:
        raise SystemExit('asetukset.ini: civ_address ei kelpaa, tavallisesti 94')
    return d


def save(key, value, path=None):
    """Vaihtaa yhden arvon; tiedoston selitykset ja muut arvot säilyvät."""
    path = path or PATH
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
    except FileNotFoundError:
        text = '[lbkremote]\n'
    line = '%s = %s' % (key, value)
    new, n = re.subn(r'(?m)^%s[ \t]*=.*$' % key, lambda m: line, text, count=1)
    if not n:
        new = text.replace('[lbkremote]\n', '[lbkremote]\n%s\n' % line, 1)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        f.write(new)
    os.replace(path + '.tmp', path)
    S[key] = value


S = load()
