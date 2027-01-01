"""Radion USB-sarjaportti. Linuxissa portti on tiedostonumero; Windowsin vastaava on tiedostossa winport.py.

Molemmissa samat funktiot: find_port, open_serial, read, write, set_speed, drain, close. Viat ovat OSError-virheitä."""
import os

from .settings import S

SPEED = 115200
OTHER_SPEEDS = (19200, 9600, 57600, 38400, 4800)

if os.name == 'nt':
    from .winport import close, drain, find_port, open_serial, read, set_speed, write    # noqa: F401
else:
    import fcntl
    import glob
    import select
    import struct
    import termios
    import time

    def find_port():
        if S['serial_port']:
            return S['serial_port'] if os.path.exists(S['serial_port']) else None
        hits = sorted(glob.glob('/dev/serial/by-id/*IC-7300*'))
        return os.path.realpath(hits[0]) if hits else None

    def open_serial(path):
        if not path:
            raise FileNotFoundError('radiota ei löydy')
        fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            # RTS ja DTR heti alas: joillakin asetuksilla ne avaisivat lähetyksen
            fcntl.ioctl(fd, termios.TIOCMBIC, struct.pack('I', termios.TIOCM_RTS | termios.TIOCM_DTR))
            a = termios.tcgetattr(fd)
            a[0] = a[1] = a[3] = 0
            a[2] = termios.CS8 | termios.CLOCAL | termios.CREAD
            a[4] = a[5] = termios.B115200
            termios.tcsetattr(fd, termios.TCSANOW, a)
            termios.tcflush(fd, termios.TCIOFLUSH)
        except BaseException:
            os.close(fd)
            raise
        return fd

    def read(fd, wait):
        """Saapunut data, tai None, jos sitä ei tule odotusajassa."""
        if not select.select([fd], [], [], wait)[0]:
            return None
        data = os.read(fd, 4096)
        if not data:
            raise OSError('radio irtosi')
        return data

    def write(fd, data):
        end = time.monotonic() + 0.5
        while data:
            left = end - time.monotonic()
            if left <= 0 or not select.select([], [fd], [], left)[1]:
                raise OSError('sarjaportti ei ota komentoja vastaan')
            data = data[os.write(fd, data):]

    def set_speed(fd, speed):
        try:
            a = termios.tcgetattr(fd)
            a[4] = a[5] = getattr(termios, 'B%d' % speed)
            termios.tcsetattr(fd, termios.TCSAFLUSH, a)
        except termios.error as e:
            raise OSError(str(e))

    def drain(fd):
        try:
            termios.tcdrain(fd)
        except termios.error as e:
            raise OSError(str(e))

    def close(fd):
        os.close(fd)
