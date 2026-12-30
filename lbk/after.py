"""Ajetaan palvelun pysähtyessä, myös kaatumisen jälkeen: radio vastaanotolle ja vapaaksi toiselle ohjelmalle."""
import os
import subprocess

from . import civ, radio
from .settings import S

OTHER = S['other_service']

if not OTHER or subprocess.run(['systemctl', 'is-active', '-q', OTHER]).returncode:
    try:
        fd = radio.open_serial(radio.find_port() or '/dev/ei-radiota')
        for _ in range(3):
            os.write(fd, civ.TX_OFF + civ.CW_STOP)
        os.close(fd)
    except OSError as e:
        print('radio:', e)
    if OTHER:
        subprocess.run(['sudo', '-n', 'systemctl', 'start', '--no-block', OTHER])
