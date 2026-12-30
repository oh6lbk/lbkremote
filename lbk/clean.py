"""Kohinanpoisto kuunteluun: tasainen kohina arvioidaan taajuuksittain ja vaimennetaan, puhe ja CW jäävät."""
import numpy as np

WIN, HOP = 1920, 480                # 40 ms:n ikkuna 10 ms:n askelin; ääni viipyy 30 ms
FLOOR = 0.14                        # vaimennus enintään 17 dB: täysi hiljaisuus kuulostaisi katkokselta
TOP = 320                           # yli 8 kHz ei tule radiosta mitään


class Clean:
    def __init__(self):
        self.window = np.sqrt(np.hanning(WIN + 1)[:WIN]) / np.sqrt(2)
        self.old, self.tail = np.zeros(WIN), np.zeros(WIN)
        self.power = self.noise = None
        self.seen = []              # pienimmät tehot 0,3 s:n jaksoilta, yhteensä noin 2,4 s
        self.low, self.n = None, 0
        self.snr = np.zeros(WIN // 2 + 1)

    def __call__(self, pcm):
        out = [self._step(pcm[i:i + HOP]) for i in range(0, len(pcm), HOP)]
        return np.clip(np.concatenate(out), -32768, 32767).astype(np.int16)

    def _step(self, new):
        self.old = np.concatenate([self.old[HOP:], new])
        spec = np.fft.rfft(self.old * self.window)
        gain = self._gain(np.abs(spec) ** 2 + 1e-3)
        self.tail += np.fft.irfft(spec * gain) * self.window
        out = self.tail[:HOP].copy()
        self.tail = np.concatenate([self.tail[HOP:], np.zeros(HOP)])
        return out

    def _gain(self, p):
        near = p.copy()             # viereiset taajuudet mukaan: yksittäinen heilahdus ei jää soimaan
        near[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
        self.power = near if self.power is None else self.power * 0.85 + near * 0.15
        self.low = self.power if self.low is None else np.minimum(self.low, self.power)
        self.n += 1
        if self.n % 30 == 0:
            self.seen = [*self.seen[-7:], self.low]
            self.low = self.power
        floor = np.min([*self.seen, self.low], axis=0) * 1.9        # pienin arvo on aina alle keskitason
        self.noise = floor if self.noise is None else self.noise * 0.95 + floor * 0.05
        now = p / self.noise
        self.snr = 0.94 * self.snr + 0.06 * np.maximum(now - 1, 0)
        gain = self.snr / (1 + self.snr)
        gain = np.maximum(gain, FLOOR)
        self.snr = np.maximum(self.snr, gain ** 2 * now * 0.94)     # sanan alku aukeaa heti
        gain[TOP:] = FLOOR
        return gain
