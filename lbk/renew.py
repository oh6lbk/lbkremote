"""Päivitys sivun napista: uusi versio haetaan GitHubin julkaisusta, kokeillaan vieressä ja vaihdetaan vasta sitten.

Kansio on ohjelman asennuskansio. Vaihdon jälkeen vanha versio jää kansioon vanha, kunnes uusi on vastannut. Jos uusi
pysähtyy ennen sitä, ohjelman pysähtyessä ajettava lbk.after palauttaa vanhan. Vain Pythonin omia kirjastoja: palautus
toimii, vaikka uuden version muu osa olisi rikki."""
import http.client
import io
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request

INSTALL = 1                 # kasvatetaan, kun uusi versio vaatii asennuskomennon (uusi kirjasto tai palvelun muutos)
ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE = 'https://github.com/oh6lbk/lbkremote/archive/refs/tags/v%s.tar.gz'
PARTS = 'lbk', 'web', 'LICENSE'
LIMIT, FILES = 40_000_000, 400
TRIAL = 90                  # s, jossa uuden version pitää vastata


class Fail(Exception):
    """Teksti näytetään käyttäjälle."""


def can(root=ROOT):
    """Päivitys napista vain, kun käynnistäjä käynnistää ohjelman uudelleen ja ajaa lbk.afterin."""
    if (root / '.git').exists() or not os.access(root, os.W_OK):
        return False
    if os.name == 'nt':
        return bool(os.environ.get('LBK_GUARD'))
    try:
        return bool(os.environ.get('INVOCATION_ID')) and pathlib.Path('/proc/%d/comm' % os.getppid()).read_text().strip() == 'systemd'
    except OSError:
        return False


def failed(root=ROOT):
    """Versio, joka ei käynnistynyt tässä laitteessa."""
    try:
        return (root / 'palautettu').read_text().strip()[:20] or None
    except OSError:
        return None


def fetch(version, source=SOURCE):
    url = source % version
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            if r.geturl().split(':')[0] != url.split(':')[0]:
                raise Fail('Päivityksen lataus ei onnistunut')
            data = r.read(LIMIT + 1)
    except (OSError, http.client.HTTPException) as e:
        raise Fail('Päivityksen lataus ei onnistunut') from e
    if len(data) > LIMIT:
        raise Fail('Päivityksen lataus ei onnistunut')
    return data


def unpack(data, root=ROOT):
    """Purkaa vain ohjelman omat osat kansioon uusi. Linkkejä, outoja nimiä ja kansion ulkopuolelle vieviä polkuja ei hyväksytä."""
    new, size, count = root / 'uusi', 0, 0
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir()
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as t:
            for m in t:
                part = m.name.split('/')[1:]
                if not part or part[0] not in PARTS or m.isdir():
                    continue
                if not m.isreg() or not all(re.fullmatch(r'[A-Za-z0-9_][\w.\-]*', p) for p in part):
                    raise Fail('Päivitys on viallinen')
                size, count = size + m.size, count + 1
                if size > LIMIT or count > FILES:
                    raise Fail('Päivitys on viallinen')
                to = new.joinpath(*part)
                to.parent.mkdir(parents=True, exist_ok=True)
                to.write_bytes(t.extractfile(m).read())
    except (tarfile.TarError, EOFError, ValueError, OSError) as e:
        raise Fail('Päivitys on viallinen') from e


def check(version, root=ROOT):
    """Uusi versio kokeillaan ennen vaihtoa: oikea numero, ja kaikki sen osat ja kirjastot latautuvat."""
    new = root / 'uusi'
    try:
        need = re.search(r'^INSTALL = (\d+)', (new / 'lbk/renew.py').read_text('utf-8'), re.M)
        whole = (new / 'web/index.html').stat().st_size > 1000 and (new / 'lbk/after.py').exists()
    except OSError as e:
        raise Fail('Päivitys on viallinen') from e
    if not need or not whole:
        raise Fail('Päivitys on viallinen')
    if int(need[1]) != INSTALL:
        raise Fail('Tämä päivitys pitää tehdä asennuskomennolla')
    code = 'import sys; sys.path.insert(0, sys.argv[1]); import lbk, lbk.server, lbk.renew; print(lbk.VERSION, lbk.__file__)'
    try:
        p = subprocess.run([sys.executable, '-B', '-c', code, str(new)], cwd=new, capture_output=True, timeout=120, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail('Uusi versio ei toimi tässä laitteessa. Vanha jäi käyttöön.') from e
    said = p.stdout.decode('utf-8', 'replace').split(' ', 1)
    if p.returncode or said[0] != version or 'uusi' not in said[1]:
        print('uusi versio:', p.stderr.decode('utf-8', 'replace')[-600:], flush=True)
        raise Fail('Uusi versio ei toimi tässä laitteessa. Vanha jäi käyttöön.')


def move(old, to):
    """Windowsissa juuri luettava tiedosto voi estää siirron hetken."""
    for n in range(20):
        try:
            return os.replace(old, to)
        except PermissionError:
            if n == 19:
                raise
            time.sleep(0.1)


def swap(version, root=ROOT):
    new, old = root / 'uusi', root / 'vanha'
    shutil.rmtree(old, ignore_errors=True)
    try:
        old.mkdir()
        (old / 'versio').write_text(version)
        if hasattr(os, 'sync'):
            os.sync()                                   # virtakatko ei saa jättää uusia tiedostoja tyhjiksi
        for d in PARTS:
            if (root / d).exists():
                move(root / d, old / d)
            move(new / d, root / d)
        (old / 'kesken').write_text('0')                # tästä alkaen uusi on kokeella
    except OSError as e:
        _back(root)
        raise Fail('Päivitys ei onnistunut. Vanha versio jäi käyttöön.') from e
    shutil.rmtree(new, ignore_errors=True)
    if hasattr(os, 'sync'):
        os.sync()


def _back(root):
    old, bad = root / 'vanha', root / 'hylatty'
    shutil.rmtree(bad, ignore_errors=True)
    bad.mkdir()
    for d in PARTS:
        if (old / d).exists():
            if (root / d).exists():
                move(root / d, bad / d)
            move(old / d, root / d)
    shutil.rmtree(bad, ignore_errors=True)


def after(root=ROOT):
    """Ajetaan aina, kun ohjelma pysähtyy. Ensimmäinen pysähdys on vaihto itse, toinen tarkoittaa, ettei uusi käynnistynyt."""
    old = root / 'vanha'
    try:
        n = int((old / 'kesken').read_text() or 0) + 1
    except (OSError, ValueError):
        return False
    if n < 2:
        (old / 'kesken').write_text(str(n))
        return False
    version = (old / 'versio').read_text()
    _back(root)
    (root / 'palautettu').write_text(version)
    shutil.rmtree(old, ignore_errors=True)
    print('uusi versio %s ei käynnistynyt: vanha palautettiin' % version, flush=True)
    return True


def watch(port, root=ROOT):
    """Uuden version ensimmäinen käynnistys: kun se vastaa, vanha poistetaan. Jos se ei vastaa, ohjelma pysäytetään."""
    if not (root / 'vanha/kesken').exists():
        return None

    def wait():
        end, good = time.monotonic() + TRIAL, 0
        while time.monotonic() < end:
            time.sleep(1)
            try:
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:%d/me' % port, timeout=5) as r:
                    good += r.status == 200
            except (OSError, http.client.HTTPException):
                good = 0
            if good >= 10:
                (root / 'vanha/kesken').unlink(missing_ok=True)
                (root / 'palautettu').unlink(missing_ok=True)
                shutil.rmtree(root / 'vanha', ignore_errors=True)
                print('uusi versio toimii', flush=True)
                return
        print('uusi versio ei vastaa', flush=True)
        os._exit(1)
    t = threading.Thread(target=wait, daemon=True, name='paivitys')
    t.start()
    return t
