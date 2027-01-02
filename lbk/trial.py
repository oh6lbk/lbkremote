"""Mikrofonin kokeilu: lyhyt puhe muistiin, arvio säädöistä ja kuuntelu sellaisena kuin se lähtisi radioon.
Mitään ei lähetetä eikä tallenneta: puhe on vain muistissa ja häviää, kun sivu suljetaan."""
import numpy as np

from . import audio

MAX_S = 8
GOOD = 0.4              # puheen taso, jolla rajoitin juuri ja juuri hillitsee kovimpia huippuja
SKIP = audio.RATE // 4  # painalluksen napsahdus alusta pois


def parts(pcm):
    n = len(pcm) // audio.BLOCK * audio.BLOCK
    return pcm[:n].reshape(-1, audio.BLOCK)


def advise(pcm, gain, bright, hush):
    """gain desibeleinä. Palauttaa havainnot ja ehdotetut säädöt samassa muodossa kuin nykyiset."""
    pcm = pcm[SKIP:]
    if len(pcm) < audio.RATE:
        return {'why': 'lyhyt'}
    wind = audio.Wind()
    tops = np.array([np.max(np.abs(wind(x).astype(np.int32))) for x in parts(pcm)]) / 32768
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


def render(pcm, gain, bright, hush):
    """Sama käsittely kuin lähetyksessä; taso nostetaan vain kuuntelua varten."""
    amp, tone, wind, quiet, limit = audio.Limiter(10 ** (gain / 20), 0.9), audio.Bright(), audio.Wind(), audio.Hush(), audio.Limiter()
    tone.set(bright)
    quiet.kind = hush
    out = []
    for x in parts(pcm[SKIP:]):
        if bright:
            x = tone(x)
        if gain or bright:
            x = amp(x)
        out.append(limit(quiet(wind(x))))
    if not out:
        return np.zeros(0, np.int16)
    return (np.concatenate(out) * (0.9 / audio.MIC_TOP)).astype(np.int16)
