"""Radion USB-sarjaportti Windowsissa (pyserial). Samat funktiot kuin tiedostossa port.py."""
import serial
from serial.tools import list_ports

from .settings import S

WAIT_S = 0.01


def find_port():
    """Asetuksen portti, tai portti, jonka USB-nimessä on IC-7300. Arvausta ei tehdä: väärää laitetta ei avata."""
    ports = list(list_ports.comports())
    if S['serial_port']:
        return next((p.device for p in ports if p.device.upper() == S['serial_port'].upper()), None)
    return next((p.device for p in ports if 'IC-7300' in '%s %s' % (p.hwid, p.serial_number)), None)


def open_serial(path):
    if not path:
        raise FileNotFoundError('radiota ei löydy')
    p = serial.Serial(timeout=WAIT_S, write_timeout=0.5)
    p.port, p.baudrate = path, 115200
    p.rts = p.dtr = False           # ennen avaamista: joillakin asetuksilla ne avaisivat lähetyksen
    p.open()
    p.reset_input_buffer()
    return p


def read(p, wait):
    """Saapunut data, tai None, jos sitä ei tule. Odotus on aina WAIT_S: ajan vaihtaminen hidastaisi porttia."""
    try:
        return p.read(max(1, min(4096, p.in_waiting))) or None
    except (TypeError, AttributeError) as e:        # portti suljettiin tai irtosi kesken lukemisen
        raise OSError(str(e))


def write(p, data):
    if p.write(data) != len(data):
        raise OSError('sarjaportti ei ota komentoja vastaan')


def set_speed(p, speed):
    p.baudrate = speed
    p.reset_input_buffer()


def drain(p):
    p.flush()


def close(p):
    p.close()
