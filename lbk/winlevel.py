"""Windowsin äänikortin taso desibeleinä. Radion kortilla tulotaso on usein tehdasasetuksena +30 dB, jolloin kuuntelu
säröytyy jo ennen ohjelmaa. Tasoa muutetaan vain käyttäjän pyynnöstä (sivun nappi)."""
import ctypes
import uuid
from ctypes import POINTER, byref, c_float, c_uint, c_ulong, c_void_p, c_wchar_p

ole = ctypes.OleDLL('ole32')


class GUID(ctypes.Structure):
    _fields_ = [('b', ctypes.c_ubyte * 16)]

    def __init__(self, text):
        super().__init__((ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


class Key(ctypes.Structure):
    _fields_ = [('id', GUID), ('n', c_ulong)]


class Variant(ctypes.Structure):
    _fields_ = [('kind', ctypes.c_ushort), ('pad', ctypes.c_ushort * 3), ('text', c_wchar_p), ('more', c_void_p)]


def _call(obj, n, types, *args):
    """Kutsuu COM-olion n:ttä funktiota; virhe tulee OSError-virheenä."""
    table = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *types)(table[n])(obj, *args)


def _free(obj):
    table = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
    ctypes.WINFUNCTYPE(c_ulong, c_void_p)(table[2])(obj)


def _name(dev):
    store, v = c_void_p(), Variant()
    _call(dev, 4, (c_ulong, POINTER(c_void_p)), 0, byref(store))
    try:
        key = Key(GUID('a45c254e-df1c-4efd-8020-67d146a850e0'), 14)
        _call(store, 5, (POINTER(Key), POINTER(Variant)), byref(key), byref(v))
        text = v.text if v.kind == 31 else ''
        ole.PropVariantClear(byref(v))
        return text or ''
    finally:
        _free(store)


def level(name, kind, new=None):
    """Kortin taso, tai None, jos korttia ei löydy. kind on 'input' tai 'output'; new asettaa tason."""
    mine = ctypes.WinDLL('ole32').CoInitializeEx(None, 0) >= 0      # muuten PortAudio on jo avannut rajapinnan
    top, many, n = c_void_p(), c_void_p(), c_uint()
    try:
        ole.CoCreateInstance(byref(GUID('BCDE0395-E52F-467C-8E3D-C4579291692E')), None, 23,
                             byref(GUID('A95664D2-9614-4F35-A746-DE8DB63617E6')), byref(top))
        _call(top, 3, (c_uint, c_ulong, POINTER(c_void_p)), int(kind == 'input'), 1, byref(many))
        _call(many, 3, (POINTER(c_uint),), byref(n))
        for i in range(n.value):
            dev, vol, db = c_void_p(), c_void_p(), c_float()
            _call(many, 4, (c_uint, POINTER(c_void_p)), i, byref(dev))
            try:
                if _name(dev) != name:
                    continue
                _call(dev, 3, (POINTER(GUID), c_ulong, c_void_p, POINTER(c_void_p)),
                      byref(GUID('5CDF2C82-841E-4546-9722-0CF74078229A')), 23, None, byref(vol))
                if new is not None:
                    _call(vol, 6, (c_float, c_void_p), new, None)
                _call(vol, 8, (POINTER(c_float),), byref(db))
                return round(db.value, 1)
            finally:
                for x in (vol, dev):
                    if x:
                        _free(x)
        return None
    finally:
        for x in (many, top):
            if x:
                _free(x)
        if mine:
            ctypes.WinDLL('ole32').CoUninitialize()
