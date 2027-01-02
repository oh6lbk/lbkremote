"""Mikrofonin kokeilu: lyhyt puhe muistiin, arvio säädöistä ja kuuntelu sellaisena kuin se lähtisi radioon.
Mitään ei lähetetä eikä tallenneta: puhe on vain muistissa ja häviää, kun sivu suljetaan."""
import numpy as np

from . import audio

MAX_S = 8
GOOD = 0.2              # puheen taso, johon vahvistus tähtää. Varaa on 6 dB, sillä yhteydessä puhutaan usein
                        # kovempaa kuin kokeillessa, ja liika vahvistus särkee äänen (kuultu 2.1.2027: 9 dB räpelsi FM:llä)
SKIP = audio.RATE // 4  # painalluksen napsahdus alusta pois
RATE = 16000            # kuunteluun riittää: radio ei lähetä näin korkeita ääniä, ja ääni tulee verkosta nopeammin
PART = 120              # 2,5 ms, sama kuin lähetyksen rajoittimessa


def whole(pcm):
    return pcm[SKIP:][:max(0, len(pcm) - SKIP) // audio.BLOCK * audio.BLOCK]


# Samat laskut kuin audio.py:n Wind, Limiter ja Hush, mutta koko puheelle kerralla: pala kerrallaan kuluisi
# Raspberry Pi 3:lla monta sekuntia. Testi vertaa tulosta lähetyksen ääneen.
def windless(pcm):
    w, n = audio.Wind(), len(pcm) + 9600
    z = np.exp(-2j * np.pi * np.arange(n // 2 + 1) / n)
    h = w.d * (1 - z) ** 4
    for j in (0, 2):
        h /= 1 - w.a[j, j] * z - w.a[j, j + 1] * z * z
    return np.clip(np.fft.irfft(np.fft.rfft(pcm.astype(np.float64), n) * h, n)[:len(pcm)], -32768, 32767).astype(np.int16)


def ramps(gains):
    """Vahvistus liukuu palasta toiseen; gains on yhtä pidempi kuin palojen määrä."""
    g = np.array(gains, np.float32)
    return g[:-1, None] + (g[1:] - g[:-1])[:, None] * np.linspace(0, 1, PART, dtype=np.float32)


def late(x, n):
    return np.concatenate([np.zeros((n, PART), np.float32), x])[:len(x)]


def limited(pcm, gain, top):
    x = (pcm.astype(np.float32) / 32768 * gain).reshape(-1, PART)
    now, gains, before = 1.0, [1.0], 0.0
    for p in np.max(np.abs(x), axis=1).tolist():
        peak, before = max(p, before), p
        now = min(min(1.0, top / peak) if peak else 1.0, now + (1 - now) * 0.02 + 1e-5)
        gains.append(now)
    return (np.clip(late(x, 1) * ramps(gains), -top, top) * 32767).astype(np.int16).reshape(-1)


def hushed(pcm, kind):
    x, q = pcm.astype(np.float32).reshape(-1, PART), audio.Hush()
    k, gains = q.KINDS[kind], [1.0]
    for p in np.max(np.abs(x), axis=1).tolist():
        want, now = q._want(k, p / 32768) if k else 1.0, gains[-1]
        gains.append(min(want, now + 1 / q.AHEAD) if want > now else max(want, now * 0.95))
    return (late(x, q.AHEAD) * ramps(gains)).astype(np.int16).reshape(-1)


def advise(pcm, gain, bright, hush):
    """gain desibeleinä. Palauttaa havainnot ja ehdotetut säädöt samassa muodossa kuin nykyiset."""
    pcm = whole(pcm)
    if len(pcm) < audio.RATE:
        return {'why': 'lyhyt'}
    tops = np.max(np.abs(windless(pcm).astype(np.int32)).reshape(-1, audio.BLOCK), axis=1) / 32768
    say, calm = float(np.percentile(tops, 95)), float(np.percentile(tops, 5))
    if say < 0.003 or say < 2 * calm:
        return {'why': 'hiljaa'}
    want = int(max(0, min(30, 20 * np.log10(GOOD / say))) // 3 * 3)
    new = {'g': gain if abs(want - gain) <= 3 else want,       # yhden portaan erosta ei huomauteta
           'b': min(bright, 6),                                # suuri kirkkaus vie tason rajoittimeen ja karhentaa
           'h': max(hush, 2 if say < 8 * calm else 1 if say < 30 * calm else 0)}
    a = np.abs(pcm.astype(np.int32))
    return {'why': '', 'say': round(say, 3), 'calm': round(calm, 4), 'new': new,
            'over': bool(np.sum(a > 32400) > 0.0005 * np.sum(a > 1000))}


def on_air(pcm, gain, bright, hush):
    """Sama ääni, joka lähtisi radioon."""
    pcm = whole(pcm)
    if not len(pcm):
        return pcm
    if bright:
        tone = audio.Bright()
        tone.set(bright)
        pcm = tone(pcm)
    if gain or bright:
        pcm = limited(pcm, 10 ** (gain / 20), 0.9)
    return limited(hushed(windless(pcm), hush), audio.MIC_GAIN, audio.MIC_TOP)


def render(pcm, gain, bright, hush):
    """Kuunneltavaksi: taso ylös ja näytteitä kolmasosa."""
    y = on_air(pcm, gain, bright, hush)
    if not len(y):
        return y
    n = len(y) * RATE // audio.RATE
    y = np.fft.irfft(np.fft.rfft(y)[:n // 2 + 1], n) * (n / len(y)) * (0.9 / audio.MIC_TOP)
    return np.clip(y, -32767, 32767).astype(np.int16)
