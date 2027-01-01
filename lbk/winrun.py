"""Windowsin käynnistäjä, sama tehtävä kuin systemd:llä Raspberryssä: käynnistää palvelimen, palauttaa radion
vastaanotolle aina sen loputtua (lbk.after) ja käynnistää palvelimen uudelleen. Jos tämä ikkuna suljetaan tai ohjelma
kaatuu, palvelin huomaa putken katkenneen, pysäyttää radion ja lopettaa."""
import ctypes
import os
import pathlib
import socket
import subprocess
import sys
import threading
import time
import webbrowser

HIDDEN = 0x08000000             # CREATE_NO_WINDOW: ikkunan sulkeminen ei tapa palvelinta ennen kuin radio on pysäytetty
AWAKE = 0x80000001              # tietokone ei mene itsestään lepotilaan ohjelman aikana


def watch(stop):
    """Palvelimen puoli: kun käynnistäjä katoaa, putki sulkeutuu ja stop() ajetaan."""
    def wait():
        try:
            while sys.stdin.buffer.read(1):
                pass
        except (OSError, ValueError):
            pass
        try:
            stop()
        finally:
            os._exit(0)
    if os.environ.get('LBK_GUARD'):
        threading.Thread(target=wait, daemon=True, name='vartija').start()


def answers(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(('127.0.0.1', port)) == 0


def main():
    args = sys.argv[1:]
    port = int(args[args.index('--port') + 1]) if '--port' in args else 8720
    url = 'http://localhost:%d' % port
    browser = not os.environ.get('LBK_NO_BROWSER')
    if answers(port):
        print('LBKREMOTE on jo käynnissä.')
        if browser:
            webbrowser.open(url)
        return
    ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(AWAKE))
    home = pathlib.Path(args[args.index('--config') + 1]).parent if '--config' in args else pathlib.Path.home() / '.config/lbkremote'
    home.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, 'LBK_GUARD': '1', 'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8'}
    print('LBKREMOTE on käynnissä. Pidä tämä ikkuna auki.\nOsoite tällä koneella: %s\nLopetus: sulje tämä ikkuna.' % url)
    while True:
        log = home / 'lbkremote.log'
        if log.exists() and log.stat().st_size > 2_000_000:
            log.replace(home / 'lbkremote.vanha.log')
        with open(log, 'ab') as out:
            p = subprocess.Popen([sys.executable, '-m', 'lbk.server', *args], stdin=subprocess.PIPE, stdout=out, stderr=out,
                                 env=env, creationflags=HIDDEN)
            for _ in range(60):
                if p.poll() is not None or answers(port):
                    break
                time.sleep(0.25)
            if browser and p.poll() is None:
                webbrowser.open(url)
                browser = False
            p.wait()
            subprocess.run([sys.executable, '-m', 'lbk.after'], stdout=out, stderr=out, creationflags=HIDDEN, timeout=20)
        time.sleep(3)


if __name__ == '__main__':
    main()
