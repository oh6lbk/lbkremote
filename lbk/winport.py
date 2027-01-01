"""Radion USB-sarjaportti Windowsissa (pyserial). Samat funktiot kuin tiedostossa port.py."""
import time
import winreg

import serial
from serial.tools import list_ports

from .settings import S

WAIT_S = 0.01


def radio_ports():
    """Portit, joihin IC-7300 on joskus kytketty. Radion nimi on vain Windowsin laiteluettelossa, ei pyserialissa."""
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Enum\USB\VID_10C4&PID_EA60') as top:
            for i in range(winreg.QueryInfoKey(top)[0]):
                name = winreg.EnumKey(top, i)
                if name.upper().startswith('IC-7300'):
                    try:
                        with winreg.OpenKey(top, name + r'\Device Parameters') as k:
                            out.append(winreg.QueryValueEx(k, 'PortName')[0].upper())
                    except OSError:
                        pass
    except OSError:
        pass
    return out


def find_port():
    """Asetuksen portti, tai portti, jossa on nyt IC-7300. Arvausta ei tehdä: väärää laitetta ei avata."""
    want = [S['serial_port'].upper()] if S['serial_port'] else radio_ports()
    return next((p.device for p in list_ports.comports() if p.device.upper() in want), None)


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
    """Odottaa lähtevät komennot enintään puoli sekuntia; pyserialin flush jäisi jumiin, jos radion USB katosi."""
    end = time.monotonic() + 0.5
    while p.out_waiting and time.monotonic() < end:
        time.sleep(0.01)


def close(p):
    try:
        p.reset_output_buffer()         # jumiin jäänyt kirjoitus ei hidasta uudelleen avaamista
    except OSError:
        pass
    p.close()
