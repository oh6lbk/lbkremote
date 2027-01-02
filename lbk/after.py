"""Ajetaan palvelun pysähtyessä, myös kaatumisen jälkeen: radio vastaanotolle ja vapaaksi toiselle ohjelmalle."""
import subprocess

from . import renew

try:
    renew.after()               # päivitys, joka ei käynnistynyt, perutaan ennen muuta
except OSError as e:
    print('päivityksen palautus:', e)

from . import civ, port
from .settings import S

OTHER = S['other_service']

if not OTHER or subprocess.run(['systemctl', 'is-active', '-q', OTHER]).returncode:
    try:
        fd = port.open_serial(port.find_port())
        for _ in range(3):
            port.write(fd, civ.TX_OFF + civ.CW_STOP)
        port.drain(fd)
        port.close(fd)
    except OSError as e:
        print('radio:', e)
    if OTHER:
        subprocess.run(['sudo', '-n', 'systemctl', 'start', '--no-block', OTHER])
