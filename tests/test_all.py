import struct
import asyncio
import io
import json
import os
import pathlib
import socket
import ssl
import sys
import tempfile
import termios
import time
import unittest
from unittest import mock

import numpy as np
from aiohttp import ClientSession, WSMsgType, web
from aiortc import RTCPeerConnection, RTCSessionDescription
from aiortc.mediastreams import MediaStreamError

from lbk import VERSION, audio, civ, clean, decode, extras, ownnet, radio, renew, server, settings, scan, trial
from tests import sim


def wait(f, s=3):
    end = time.monotonic() + s
    while time.monotonic() < end:
        if f(): return True
        time.sleep(0.01)
    return False


class Civ(unittest.TestCase):
    def test_freq(self):
        self.assertEqual(civ.set_freq(14195000).hex(), 'fefe94e005005019' + '1400fd')
        for f in (30000, 3699123, 70200000): self.assertEqual(civ.from_bcd_le(civ.bcd_le(f)), f)

    def test_split_noise_echo_and_parts(self):
        s = civ.Splitter()
        raw = b'\x13\x00\xfe\xfe\x94\xe0\x03\xfd' + b'\xfe\xfe\xe0\x94\x03\x00\x50\x19\x14\x00\xfd'
        got = [m for b in raw for m in s.feed(bytes([b]))]
        self.assertEqual([civ.decode(m) for m in got], [{'freq': 14195000}])
        self.assertEqual(civ.decode(b'\x03\xff\xff\xff\xff\xff'), {})

    def test_swr(self):
        self.assertEqual([civ.swr_value(x) for x in (0, 48, 80, 120, 160)], [1, 1.5, 2, 3, 4])

    def test_levels_round_trip(self):
        for p in range(101):
            m = civ.set_level('mic', p)[4:-1]
            self.assertEqual(civ.decode(m), {'mic': p})


    def test_receive_settings(self):
        d = lambda h: civ.decode(bytes.fromhex(h))                     # oikean radion vastauksia
        self.assertEqual([d(x) for x in ('1100', '160200', '161202', '164100', '1a0328', '2100909900', '210100')],
                         [{'att': False}, {'amp': 0}, {'agc': 2}, {'notch': False}, {'width': 28}, {'rit': 9990}, {'rit_on': False}])
        self.assertEqual(civ.set_filter('LSB', False, 2)[4:-1].hex(), '2600000002'); self.assertEqual(d('1120'), {'att': True})
        for hz in (-9990, -120, 0, 50, 9990): self.assertEqual(civ.decode(civ.set_rit(hz)[4:-1]), {'rit': hz})

    def test_wpm_and_morse(self):
        for w in range(6, 49): self.assertEqual(civ.decode(civ.set_wpm(w)[4:-1]), {'wpm': w})
        self.assertEqual(len(set(civ.MORSE.values())), len(civ.MORSE)); self.assertEqual(civ.cw_text('Ä')[4:-1], b'\x17^AA')
        for s in civ.MORSE.values(): civ.cw_text(s)
        self.assertEqual(civ.cw_dots('.--.') + civ.cw_dots('.-') + civ.cw_dots('.-.') + civ.cw_dots('..') + civ.cw_dots('...'), 46)   # PARIS ilman sanaväliä


class Settings(unittest.TestCase):
    def test_defaults_and_own_values(self):
        d = settings.load('/ei/ole'); self.assertEqual((d['civ_address'], d['other_service'], d['callsign']), (0x94, '', ''))
        example = os.path.join(os.path.dirname(__file__), '../asennus/asetukset.ini'); self.assertEqual(settings.load(example), d)
        path = tempfile.mktemp()
        with open(path, 'w') as f: f.write('[lbkremote]\ncallsign = OH0XYZ\nciv_address = 7Ah\nserial_port = /ei/porttia\n')
        d = settings.load(path); self.assertEqual((d['callsign'], d['civ_address']), ('OH0XYZ', 0x7A)); self.assertTrue(d['audio_card'].startswith('usb-Burr'))
        with open(path, 'w') as f: f.write('[lbkremote]\nciv_address = kissa\n')
        with self.assertRaises(SystemExit): settings.load(path)

    def test_save_keeps_the_rest(self):
        path, old = tempfile.mktemp(), settings.S['callsign']
        with open(os.path.join(os.path.dirname(__file__), '../asennus/asetukset.ini')) as f: text = f.read()
        with open(path, 'w') as f: f.write(text)
        settings.save('callsign', 'OH0XYZ', path); self.assertEqual((settings.load(path)['callsign'], settings.S['callsign']), ('OH0XYZ', 'OH0XYZ'))
        with open(path) as f: self.assertEqual(f.read(), text.replace('callsign =', 'callsign = OH0XYZ'))
        settings.save('callsign', old, path); os.remove(path); settings.save('callsign', old, path); self.assertEqual(settings.load(path)['callsign'], old)

    def test_who_uses_other_program(self):
        own = '0 0 127.0.0.1:8712 127.0.0.1:40000 users:(("ohjelma",pid=1,fd=9))'
        self.assertFalse(server.outside_user([])); self.assertFalse(server.outside_user([own, own.replace('127.0.0.1', '[::1]')]))
        self.assertTrue(server.outside_user([own, '0 0 127.0.0.1:40002 127.0.0.1:8712 users:(("tailscaled",pid=2,fd=9))']))
        self.assertTrue(server.outside_user(['0 0 192.0.2.1:8713 192.0.2.9:50000']))

    def test_works_without_other_program(self):
        async def go():
            s = server.Services(); return await s.other_active(), await s.start_other()
        self.assertEqual(asyncio.run(go()), (False, True))


class Keyer(unittest.TestCase):
    def test_dead_man(self):
        k = radio.Keyer(); self.assertTrue(k.press('a', 0)); self.assertFalse(k.press('b', 0))
        k.hold('b', 0.9); k.hold('a', 0.5)
        self.assertIsNone(k.check(1.4)); self.assertEqual(k.check(1.6), 'yhteys'); self.assertFalse(k.on)

    def test_swr_needs_two_and_locks(self):
        k = radio.Keyer(); k.press('a', 0)
        self.assertIsNone(k.check(0, 9, 0)); self.assertIsNone(k.check(0, 9, 0))   # ei tehoa: lukema ei kerro mitään
        self.assertIsNone(k.check(0, 5, 50)); self.assertEqual(k.check(0, 5, 50), 'swr')
        self.assertFalse(k.press('a', 0)); k.release('a'); self.assertTrue(k.press('a', 0))

    def test_max_time(self):
        k = radio.Keyer(); k.press('a', 0)
        for t in range(0, 180): k.hold('a', t); self.assertIsNone(k.check(t))
        k.hold('a', 181); self.assertEqual(k.check(181), 'aika')


class RadioThread(unittest.TestCase):
    def setUp(self):
        self.f, self.ev, self.pics = sim.FakeRadio(), [], []
        self.r = radio.Radio(lambda d: None, lambda *a: self.pics.append(a), self.ev.append, self.f.open)
        self.r.start(); self.assertTrue(wait(lambda: self.r.state['link'] and 'freq' in self.r.state))

    def tearDown(self): self.r.stop()

    def test_state_scope_and_tune(self):
        self.assertTrue(wait(lambda: self.pics)); lo, hi, p = self.pics[0]
        self.assertEqual((lo, hi, len(p)), (3597500, 3797500, 475))
        self.r.send(civ.set_freq(7100000), freq=7100000); self.assertEqual(self.r.state['freq'], 7100000)
        self.assertTrue(wait(lambda: self.f.freq == 7100000)); time.sleep(1); self.assertEqual(self.r.state['freq'], 7100000)
        self.assertTrue(wait(lambda: all(k in self.r.state for k in civ.LEVELS), 6))

    def test_switched_off_radio_that_still_answers(self):
        # sammutettu radio vastaa kaapelista, mutta vain kieltävästi: ohjelma ei saa luulla sen olevan päällä
        for by_program in (True, False):
            if by_program: self.r.off = True; self.r.send(civ.POWER_OFF)
            else: self.f.standby, self.f.scope = True, False
            self.assertTrue(wait(lambda: not self.r.state['link'], 5)); time.sleep(1.5); self.assertFalse(self.r.state['link'])
            self.assertIsNotNone(self.r.press('a'))
            self.r.send(civ.POWER_ON); self.pics.clear()
            self.assertTrue(wait(lambda: self.r.state['link'] and self.pics, 6))

    def test_scope_returns_when_radio_wakes_late(self):
        self.assertTrue(wait(lambda: self.pics))
        for off in (False, True):       # off: sammutettu ohjelmasta, jolloin portti jää auki
            self.r.off = off; self.f.mute, self.f.scope = True, False
            self.assertTrue(wait(lambda: not self.r.state['link'], 5))
            self.f.mute = False; self.assertTrue(wait(lambda: self.r.state['link'], 5)); self.f.scope = False    # ensimmäinen pyyntö meni hukkaan
            self.pics.clear(); self.assertTrue(wait(lambda: self.pics, 5))
        n = sum(m[:2] == b'\x27\x11' for _, m in self.f.log); time.sleep(4)
        self.assertEqual(sum(m[:2] == b'\x27\x11' for _, m in self.f.log), n)      # kuva tulee: ei turhia pyyntöjä
        n = len(self.f.log); self.r.press('a')
        for _ in range(40): self.r.hold('a'); time.sleep(0.1)
        self.assertFalse([m for _, m in self.f.log[n:] if m[:1] == b'\x27' and m[1] in (0x10, 0x11)]); self.r.release('a')

    def test_key_and_release_repeats_until_confirmed(self):
        self.f.ignore_off = 3
        self.assertIsNone(self.r.press('a')); self.assertTrue(wait(lambda: self.f.tx, 0.3))
        self.r.release('b'); time.sleep(0.1); self.assertTrue(self.f.tx)
        self.r.release('a'); self.assertTrue(wait(lambda: not self.f.tx, 1.5))

    def test_silence_ends_tx(self):
        self.r.press('a'); wait(lambda: self.f.tx); t = time.monotonic()
        self.assertTrue(wait(lambda: not self.f.tx, 2)); self.assertLess(time.monotonic() - t, 1.3); self.assertEqual(self.ev, ['yhteys'])

    def test_high_swr_ends_tx(self):
        self.f.swr = 200; self.r.press('a')
        for _ in range(15): self.r.hold('a'); time.sleep(0.1)
        self.assertFalse(self.f.tx); self.assertEqual(self.ev, ['swr']); self.assertEqual(self.r.press('a'), 'Vapauta PTT ensin')

    def test_stop_ends_tx(self):
        self.r.press('a'); wait(lambda: self.f.tx); self.r.stop(); self.assertTrue(wait(lambda: not self.f.tx, 0.5))

    def test_cw_sends_and_ends_by_itself(self):
        self.f.mode = 3; self.assertTrue(wait(lambda: self.r.state.get('mode') == 'CW' and self.r.state.get('wpm') == 20, 6))
        self.r.send(*(civ.frame(0x1A, 0, *civ.bcd(c)) for c in range(1, 100)))      # muu liikenne ei viivytä
        t = time.monotonic()
        for s in 'CQ': self.assertIsNone(self.r.cw('a', s, 14))
        self.assertTrue(wait(lambda: self.f.text == 'CQ', 0.8)); self.assertGreater(self.f.leads[0], 0.17); self.assertTrue(self.f.tx); self.assertEqual(self.r.press('b'), 'Joku muu lähettää')
        self.assertTrue(wait(lambda: not self.f.tx, 4)); self.assertAlmostEqual(time.monotonic() - t, 28 * .06 + .4, delta=.3)
        self.assertEqual(self.ev, []); self.assertGreater(self.f.stopped, 0)

    def test_cw_keying_bridges_letters_but_never_starts(self):
        self.f.mode = 3; self.r.cw_keying('a', 1); time.sleep(.2); self.assertFalse(self.f.tx)
        self.r.cw('a', 'E', 4); wait(lambda: self.f.tx)
        for _ in range(6): time.sleep(.2); self.r.cw_keying('a', .4); self.r.cw_keying('b', 9)
        self.assertTrue(self.f.tx); t = time.monotonic(); self.assertTrue(wait(lambda: not self.f.tx, 2)); self.assertLess(time.monotonic() - t, .6)

    def test_cw_release_drops_rest(self):
        self.f.mode = 3; self.r.cw('a', 'A', 8); wait(lambda: self.f.tx); n = self.f.stopped; self.r.release('a')
        self.assertTrue(wait(lambda: not self.f.tx and self.f.stopped > n, 0.5)); time.sleep(.5); self.assertFalse(self.f.tx)

    def test_cw_high_swr(self):
        self.f.mode = 3; self.f.swr = 200; self.r.cw('a', '0', 22); self.assertTrue(wait(lambda: self.ev == ['swr'], 2)); self.assertTrue(wait(lambda: not self.f.tx, .5))
        self.assertEqual(self.r.cw('a', 'E', 4), 'Vapauta PTT ensin')

    def test_quick_tap_leaves_receive(self):
        for _ in range(20): self.r.press('a'); self.r.release('a')
        time.sleep(0.5); self.assertFalse(self.f.tx)

    def test_all_memories_arrive(self):
        self.r.send(*(civ.frame(0x1A, 0, *civ.bcd(c)) for c in range(1, 100)))
        self.assertTrue(wait(lambda: len(self.r.mem) == 99, 6))
        self.r.press('a'); self.assertTrue(wait(lambda: self.f.tx, 0.2))

    def test_tells_why_radio_is_silent(self):
        self.r.stop(); self.f.speed = termios.B19200; seen = []
        with mock.patch.object(radio, 'SILENT_S', 2):
            r = radio.Radio(lambda d: seen.append(d.get('why')), lambda *a: None, self.ev.append, self.f.open); r.start()
            self.assertTrue(wait(lambda: r.state['why'] == 'speed', 6)); self.assertEqual(r.press('a'), 'Radio ei vastaa'); self.assertFalse(self.f.tx)
            self.f.speed = termios.B115200; self.assertTrue(wait(lambda: r.state['link'] and r.state['why'] == '', 6)); r.stop()
            self.f.mute = True; r = radio.Radio(lambda d: None, lambda *a: None, self.ev.append, self.f.open); r.start()
            self.assertTrue(wait(lambda: r.state['why'] == 'silent', 8)); r.stop()
        def gone(): raise FileNotFoundError
        r = radio.Radio(lambda d: None, lambda *a: None, self.ev.append, gone); r.start(); self.assertTrue(wait(lambda: r.state['why'] == 'cable')); r.stop()

    def test_usb_drop_while_transmitting(self):
        # USB katoaa kesken lähetyksen (voimakas lähete kaapelissa): lopetuskäsky menee perille heti, kun yhteys palaa
        real, gone = radio.port.write, [False]
        def write(fd, data):
            if gone[0]: raise OSError('Write timeout')
            real(fd, data)
        def opener():
            if gone[0]: raise FileNotFoundError('radiota ei löydy')
            return self.f.open()
        self.r.opener = opener; self.assertTrue(wait(lambda: self.r.state.get('power') == 50, 5))
        with mock.patch.object(radio.port, 'write', write):
            for released in (False, True):          # True: PTT ehdittiin vapauttaa, mutta radio ei kuullut sitä
                self.ev.clear(); self.assertTrue(wait(lambda: self.r.state['link'] and self.r.press('a') is None, 5)); self.assertTrue(wait(lambda: self.f.tx and self.r.state['tx'], 1))
                gone[0] = True
                if released: self.r.release('a')
                self.assertTrue(wait(lambda: self.ev == ['usb'], 1)); time.sleep(1.5); self.assertTrue(self.f.tx); self.assertIsNotNone(self.r.press('a'))
                gone[0] = False; t = time.monotonic(); self.assertTrue(wait(lambda: not self.f.tx, 1)); self.assertLess(time.monotonic() - t, .3)
                self.assertTrue(wait(lambda: self.r.state['link'] and self.r.lost_at is None, 3)); self.assertTrue(wait(lambda: self.ev == ['usb', 'teho'], 3))
                # sama teho katkaisisi yhteyden uudelleen: radion teho on nyt puolet, ja käyttäjä voi nostaa sen itse
                half = (12, 25)[not released]; self.assertAlmostEqual(civ.to_percent(self.f.levels[0x0A]), half, delta=1); self.assertAlmostEqual(self.r.state['power'], half, delta=1)
                if not released: self.assertEqual(self.r.press('a'), 'Vapauta PTT ensin'); self.r.release('a')

    def _stalls(self, heals=True):
        """Radiolta tuleva tieto pysähtyy, mutta komennot menevät perille; portin uusi avaus korjaa (heals)."""
        stuck, real, opens = [False], radio.port.read, []
        def read(fd, t):
            if stuck[0]: time.sleep(t); return None
            return real(fd, t)
        def opener():
            opens.append(time.monotonic())
            if heals: stuck[0] = False
            return self.f.open()
        self.r.opener = opener; p = mock.patch.object(radio.port, 'read', read); p.start(); self.addCleanup(p.stop)
        self.assertTrue(wait(lambda: self.r.state.get('power') == 50, 5)); self.ev.clear()
        return stuck, opens

    def _talk(self, seconds):
        t = time.monotonic(); on = True
        while time.monotonic() - t < seconds: self.r.hold('a'); time.sleep(.02); on &= self.f.tx
        return on

    def test_short_usb_stall_keeps_tx(self):
        stuck, opens = self._stalls(); self.assertIsNone(self.r.press('a')); self.assertTrue(wait(lambda: self.f.tx)); self._talk(.6)
        for n in range(1, 4):
            stuck[0] = True; self.assertTrue(self._talk(1.5), 'lähetys katkesi'); self.assertEqual(len(opens), n); self.assertFalse(stuck[0])
        self.assertEqual(self.ev, []); self.assertTrue(self.r.state['link']); self.assertEqual(self.r.state['power'], 50)
        # PTT vapautetaan pysähdyksen aikana: lähetys loppuu heti
        stuck[0] = True; self.r.release('a'); self.assertTrue(wait(lambda: not self.f.tx, .3)); self.assertTrue(wait(lambda: self.r.state['tx'] is False and not stuck[0], 1))
        self.assertIsNone(self.r.press('a')); self.assertTrue(wait(lambda: self.f.tx, .5))
        # käyttäjän yhteys katkeaa samaan aikaan
        stuck[0] = True; self.assertTrue(wait(lambda: not self.f.tx, 1.5)); self.assertEqual(self.ev, ['yhteys'])

    def test_lasting_usb_stall_ends_tx(self):
        stuck, opens = self._stalls(False); self.r.press('a'); self.assertTrue(wait(lambda: self.f.tx)); self._talk(.6)
        stuck[0] = True; t = time.monotonic()
        while time.monotonic() - t < 2 and self.f.tx: self.r.hold('a'); time.sleep(.02)
        self.assertLess(time.monotonic() - t, 1.4); self.assertEqual(self.ev, ['usb']); self._talk(.5); self.assertFalse(self.f.tx); self.assertLess(len(opens), 5)

    def test_swr_guard_over_stalls(self):
        stuck, opens = self._stalls(); self.r.press('a'); self.assertTrue(wait(lambda: self.f.tx)); self._talk(.6)
        stuck[0] = True; self.f.swr = 200; self._talk(1.5); self.assertFalse(self.f.tx); self.assertEqual(self.ev, ['swr'])

    def test_constant_stalls_end_tx(self):
        stuck, opens = self._stalls(); self.r.press('a'); self.assertTrue(wait(lambda: self.f.tx)); self._talk(.6)
        for _ in range(8): stuck[0] = True; self._talk(1)
        self.assertFalse(self.f.tx); self.assertEqual(self.ev[0], 'usb'); self.assertLessEqual(len(opens), 7)

    def test_silent_radio_ends_tx_soon(self):
        self.r.press('a'); self.assertTrue(wait(lambda: self.r.state['tx'])); self.f.mute = True; t = time.monotonic()
        while time.monotonic() - t < 2 and self.f.tx: self.r.hold('a'); time.sleep(.05)
        self.assertFalse(self.f.tx); self.assertLess(time.monotonic() - t, 1.5); self.assertEqual(self.ev, ['usb'])

    def test_link_lost_refuses_ptt(self):
        self.f.mute = True; self.assertTrue(wait(lambda: not self.r.state['link'], 4)); self.assertEqual(self.r.press('a'), 'Radio ei vastaa')


class Trial(unittest.TestCase):
    def test_advice(self):
        rng = np.random.default_rng(3)
        def voice(level, noise=.0005, s=5):
            t = np.arange(48000 * s) / 48000; x = np.sin(2 * np.pi * 500 * t) * level * (np.sin(2 * np.pi * .7 * t) > 0) + rng.standard_normal(len(t)) * noise / 3
            return (np.clip(x, -1, 1) * 32767).astype(np.int16)
        a = lambda x, g=0, b=0, h=1: trial.advise(x, g, b, h)
        self.assertEqual(a(voice(.5))['new'], {'g': 0, 'b': 0, 'h': 1}); self.assertEqual(a(voice(.5), 9, 12)['new'], {'g': 0, 'b': 6, 'h': 1})      # 2.1.2027 räpeltänyt ääni
        self.assertIn(a(voice(.05))['new']['g'], (9, 12)); self.assertEqual(a(voice(.05), 12)['new']['g'], 12); self.assertEqual([a(voice(x))['new']['g'] for x in (.125, .17, .25)], [0, 0, 0]); self.assertLessEqual(a(voice(.125), 9)['new']['g'], 3)      # sama puhelin, eri kerrat; self.assertEqual(a(voice(.5, .15))['new']['h'], 2)
        self.assertEqual(a(voice(.001))['why'], 'hiljaa'); self.assertEqual(a(voice(0, .1))['why'], 'hiljaa'); self.assertEqual(a(voice(.5)[:20000])['why'], 'lyhyt')
        self.assertTrue(a(voice(1.5))['over']); self.assertFalse(a(voice(.5))['over'])

    def test_sounds_like_the_air(self):
        x = np.concatenate([np.zeros(12000, np.int16), (np.sin(np.arange(96000) * 2 * np.pi * 500 / 48000) * 16000).astype(np.int16)]); y = trial.render(x, 0, 0, 1)
        self.assertEqual(len(y), 32000); self.assertGreater(np.abs(y[9600:-9600].astype(int)).max(), .8 * 32768); self.assertAlmostEqual(np.abs(np.fft.rfft(y)).argmax() * 16000 / len(y), 500, delta=2); self.assertEqual(len(trial.render(x[:100], 0, 0, 0)), 0)
        rng = np.random.default_rng(5); t = np.arange(96000) / 48000; x[12000:] = np.clip(np.sin(2 * np.pi * 330 * t) * 26000 * np.abs(np.sin(4 * t)) * (np.sin(9 * t) > -.3) + rng.standard_normal(96000) * 150, -32767, 32767)
        for g, b, h in ((0, 0, 0), (0, 0, 1), (9, 12, 2), (18, 0, 1)):                        # sama ääni kuin lähetyksessä pala kerrallaan
            p = audio.Playback(); p.p, p.t0, p.hush.kind = type('P', (), {'write': lambda *a: None})(), -99, h
            c = server.Client.__new__(server.Client); c.amp, c.bright, c.raw, c.cut, c.loud, c.tint = audio.Limiter(10 ** (g / 20), .9), audio.Bright(), 0., 0, 0, np.zeros(2); c.bright.set(b)
            for i in range(12000, len(x), 960): p.mic(server.Station.speech(c, x[i:i + 960]))
            np.testing.assert_allclose(np.concatenate(p.q).astype(int), trial.on_air(x, g, b, h).astype(int), atol=40)


class Sound(unittest.TestCase):
    def test_limiter(self):
        l = audio.Limiter(); loud = (np.sin(np.arange(9600) / 20) * 32000).astype(np.int16)
        self.assertLessEqual(np.abs(l(loud)).max(), 0.3 * 32768)
        quiet = (np.sin(np.arange(9600) / 20) * 1000).astype(np.int16)
        self.assertAlmostEqual(np.abs(audio.Limiter()(quiet)).max(), 600, delta=5)      # ei koskaan nosta

    def test_hush(self):
        rng = np.random.default_rng(1); noise = lambda s: (rng.standard_normal(int(48000 * s)) * 60).astype(np.int16)     # noin -40 dB huiput
        def say(s, a): return (np.sin(np.arange(int(48000 * s)) * 2 * np.pi * 300 / 48000) * a).astype(np.int16)
        def run(h, x): return np.concatenate([h(x[i:i + 960]) for i in range(0, len(x), 960)])
        rms = lambda x: float(np.sqrt(np.mean(x.astype(float) ** 2)))
        for kind, least in ((0, 1), (1, 5), (2, 15)):
            h = audio.Hush(); h.kind = kind; x = np.concatenate([say(1, 9000), noise(2), say(.5, 9000)]); y = run(h, x)
            self.assertGreaterEqual(rms(x[96000:140000]) / rms(y[96000:140000]) + .01, least)           # tauko vaimenee
            y = np.append(y[480:], np.zeros(480, np.int16))       # 10 ms:n viive pois
            np.testing.assert_allclose(y[:48000], x[:48000], atol=1); np.testing.assert_allclose(y[144000:167000], x[144000:167000], atol=1)     # puhe ja sanan alku ennallaan
            np.testing.assert_allclose(y[48000:52800], x[48000:52800], atol=1)                         # sanan häntä ei katkea
        h = audio.Hush(); far = run(h, np.concatenate([say(1, 12000), say(2, 600)])); self.assertLess(rms(far[96000:]), 600 / 1.41 / 2)   # kaukainen puhe

    def test_speech_start_has_no_click(self):
        t = np.arange(48000) / 48000
        for hz in (150, 300, 700):
            for quiet in (40, 1500):
                x = np.concatenate([np.sin(2 * np.pi * hz * t) * quiet, np.sin(2 * np.pi * hz * t) * (quiet + (25000 - quiet) * (.5 - .5 * np.cos(np.pi * np.minimum(1, t / .008))))]).astype(np.int16)
                h, l = audio.Hush(), audio.Limiter(); y = np.concatenate([l(h(x[i:i + 960])) for i in range(0, len(x), 960)]).astype(float)
                bend = np.abs(np.diff(y, 2)); self.assertLess(bend[47000:60000].max(), bend[80000:].max() * 2 + 40, (hz, quiet)); self.assertLessEqual(np.abs(y).max(), .3 * 32768)

    def test_wind(self):
        t = np.arange(96000) / 48000
        def level(hz):
            w = audio.Wind(); x = (np.sin(2 * np.pi * hz * t) * 8000).astype(np.int16); y = np.concatenate([w(x[i:i + 960]) for i in range(0, 96000, 960)]); return np.abs(y[48000:]).max() / 8000
        self.assertLess(level(40), .02); self.assertLess(level(75), .08); self.assertAlmostEqual(level(150), .707, delta=.02)
        for hz in (300, 1000, 2700): self.assertAlmostEqual(level(hz), 1, delta=.02)

    def test_bright(self):
        t = np.arange(48000) / 48000
        def level(hz, db):
            b = audio.Bright(); b.set(db); x = (np.sin(2 * np.pi * hz * t) * 3000).astype(np.int16); y = np.concatenate([b(x[i:i + 960]) for i in range(0, 48000, 960)]); np.testing.assert_allclose(y[9000:], np.convolve(x, b.h)[9000:48000], atol=.01)    # palojen rajoilla ei naksu
            return 20 * np.log10(np.abs(y[24000:]).max() / 3000)
        for db in (6, 12):
            for hz in (200, 400): self.assertAlmostEqual(level(hz, db), 0, delta=.8)
            for hz in (2200, 2700): self.assertAlmostEqual(level(hz, db), db, delta=.8)
        self.assertGreater(level(1200, 12), 3); self.assertLess(level(12000, 12), 2)
        c = server.Client(None); x = (np.sin(2 * np.pi * 2500 * t[:9600]) * 30000).astype(np.int16); s = lambda: np.concatenate([server.Station.speech(c, x[i:i + 960]) for i in range(0, 9600, 960)])
        self.assertIs(server.Station.speech(c, x), x)                                  # nolla: ääni kulkee koskematta
        c.bright.set(15); y = s(); self.assertEqual(y.dtype, np.int16); self.assertLessEqual(np.abs(y.astype(int)).max(), .9 * 32768); self.assertGreater(c.tint[1], c.tint[0])
        c.bright.set(99); self.assertEqual(c.bright.db, 15)

    def test_listener_boost(self):
        async def run(level, boost):
            t = audio.RadioTrack(); t.boost = boost; out = []
            for n in range(60):
                t.push(audio.tone(n * 960, hz=700, level=level)); out.append(audio.to_mono(await t.recv()))
            y = np.concatenate(out[30:]).astype(float); s = np.abs(np.fft.rfft(y * np.hanning(len(y)))); k = s.argmax()
            clean = 1 - np.sqrt((s[k - 5:k + 6] ** 2).sum() / (s ** 2).sum()); return np.abs(y).max() / 32768, clean
        quiet, bad = asyncio.run(run(.1, 4)); self.assertAlmostEqual(quiet, .4, delta=.02); self.assertLess(bad, .001)
        loud, bad = asyncio.run(run(.8, 4)); self.assertLessEqual(loud, .901); self.assertGreater(loud, .8); self.assertLess(bad, .01)
        faint, bad = asyncio.run(run(.02, 32)); self.assertAlmostEqual(faint, .64, delta=.03); self.assertLess(bad, .01)
        loud, bad = asyncio.run(run(.5, 32)); self.assertLessEqual(loud, .901); self.assertGreater(loud, .8); self.assertLess(bad, .01)
        same, _ = asyncio.run(run(.5, 1)); self.assertAlmostEqual(same, .5, delta=.01)

    def test_clean(self):
        n = 48000 * 7; t = np.arange(n) / 48000; rng = np.random.default_rng(1)
        X = np.fft.rfft(rng.normal(size=n)); f = np.fft.rfftfreq(n, 1 / 48000); X[(f < 300) | (f > 2700)] = 0
        noise = np.fft.irfft(X, n); noise *= 300 / noise.std(); s = 900 * np.sin(2 * np.pi * 600 * t) * ((t % .24) < .12)
        def run(x):
            c = clean.Clean(); return np.concatenate([c(x[i:i + 960].astype(np.int16)) for i in range(0, n, 960)])[1440:].astype(float)
        late = slice(48000 * 4, None); y = run(noise); self.assertLess(y[late].std(), .45 * noise.std())
        y = run(s + noise)[late]; s = s[:n - 1440][late]; g = (y @ s) / (s @ s); self.assertGreater(g, .55); self.assertLess((y - g * s).std() / g, .75 * 300)
        self.assertEqual(np.abs(clean.Clean()(np.zeros(960, np.int16))).max(), 0)

    def test_tone(self):
        x = np.concatenate([audio.tone(i * 960) for i in range(50)]); f = np.abs(np.fft.rfft(x)); self.assertEqual(int(f.argmax()), 1750)


def typed(parts):
    """Lukijan teksti näytöllä: '\b' pyyhkii edellisen merkin."""
    out = ''
    for c in ''.join(parts): out = out[:-1] if c == '\b' else out + c
    return out


class Reading(unittest.TestCase):
    def test_words_from_uneven_gaps(self):
        def text(*signs):
            w = decode.Words(); return typed(w.add(c, g) for c, g in signs)
        self.assertEqual(text(('D', 9), ('E', .6), ('O', .65), ('H', 1.2), ('6', .6), ('L', .6), ('B', .6), ('K', .6)), 'DE OH6LBK')
        self.assertEqual(text(('T', 9), ('E', .6), ('S', .7), ('T', .6), ('H', 2), ('W', .7), ('?', .6)), 'TEST HW?')
        long = [(c, 1.5 if i % 6 == 0 else .6) for i, c in enumerate('OH6LBK' * 15)]; self.assertEqual(text(*long), ' '.join(['OH6LBK'] * 15))

    def test_cw_reader(self):
        def read(pcm):
            r = decode.Reader(civ.MORSE); return typed(r(pcm[i:i + 960]) for i in range(0, len(pcm) - 959, 960)), r
        for w, snr, hz, fade, hand in ((13, 20, 600, 0, 0), (25, 20, 800, 0, 0), (36, 20, 500, 0, 0), (20, -3, 600, 0, 0), (22, 10, 600, .9, 0), (17, 8, 600, 0, .13)):
            got, r = read(sim.morse('CQ DE OH6LBK 599 K', w, snr, hz, fade=fade, hand=hand)); want = 'CQ DE OH6LBK 599 K'; near = min(sum(x != y for x, y in zip(want, got[i:])) for i in range(max(1, len(got) - len(want) + 1))); self.assertLessEqual(near, 1 if fade or snr < 0 else 0, got)     # häipyvästä ja hyvin heikosta saa mennä yksi merkki väärin
            self.assertAlmostEqual(r.wpm, w, delta=2.5)
        self.assertEqual(read((np.random.default_rng(2).normal(size=480000) * 1500).astype(np.int16))[0], '')     # kohina ei tuota tekstiä
        self.assertEqual(read(np.concatenate([audio.tone(i * 960, hz=600) for i in range(400)]))[0].strip(), '')


def package(version, **change):
    """Julkaisun paketti tästä ohjelmasta; change: polku -> uusi sisältö, None = poistetaan."""
    import tarfile
    top, b = pathlib.Path(__file__).resolve().parent.parent, io.BytesIO()
    files = {str(f.relative_to(top)).replace(os.sep, '/'): f.read_bytes() for d in ('lbk', 'web') for f in (top / d).rglob('*') if f.is_file() and '__pycache__' not in f.parts}
    files.update({'LICENSE': b'x', 'README.md': b'x', 'lbk/__init__.py': b"VERSION = '%s'\n" % version.encode(), **change})
    with tarfile.open(fileobj=b, mode='w:gz') as t:
        for n, d in files.items():
            if d is not None: i = tarfile.TarInfo('lbkremote-%s/%s' % (version, n)); i.size = len(d); t.addfile(i, io.BytesIO(d))
    return b.getvalue()


class Renew(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp())
        for p in ('lbk', 'web'): (self.d / p).mkdir(); (self.d / p / 'vanha.txt').write_text('1')
        (self.d / 'LICENSE').write_text('vanha'); (self.d / 'oma.txt').write_text('1')

    def old(self): return all((self.d / p / 'vanha.txt').exists() for p in ('lbk', 'web')) and (self.d / 'LICENSE').read_text() == 'vanha'

    def test_new_version_takes_over(self):
        renew.unpack(package('9.1'), self.d); self.assertFalse((self.d / 'uusi/README.md').exists()); renew.check('9.1', self.d); self.assertTrue(self.old())
        renew.swap('9.1', self.d); self.assertIn('9.1', (self.d / 'lbk/__init__.py').read_text()); self.assertFalse((self.d / 'lbk/vanha.txt').exists()); self.assertTrue((self.d / 'oma.txt').exists()); self.assertFalse((self.d / 'uusi').exists())
        self.assertFalse(renew.after(self.d)); self.assertFalse(self.old())                                            # vanha pysähtyi vaihtoa varten
        import http.server, threading
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self): self.send_response(200); self.end_headers()
            def log_message(self, *a): pass
        h = http.server.HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=h.serve_forever, daemon=True).start()
        renew.watch(h.server_port, self.d).join(25); h.shutdown(); h.server_close()
        self.assertFalse((self.d / 'vanha').exists()); self.assertFalse(renew.after(self.d)); self.assertFalse(self.old()); self.assertIsNone(renew.watch(1, self.d))

    def test_broken_start_brings_old_back(self):
        renew.unpack(package('9.1'), self.d); renew.swap('9.1', self.d); self.assertFalse(renew.after(self.d)); self.assertTrue(renew.after(self.d))
        self.assertTrue(self.old()); self.assertEqual(renew.failed(self.d), '9.1'); self.assertFalse((self.d / 'vanha').exists()); self.assertFalse(renew.after(self.d)); self.assertTrue(self.old())
        with mock.patch.object(renew, 'TRIAL', 2), mock.patch.object(renew.os, '_exit') as end:             # käynnistyi mutta ei vastaa
            renew.unpack(package('9.1'), self.d); renew.swap('9.1', self.d); renew.watch(1, self.d).join(15); end.assert_called_once_with(1)

    def test_bad_package_changes_nothing(self):
        import tarfile
        def refused(why, data, version='9.1'):
            with self.assertRaisesRegex(renew.Fail, why): renew.unpack(data, self.d); renew.check(version, self.d)
            self.assertTrue(self.old())
        refused('viallinen', b'ei paketti'); refused('viallinen', package('9.1')[:20000]); refused('viallinen', package('9.1', **{'web/index.html': None}))
        refused('ei toimi', package('9.0')); refused('ei toimi', package('9.1', **{'lbk/server.py': b'import puuttuva_kirjasto'}))
        refused('asennuskomennolla', package('9.1', **{'lbk/renew.py': b'INSTALL = 99\n'}))
        for name in ('lbk/../../ulos', 'web/..', 'lbk/a b', 'lbk//ulos'): refused('viallinen', package('9.1', **{name: b'x'}))
        self.assertFalse((self.d.parent / 'ulos').exists())
        b = io.BytesIO()
        with tarfile.open(fileobj=b, mode='w:gz') as t: i = tarfile.TarInfo('x/web/linkki'); i.type = tarfile.SYMTYPE; i.linkname = '/etc/passwd'; t.addfile(i)
        refused('viallinen', b.getvalue())
        with self.assertRaises(renew.Fail): renew.fetch('9.1', 'http://127.0.0.1:1/%s')

    def test_failed_swap_restores(self):
        renew.unpack(package('9.1'), self.d); real = renew.move
        def bad(a, b):
            if 'uusi' in str(a) and 'web' in str(a): raise OSError('levy')
            return real(a, b)
        with mock.patch.object(renew, 'move', bad), self.assertRaises(renew.Fail): renew.swap('9.1', self.d)
        self.assertTrue(self.old()); self.assertFalse(renew.after(self.d)); self.assertTrue(self.old())

    def test_only_when_restarted_by_service(self): self.assertFalse(renew.can())


class Reading2(unittest.TestCase):
    def test_cw_reader_radio_agc_sags_marks(self):
        """Oikeasta radiosta mitattu: AGC painaa viivan nopeasti neljännekseen, ja merkit kuuluvat pitempinä kuin välit."""
        dot, e = 3200, [np.zeros(60000)]
        for w in 'CQ CQ DE OH6LBK OH6LBK PSE K'.split():
            for c in w:
                for x in next(k for k, v in civ.MORSE.items() if v == c):
                    n = int(dot * (1.3 if x == '.' else 3.3)); e += [.24 + .76 * np.exp(-np.arange(n) / 2600), np.zeros(int(dot * .7))]
                e.append(np.zeros(2 * dot))
            e.append(np.zeros(3 * dot))
        e = np.concatenate([*e, np.zeros(96000)]); e = np.convolve(e, np.hanning(480) / np.hanning(480).sum(), 'same'); n = np.arange(len(e))
        x = (3000 * e * np.sin(2 * np.pi * 596 * n / 48000) + np.random.default_rng(6).normal(size=len(e)) * 500).astype(np.int16)
        r = decode.Reader(civ.MORSE); got = typed(r(x[i:i + 960]) for i in range(0, len(x) - 959, 960))
        self.assertIn('DE OH6LBK OH6LBK PSE K', got); self.assertAlmostEqual(r.wpm, 18, delta=2)

    def test_cw_reader_stays_on_station_in_a_crowd(self):
        """Kilpailuruuhka: oma asema pitää taukoja, ja 200 Hz:n päässä toinen kutsuu voimakkaampana koko ajan."""
        a, b = np.concatenate([sim.morse('TU G4PIQ TEST', 32, 20, 590)] * 3) * .6, np.concatenate([sim.morse('CQ TEST DL1ABC DL1ABC', 28, 20, 800)] * 4) * .8
        k = min(len(a), len(b)); x = (a[:k] + b[:k]).astype(np.int16); r = decode.Reader(civ.MORSE)
        self.assertEqual(typed(r(x[i:i + 960]) for i in range(0, k - 959, 960)).split(), 'TU G4PIQ TEST'.split() * 3)

    def test_reader_runs_as_its_own_program(self):
        """Laskenta ei saa viedä aikaa ääneltä: teksti tulee toisesta ohjelmasta, uusi asema alkaa alusta ja ohjelma loppuu."""
        async def go():
            got, l = [], None; l = decode.Listener(lambda t, w: got.append(t)); x = sim.morse('CQ DE OH6LBK K', 25)
            def feed(): [l.feed(x[i:i + 960]) for i in range(0, len(x) - 959, 960)]
            async def until(f):
                for _ in range(300):
                    if f(): return True
                    await asyncio.sleep(.1)
            t0 = time.monotonic(); feed(); self.assertLess(time.monotonic() - t0, 1); p = l.proc
            self.assertTrue(await until(lambda: 'DE OH6LBK K' in typed(got)), got); l.fresh(); self.assertIsNone(l.reader); got.clear(); feed(); self.assertIs(l.proc, p)
            self.assertTrue(await until(lambda: 'DE OH6LBK K' in typed(got)), got)
            l.stop(); self.assertIs(l.proc, p); l.used -= 100; l.stop(); self.assertIsNone(l.proc); self.assertIsNotNone(p.wait(5))
        asyncio.run(go())

    def test_word_gaps_without_known_words(self):
        w = decode.Words(); self.assertEqual(typed(w.add(c, g) for c, g in (('X', 9), ('Å', .6), ('J', 1.5), ('Ö', .6), ('V', .6), ('Z', 1.5), ('U', .6))), 'XÅ JÖV ZU')

    def test_cw_reader_narrow_filter_and_neighbour(self):
        def read(pcm):
            r = decode.Reader(civ.MORSE); return typed(r(pcm[i:i + 960]) for i in range(0, len(pcm) - 959, 960))
        def narrow(x, lo=475, hi=725):
            f = np.fft.rfft(x); z = np.fft.rfftfreq(len(x), 1 / 48000); f[(z < lo) | (z > hi)] = 0; return np.fft.irfft(f, len(x))
        n = narrow(np.random.default_rng(3).normal(size=48000 * 15)); self.assertEqual(read((n / n.std() * 2500).astype(np.int16)).strip(), '')
        own, other = sim.morse('CQ DE OH6LBK 599 K', 20, 12, 600), sim.morse('TEST G3ABC TEST G3ABC TEST', 26, 20, 850)
        k = min(len(own), len(other)); self.assertIn('CQ DE OH6LBK 599', read((own[:k] * .5 + other[:k] * .7).astype(np.int16)) + read((own * .5).astype(np.int16))[k:])
        def loose(text, dot=2880):           # käsin annettu: merkkien välissä 4,5 ja sanojen välissä 10 pistettä
            e = [np.zeros(48000)]
            for w in text.split():
                for c in w:
                    for x in next(k for k, v in civ.MORSE.items() if v == c): e += [np.ones(dot if x == '.' else 3 * dot), np.zeros(dot)]
                    e.append(np.zeros(int(3.5 * dot)))
                e.append(np.zeros(int(5.5 * dot)))
            e = np.concatenate([*e, np.zeros(96000)]); n = np.arange(len(e)); return 6000 * e * np.sin(2 * np.pi * 600 * n / 48000) + np.random.default_rng(4).normal(size=len(e)) * 400
        self.assertIn('OH6LBK OH6LBK K', read(loose('CQ CQ DE OH6LBK OH6LBK K').astype(np.int16)))
        own, other = sim.morse('CQ DE OH6LBK 599 K', 20, 12, 600), sim.morse('TEST G3ABC TEST G3ABC TEST', 26, 20, 800); k = min(len(own), len(other))
        self.assertIn('OH6LBK 599', read((own[:k] * .5 + other[:k] * .7).astype(np.int16)) + read((own * .5).astype(np.int16))[k:])      # 200 Hz:n päässä voimakkaampi
        for hz in (480, 600, 790): self.assertAlmostEqual(decode.tone(sim.morse('CQ DE', 20, 10, hz)[48000:48000 * 3], 600), hz, delta=6)
        self.assertIsNone(decode.tone((n / n.std() * 2500).astype(np.int16)[:72000]))


class Flow(unittest.IsolatedAsyncioTestCase):
    async def test_uneven_network_is_smooth_from_the_start(self):
        path = tempfile.mktemp(); p = audio.Playback(sim.play_to(path)); await p.start(); p.hush.kind = 0; p.t0 -= 1
        n, t0 = 0, time.monotonic()
        for wait_ms in [20, 0, 70, 0, 0, 20, 60, 0, 0, 20] * 8:              # paketit tulevat ryppäinä
            t0 += wait_ms / 1000; await asyncio.sleep(max(0, t0 - time.monotonic())); p.mic(audio.tone(n, hz=440)); n += 960
        await asyncio.sleep(.3); gaps = p.gaps; await p.stop()
        y = np.fromfile(path, np.int16); loud = np.flatnonzero(np.abs(y) > 200); self.assertLess(np.diff(loud).max(), 48)    # ei yhtään aukkoa
        self.assertGreater(len(loud) / 48000, 1.4); self.assertLessEqual(gaps, 1)

    async def test_delay_does_not_stay_grown(self):
        p = audio.Playback(sim.play_to('/dev/null')); await p.start(); p.t0 -= 1
        for n in range(40): p.mic(audio.tone(n * 960))
        for n in range(40): await asyncio.sleep(.02); p.mic(audio.tone(n * 960))
        self.assertLessEqual(len(p.q), 14); await p.stop()


class Pins(unittest.TestCase):
    def test_pin(self):
        p = server.Pin(tempfile.mkdtemp() + '/a/c.json')
        self.assertFalse(p.choose('12345')); self.assertTrue(p.choose('123456')); self.assertFalse(p.choose('999999'))
        self.assertEqual(oct(os.stat(p.path).st_mode & 0o777), '0o600'); self.assertNotIn('123456', p.path.read_text())
        t = p.new_session(); q = server.Pin(p.path); self.assertTrue(q.valid(t)); self.assertFalse(q.valid('x')); q.logout(t); self.assertFalse(q.valid(t))
        for i in range(5): self.assertIs(p.check('000000', 10), False)
        self.assertEqual(p.check('123456', 11), 'lukossa'); self.assertIs(p.check('123456', 99), True)


class Page(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().set_debug(False)      # vianetsintätila hidastaa niin, että ääni pätkii Raspberry Pi 3:lla
        self.f, self.sv, self.wav = sim.FakeRadio(), sim.FakeServices(), tempfile.mktemp()
        self.pin = server.Pin(tempfile.mkdtemp() + '/c.json'); self.pin.choose('123456')
        self.st = server.Station(self.sv, self.f.open, sim.REC, sim.play_to(self.wav), home=tempfile.mkdtemp())
        self.run_ = web.AppRunner(server.make_app(self.st, self.pin)); await self.run_.setup()
        site = web.TCPSite(self.run_, '127.0.0.1', 0); await site.start()
        self.url = 'http://127.0.0.1:%d' % site._server.sockets[0].getsockname()[1]
        self.s = ClientSession(headers={'Cookie': 'lbk=' + self.pin.new_session()}); self.seen = []

    async def asyncTearDown(self): await self.s.close(); await self.run_.cleanup()

    async def join(self):
        ws = await self.s.ws_connect(self.url + '/ws')
        async def read():
            async for m in ws: self.seen.append(json.loads(m.data) if m.type == WSMsgType.TEXT else m.data)
        self.reader = asyncio.create_task(read()); return ws

    async def until(self, f, s=5):
        end = time.monotonic() + s
        while time.monotonic() < end:
            if f(): return True
            await asyncio.sleep(0.02)
        return False


class EndToEnd(Page):
    async def test_no_entry_without_login(self):
        async with ClientSession() as s:
            for h in ({}, {'Cookie': 'lbk=x'}):
                async with s.get(self.url + '/ws', headers=h) as r: self.assertEqual(r.status, 403)
            async with s.post(self.url + '/login', json={'pin': '000000'}) as r: self.assertEqual(r.status, 403)
            async with s.get(self.url + '/../lbk/server.py') as r: self.assertEqual(r.status, 404)
        async with self.s.get(self.url + '/ws', headers={'Origin': 'https://paha.example'}) as r: self.assertEqual(r.status, 403)

    async def test_take_listen_talk_give(self):
        ws = await self.join(); self.sv.used = True
        await ws.send_json({'a': 'ptt', 'v': True}); await ws.send_json({'a': 'take'})
        self.assertTrue(await self.until(lambda: {'k': 'busy'} in self.seen)); self.assertEqual(self.sv.calls, []); self.assertFalse(self.f.tx)
        await ws.send_json({'a': 'take', 'force': True})
        self.assertTrue(await self.until(lambda: self.st.radio and self.st.radio.state['link'])); self.assertEqual(self.sv.calls, ['stop'])
        self.assertTrue(await self.until(lambda: any(isinstance(x, bytes) and len(x) == 484 for x in self.seen)))
        pc, got = RTCPeerConnection(), []
        mic = audio.RadioTrack(); pc.addTrack(mic)
        async def talk():
            n = 0
            while True: mic.push(audio.tone(n, hz=700, level=0.9)); n += 960; await asyncio.sleep(0.02)
        talker = asyncio.create_task(talk())
        @pc.on('track')
        def on(t):
            async def rd():
                
                try:
                    while True: got.append(audio.to_mono(await t.recv()))
                except MediaStreamError: pass
            self.rd = asyncio.create_task(rd())
        await pc.setLocalDescription(await pc.createOffer()); await ws.send_json({'a': 'rtc', 'sdp': pc.localDescription.sdp})
        self.assertTrue(await self.until(lambda: any(isinstance(x, dict) and x.get('k') == 'rtc' for x in self.seen), 15))
        await pc.setRemoteDescription(RTCSessionDescription(next(x['sdp'] for x in self.seen if isinstance(x, dict) and x.get('k') == 'rtc'), 'answer'))
        self.assertTrue(await self.until(lambda: len(got) > 100, 15))
        x = np.concatenate(got[-50:]); hz = np.abs(np.fft.rfft(x)).argmax() * 48000 / len(x); self.assertAlmostEqual(hz, 440, delta=3)
        self.assertFalse(os.path.exists(self.wav))
        pb, first, plain = self.st.playback, [], self.st.playback._write
        def spy(pcm):
            if pb.t0 and np.abs(pcm.astype(int)).max() > 0: first.append(time.monotonic() - pb.t0)
            plain(pcm)
        pb._write = spy
        order, start, press = [], self.st.playback.start, self.st.radio.press
        async def start2(): order.append('ääni'); await start()
        def press2(*a): order.append('lähetys'); return press(*a)
        self.st.playback.start, self.st.radio.press = start2, press2
        await ws.send_json({'a': 'ptt', 'v': True})
        for _ in range(12): await asyncio.sleep(0.1); await ws.send_json({'a': 'hold'})
        self.assertTrue(self.f.tx); f0 = self.f.freq; await ws.send_json({'a': 'freq', 'v': 7000000}); await asyncio.sleep(0.1); self.assertEqual(self.f.freq, f0)
        await ws.send_json({'a': 'ptt', 'v': False}); self.assertTrue(await self.until(lambda: not self.f.tx, 1))
        self.assertEqual(order, ['ääni', 'lähetys'])
        y = np.fromfile(self.wav, np.int16); self.assertGreaterEqual(first[0], audio.START_MUTE_S); self.assertLess(first[0], 0.75)   # alku hiljaa
        z = y[24000:].astype(float); hz = np.abs(np.fft.rfft(z)).argmax() * 48000 / len(z); self.assertAlmostEqual(hz, 700, delta=5)
        self.assertLessEqual(np.abs(z).max(), 0.3 * 32768)
        # yhteys katkeaa kesken lähetyksen
        await ws.send_json({'a': 'ptt', 'v': True}); self.assertTrue(await self.until(lambda: self.f.tx)); await ws.close(); self.assertTrue(await self.until(lambda: not self.f.tx, 1))
        talker.cancel(); await pc.close()
        await self.st.give(); self.assertEqual(self.sv.calls, ['stop', 'start']); self.assertIsNone(self.st.radio)

    async def test_other_program_started_elsewhere_gets_radio(self):
        await self.join(); await self.st.take(); await asyncio.sleep(0.5); self.sv.other = True
        self.assertTrue(await self.until(lambda: self.st.radio is None, 6)); self.assertEqual(self.sv.calls, ['stop'])

    async def test_cw_starts_with_fil1(self):
        self.f.mode, self.f.fil = 0, 2; ws = await self.join(); await self.st.take(); r = self.st.radio
        self.assertTrue(await self.until(lambda: r.state.get('mode') == 'LSB' and r.state.get('filter') == 2))
        await ws.send_json({'a': 'mode', 'v': 'CW'}); self.assertTrue(await self.until(lambda: self.f.mode == 3 and self.f.fil == 1, 3))
        await ws.send_json({'a': 'fil', 'v': 3}); self.assertTrue(await self.until(lambda: self.f.fil == 3, 3))
        await ws.send_json({'a': 'mode', 'v': 'CW'}); await asyncio.sleep(.6); self.assertEqual((self.f.fil, r.state['filter']), (3, 3))     # oma valinta pysyy
        await ws.send_json({'a': 'mode', 'v': 'USB'}); await asyncio.sleep(.5); self.assertEqual(self.f.mode, 1)

    async def test_cw_from_page_and_lost_connection(self):
        self.f.mode = 0; ws = await self.join(); await self.st.take(); self.assertTrue(await self.until(lambda: self.st.radio.state.get('mode') == 'LSB'))
        await ws.send_json({'a': 'cw', 'v': '.-'}); await asyncio.sleep(.3); self.assertFalse(self.f.tx)          # vain CW:llä
        await ws.send_json({'a': 'mode', 'v': 'CW'}); await ws.send_json({'a': 'wpm', 'v': 12}); await asyncio.sleep(.3)
        for x in ('-.-.', '--.-', ' ', '........', '.-.-'): await ws.send_json({'a': 'cw', 'v': x})
        self.assertTrue(await self.until(lambda: self.f.text == 'CQ ^EEEEEEEE^AA', 3)); self.assertTrue(self.f.tx)
        self.assertTrue(await self.until(lambda: ''.join(x['t'] for x in self.seen if isinstance(x, dict) and x['k'] == 'cw') == 'CQ ........Ä', 1))
        self.assertTrue(self.st._quiet())
        await ws.close(); self.assertTrue(await self.until(lambda: not self.f.tx, 1)); self.assertTrue(await self.until(lambda: self.f.stopped > 1, 1))
        self.assertTrue(await self.until(lambda: not self.st._quiet(), 2))

    async def test_page_hears_server_without_radio(self):
        await self.join(); self.seen.clear(); self.assertTrue(await self.until(lambda: {'k': 'up'} in self.seen, 4))

    async def test_halt(self):
        ws = await self.join(); await self.st.take(); self.assertTrue(await self.until(lambda: self.st.radio.state['link'])); errs = lambda: [x['t'][:12] for x in self.seen if isinstance(x, dict) and x['k'] == 'err']
        self.st.radio.press('muu'); await ws.send_json({'a': 'halt', 'v': 'off'}); self.assertTrue(await self.until(lambda: errs() == ['Lähetys on p'])); self.st.radio.release('muu')     # ei kesken lähetyksen
        self.sv.allowed = False; await ws.send_json({'a': 'halt', 'v': 'off'}); self.assertTrue(await self.until(lambda: len(errs()) == 2)); self.assertIsNotNone(self.st.radio); self.assertEqual(self.sv.calls, ['stop'])
        self.sv.allowed = True; await ws.send_json({'a': 'halt', 'v': True}); await asyncio.sleep(.2); self.assertIsNotNone(self.st.radio)
        await ws.send_json({'a': 'halt', 'v': 'off'}); self.assertTrue(await self.until(lambda: 'off' in self.sv.calls)); self.assertIsNone(self.st.radio); self.assertFalse(self.f.tx)
        self.assertEqual(self.sv.calls, ['stop', 'off']); self.assertIn({'k': 'halt', 'how': 'off'}, self.seen); self.assertEqual(len(errs()), 2)
        self.sv.works = False; await ws.send_json({'a': 'halt', 'v': 'boot'}); self.assertTrue(await self.until(lambda: len(errs()) == 3)); self.assertEqual(self.sv.calls[-1], 'boot'); self.assertIn({'k': 'halt', 'how': None}, self.seen)

    async def test_renew(self):
        ws = await self.join(); await self.st.take(); self.assertTrue(await self.until(lambda: self.st.radio.state['link'])); errs = lambda: [x['t'][:10] for x in self.seen if isinstance(x, dict) and x['k'] == 'err']
        u, got = self.st.updates, []; steps = lambda: [x['s'] for x in self.seen if isinstance(x, dict) and x['k'] == 'renew']
        def fetch(v): got.append(v); return b''
        with mock.patch.object(renew, 'fetch', fetch), mock.patch.object(renew, 'unpack'), mock.patch.object(renew, 'check') as check, mock.patch.object(renew, 'swap') as swap:
            go = lambda v='9.1': ws.send_json({'a': 'renew', 'v': v})
            await go(); await asyncio.sleep(.2); u.new = '9.1'; await go(); await asyncio.sleep(.2); u.can = True; await go('9.2'); await asyncio.sleep(.3); self.assertEqual(got, [])          # ei lupaa, ei uutta tai väärä numero
            self.st.radio.press('muu'); await go(); self.assertTrue(await self.until(lambda: errs() == ['Lähetys on'])); self.st.radio.release('muu'); self.assertEqual(got, [])
            s2 = ClientSession(headers={'Cookie': 'lbk=' + self.pin.new_session()}); w2 = await s2.ws_connect(self.url + '/ws'); self.assertTrue(await self.until(lambda: len(self.st.clients) == 2))
            await go(); self.assertTrue(await self.until(lambda: len(errs()) == 2)); self.assertEqual(got, []); await w2.close(); await s2.close(); self.assertTrue(await self.until(lambda: len(self.st.clients) == 1))
            check.side_effect = renew.Fail('Päivitys on viallinen'); await go(); self.assertTrue(await self.until(lambda: len(errs()) == 3)); self.assertIsNotNone(self.st.radio); swap.assert_not_called(); self.assertIsNone(steps()[-1])
            check.side_effect = None; await go(); self.assertTrue(await self.until(lambda: 'restart' in self.sv.calls)); self.assertIsNone(self.st.radio); self.assertFalse(self.f.tx); swap.assert_called_once_with('9.1'); self.assertTrue(await self.until(lambda: steps()[-3:] == ['load', 'try', 'boot']))

    async def test_idle_gives_back(self):
        self.st.idle = 1; await self.st.take(); self.assertTrue(await self.until(lambda: self.sv.calls == ['stop', 'start'], 8))

    async def test_split(self):
        ws = await self.join(); await self.st.take(); r = self.st.radio
        self.assertTrue(await self.until(lambda: r.state.get('split') is False and r.state.get('tx_freq') == 7100000 and r.state.get('freq') and r.state.get('mode'), 6))
        async def do(a, v=0, **x): await ws.send_json({'a': a, 'v': v, **x})
        await do('txfreq', 3700000); await do('split', True); await do('txfreq', 3704000)
        self.assertTrue(await self.until(lambda: self.f.split and self.f.other == (3704000, 0)))
        await asyncio.sleep(1.6); self.assertEqual((r.state['freq'], r.state['tx_freq'], r.state['split']), (3699000, 3704000, True))
        await do('ptt', True); self.assertTrue(await self.until(lambda: self.f.tx)); self.assertEqual(self.f.sent_on, (3704000, 0))
        await do('split', False); await do('swap'); await asyncio.sleep(.2); self.assertTrue(self.f.split); self.assertEqual(self.f.freq, 3699000)   # ei vaihdu kesken lähetyksen
        await do('ptt', False); self.assertTrue(await self.until(lambda: not self.f.tx))
        await do('swap'); self.assertTrue(await self.until(lambda: (self.f.freq, self.f.other[0]) == (3704000, 3699000)))
        await do('txfreq', 14200000); await do('freq', 3710000); self.assertTrue(await self.until(lambda: self.f.freq == 3710000)); self.assertTrue(self.f.split); self.assertEqual(self.f.other[0], 3699000)
        await do('freq', 14200000); self.assertTrue(await self.until(lambda: self.f.freq == 14200000)); self.assertFalse(self.f.split)      # toinen bandi
        await do('split', True); self.assertTrue(await self.until(lambda: self.f.split)); await do('mode', 'CW'); self.assertTrue(await self.until(lambda: self.f.mode == 3)); self.assertFalse(self.f.split)

    async def test_tone_only_fm_and_memories(self):
        ws = await self.join(); await self.st.take(); await self.until(lambda: self.st.radio.state.get('mode'))
        await ws.send_json({'a': 'tone'}); await asyncio.sleep(0.3); self.assertFalse(self.f.tx)
        await ws.send_json({'a': 'mode', 'v': 'FM'}); await asyncio.sleep(0.2); await ws.send_json({'a': 'tone'})
        self.assertTrue(await self.until(lambda: self.f.tx, 1)); self.assertTrue(await self.until(lambda: not self.f.tx, 2.5))
        await ws.send_json({'a': 'store', 'v': 5}); self.assertTrue(await self.until(lambda: 5 in self.st.radio.mem)); self.assertEqual(self.st.radio.mem[5]['freq'], 3699000)
        await ws.send_json({'a': 'mems'}); self.assertTrue(await self.until(lambda: len(self.st.radio.mem) == 99, 8))
        await ws.send_json({'a': 'recall', 'v': 1}); self.assertTrue(await self.until(lambda: self.st.radio.state['freq'] == 145500000))



class Extras(Page):
    async def test_receive_controls(self):
        ws = await self.join(); await self.st.take(); r = self.st.radio
        self.assertTrue(await self.until(lambda: r.state.get('mode') and all(k in r.state for k in ('att', 'amp', 'agc', 'width', 'rit', 'rit_on', 'notch')), 8))
        async def do(a, v=0, **x): await ws.send_json({'a': a, 'v': v, **x})
        await do('fil', 3); await do('front', 'att'); await do('agc', 1); await do('notch', True); await do('rit', -120)
        self.assertTrue(await self.until(lambda: (self.f.fil, self.f.mode, self.f.att, self.f.amp, self.f.agc, self.f.switches[0x41], self.f.rit.hex(), self.f.rit_on) == (3, 0, 0x20, 0, 1, 1, '200101', 1)))
        self.assertTrue(await self.until(lambda: r.state['width'] == 22)); await do('front', 'amp2'); await do('rit', False); await do('rit', 99999)
        self.assertTrue(await self.until(lambda: (self.f.att, self.f.amp, self.f.rit_on) == (0, 2, 0))); await asyncio.sleep(.3); self.assertEqual(r.state['rit'], -120)

    async def test_radio_settings_are_checked_and_fixed(self):
        self.f.cfg.update({66: 2, 78: 2, 74: 0}); ws = await self.join(); await self.st.take(); r = self.st.radio
        self.assertTrue(await self.until(lambda: [r.state.get(k) for k in civ.SETUP] == [0, 2, 0, 0, 2, 0, 0], 8))
        self.assertEqual((self.f.cfg[66], self.f.cfg[78]), (2, 2)); await ws.send_json({'a': 'setfix'})            # vasta käyttäjän luvalla
        self.assertTrue(await self.until(lambda: (self.f.cfg[66], self.f.cfg[78], r.state['c_mod'], r.state['c_send']) == (3, 0, 3, 0)))
        writes = [m for _, m in self.f.log if m[:2] == b'\x1a\x05' and len(m) == 5]; self.assertEqual([m.hex() for m in writes], ['1a05006603', '1a05007800'])
        self.assertEqual(civ.setup_fix({k: v for k, (_, v) in civ.SETUP.items()} | {'c_mod': 4}), []); self.assertEqual(civ.setup_fix({}), [])     # MIC,USB kelpaa; tuntematonta ei korjata

    async def test_callsign_from_page(self):
        ws = await self.join(); calls = lambda: [x['call'] for x in self.seen if isinstance(x, dict) and x.get('k') == 'call']
        with mock.patch.object(settings, 'PATH', tempfile.mktemp()), mock.patch.dict(settings.S):
            await ws.send_json({'a': 'call', 'v': 'oh0xyz'}); self.assertTrue(await self.until(lambda: calls() == ['OH0XYZ'])); self.assertEqual(settings.load(settings.PATH)['callsign'], 'OH0XYZ')
            await ws.send_json({'a': 'call', 'v': 'x\nserial_port = /x'}); await asyncio.sleep(.2); self.assertEqual((len(calls()), settings.S['callsign']), (1, 'OH0XYZ'))

    async def test_cw_reader(self):
        self.f.mode = 3; self.st.capture.cmd = sim.play_from(sim.morse('CQ DE OH6LBK K', 25)); ws = await self.join(); await self.st.take()
        text = lambda: typed(x['t'] for x in self.seen if isinstance(x, dict) and x.get('k') == 'rd')
        await asyncio.sleep(3); self.assertEqual(text(), ''); self.assertIsNone(self.st.reading.reader)          # kukaan ei ole pyytänyt
        await ws.send_json({'a': 'read', 'v': True}); self.assertTrue(await self.until(lambda: 'DE OH6LBK K' in text(), 25), text())
        await ws.send_json({'a': 'mode', 'v': 'USB'}); self.assertTrue(await self.until(lambda: self.st.radio.state.get('mode') != 'CW')); await asyncio.sleep(.1); self.assertIsNone(self.st.reading.reader)

    async def test_cw_message(self):
        self.f.mode = 3; ws = await self.join(); await self.st.take(); r = self.st.radio
        self.assertTrue(await self.until(lambda: r.state.get('mode') == 'CW' and r.state.get('wpm'), 6))
        async def do(a, v=0, **x): await ws.send_json({'a': a, 'v': v, **x})
        async def holds():
            while True: await do('mhold'); await asyncio.sleep(.2)
        await do('cwset', 2, t='tu ä! 73\n'); self.assertTrue(await self.until(lambda: self.st.msgs.cw[2] == 'TU Ä 73'))
        self.assertEqual(extras.Messages(self.st.msgs.home).cw[2], 'TU Ä 73')
        h = asyncio.create_task(holds()); await do('msg', 2)
        self.assertTrue(await self.until(lambda: self.f.text == 'TU ^AA 73', 6)); self.assertTrue(await self.until(lambda: not self.f.tx and not self.st.msg_task, 4))
        self.assertTrue(await self.until(lambda: any(isinstance(x, dict) and x.get('k') == 'msg' and x['n'] is None for x in self.seen))); self.f.text = ''
        await do('cwset', 3, t='CQ ' * 20); await do('msg', 3); self.assertTrue(await self.until(lambda: len(self.f.text) > 3)); await do('msgstop')
        self.assertTrue(await self.until(lambda: not self.f.tx, .6)); await asyncio.sleep(.6); self.assertFalse(self.f.tx); self.assertIsNone(self.st.msg_task)
        await do('msg', 3); self.assertTrue(await self.until(lambda: self.f.tx)); h.cancel()              # vahvistus loppuu
        self.assertTrue(await self.until(lambda: not self.f.tx, 1.8)); await asyncio.sleep(.5); self.assertFalse(self.f.tx)

    async def test_answer_in_pieces(self):
        class R: pass
        r = R(); r.content = asyncio.StreamReader(); r.content.feed_data(b'[1, '); job = asyncio.create_task(extras.whole(r, 100)); await asyncio.sleep(.05)
        r.content.feed_data(b'2]'); r.content.feed_eof(); self.assertEqual(await job, b'[1, 2]')
        r.content = asyncio.StreamReader(); r.content.feed_data(b'x' * 50); self.assertEqual(len(await extras.whole(r, 20)), 20)

    async def test_cw_typed(self):
        self.f.mode = 3; ws = await self.join(); await self.st.take(); r = self.st.radio
        self.assertTrue(await self.until(lambda: r.state.get('mode') == 'CW' and r.state.get('wpm'), 6))
        async def do(a, v=0, **x): await ws.send_json({'a': a, 'v': v, **x})
        async def holds():
            while True: await do('mhold'); await asyncio.sleep(.2)
        acks = lambda: ''.join(x['t'] for x in self.seen if isinstance(x, dict) and x.get('k') == 'cw')
        await do('type', 'TU', n=0); await asyncio.sleep(.3); self.assertFalse(self.f.tx); self.assertIsNone(self.st.msg_task)     # pelkkä kirjoittaminen ei lähetä
        h = asyncio.create_task(holds()); await do('type', 'tu ä!', n=0, go=True); self.assertTrue(await self.until(lambda: acks() == 'TU Ä', 6), acks())
        await asyncio.sleep(1); self.assertTrue(self.f.tx); await do('type', 'KX', n=4); await do('type', 'K', n=4)          # jatkoa kesken lähetyksen ja yksi pois
        self.assertTrue(await self.until(lambda: self.f.text.startswith('TU ^AAK'), 4), self.f.text)
        self.assertTrue(await self.until(lambda: not self.f.tx and not self.st.msg_task, 5)); self.assertEqual(acks().replace('X', ''), 'TU ÄK'); self.f.text = ''
        ends = lambda: [x['done'] for x in self.seen if isinstance(x, dict) and x.get('k') == 'msg' and x['n'] is None]; await self.until(lambda: ends(), 2); self.assertEqual(ends(), [True])
        c = next(iter(self.st.clients.values())); await do('type', 'CQ ' * 20, n=0, go=True); self.assertTrue(await self.until(lambda: c.typed_n > 3 and self.f.tx))
        k = c.typed_n; await do('type', ('CQ ' * 20)[k - 2:20], n=k - 2); await asyncio.sleep(.15); self.assertEqual('CQ ' * 6 + 'CQ', (acks()[5 + ('X' in acks()):] + c.typed)[:20])      # myöhässä ollut sivu ei kahdenna merkkejä
        await do('msgstop'); self.assertTrue(await self.until(lambda: not self.f.tx, .6)); await asyncio.sleep(.6); self.assertEqual(ends(), [True, False]); self.assertFalse(self.f.tx); self.assertIsNone(self.st.msg_task)
        await do('type', 'CQ ' * 20, n=0, go=True); self.assertTrue(await self.until(lambda: self.f.tx)); h.cancel()      # vahvistus loppuu
        self.assertTrue(await self.until(lambda: not self.f.tx, 1.8)); await asyncio.sleep(.5); self.assertFalse(self.f.tx)

    async def test_voice_message(self):
        ws = await self.join(); await self.st.take(); r = self.st.radio; self.assertTrue(await self.until(lambda: r.state.get('mode') == 'LSB'))
        t = audio.tone(0, 48000 * 3, hz=900, level=.5); self.assertFalse(self.st.msgs.set_voice(0, [t[:9600]])); self.assertTrue(self.st.msgs.set_voice(0, [t]))
        async def do(a, v=0): await ws.send_json({'a': a, 'v': v})
        async def holds():
            while True: await do('mhold'); await asyncio.sleep(.2)
        async with self.s.get(self.url + '/puhe/1.wav') as x: self.assertEqual((await x.read())[:4], b'RIFF')
        async with ClientSession() as s:
            for p in ('/puhe/1.wav', '/loki.adi'):
                async with s.get(self.url + p) as x: self.assertEqual(x.status, 403)
        h = asyncio.create_task(holds()); await do('msg', 0); self.assertTrue(await self.until(lambda: self.f.tx, 1)); await asyncio.sleep(2); self.assertTrue(self.f.tx)
        self.assertTrue(await self.until(lambda: not self.f.tx, 3)); y = np.fromfile(self.wav, np.int16).astype(float); self.assertGreater(len(y), 48000 * 2.5)
        self.assertAlmostEqual(np.abs(np.fft.rfft(y)).argmax() * 48000 / len(y), 900, delta=5); self.assertLessEqual(np.abs(y).max(), .3 * 32768)
        await asyncio.sleep(.2); await do('msg', 0); self.assertTrue(await self.until(lambda: self.f.tx, 1)); h.cancel(); self.assertTrue(await self.until(lambda: not self.f.tx, 1.8))
        await asyncio.sleep(.3); h = asyncio.create_task(holds()); await do('msg', 0); self.assertTrue(await self.until(lambda: self.f.tx, 1)); h.cancel(); await ws.close(); self.assertTrue(await self.until(lambda: not self.f.tx, .8))

    async def test_mic_trial(self):
        ws = await self.join(); await self.st.take(); r = self.st.radio; self.assertTrue(await self.until(lambda: r.state.get('mode') == 'LSB')); c = next(iter(self.st.clients.values()))
        async def do(v, **x): await ws.send_json({'a': 'trial', 'v': v, **x})
        got = lambda: [x for x in self.seen if isinstance(x, dict) and x.get('k') == 'trial']; url = self.url + '/kokeilu.wav?g=0&b=0&h=1&c='
        await do(True); await asyncio.sleep(.2); self.assertFalse(c.trying)                # ei ääniyhteyttä
        pc = RTCPeerConnection(); mic = audio.RadioTrack(); pc.addTrack(mic)
        async def talk():
            n = 0
            while True: mic.push(audio.tone(n, hz=700, level=.05 if n // 24000 % 2 else .0005)); n += 960; await asyncio.sleep(.02)
        t = asyncio.create_task(talk()); await pc.setLocalDescription(await pc.createOffer()); await ws.send_json({'a': 'rtc', 'sdp': pc.localDescription.sdp})
        self.assertTrue(await self.until(lambda: any(isinstance(x, dict) and x.get('k') == 'rtc' for x in self.seen), 15))
        await pc.setRemoteDescription(RTCSessionDescription(next(x['sdp'] for x in self.seen if isinstance(x, dict) and x.get('k') == 'rtc'), 'answer'))
        await do(True); self.assertTrue(await self.until(lambda: len(c.tried) > 130, 15)); self.assertFalse(self.f.tx); await do(False, g=0, b=12, h=0)
        self.assertTrue(await self.until(got, 8)); self.assertEqual(got()[0]['why'], ''); new = got()[0]['new']; self.assertIn(new['g'], (9, 12)); self.assertEqual(new['b'], 6)
        async with self.s.get(url + c.id) as x: self.assertEqual(x.status, 200); self.assertGreater(len(await x.read()), 16000 * 4)
        async with self.s.get(url + 'muu') as x: self.assertEqual(x.status, 404)
        async with self.s.get(url.replace('g=0', 'g=99') + c.id) as x: self.assertEqual(x.status, 404)
        async with ClientSession() as s:
            async with s.get(url + c.id) as x: self.assertEqual(x.status, 403)
        self.assertFalse(self.f.tx); self.assertFalse(os.path.exists(self.wav))             # radioon ei mennyt mitään
        await do(True); self.assertTrue(await self.until(lambda: len(c.tried) > 5)); await ws.send_json({'a': 'ptt', 'v': True}); self.assertTrue(await self.until(lambda: self.f.tx, 2)); n = len(c.tried); await asyncio.sleep(.2)
        self.assertLessEqual(len(c.tried), n + 1); await ws.send_json({'a': 'ptt', 'v': False}); self.assertTrue(await self.until(lambda: not self.f.tx, 2))      # PTT menee edelle
        await do(False, drop=True); self.assertTrue(await self.until(lambda: not c.tried)); self.assertEqual(len(got()), 1); t.cancel(); await pc.close()

    async def test_log(self):
        ws = await self.join(); await ws.send_json({'a': 'qso', 'call': 'OH1AA'}); self.assertTrue(await self.until(lambda: any(isinstance(x, dict) and x.get('k') == 'err' for x in self.seen)))
        await self.st.take(); self.assertTrue(await self.until(lambda: self.st.radio.state.get('mode') and self.st.radio.state.get('freq')))
        for c in ('oh1aa', 'eikutsu', 'SM/OH2BB'): await ws.send_json({'a': 'qso', 'call': c, 'sent': '59', 'got': '57', 'note': 'Äijä <EOR>'})
        self.assertTrue(await self.until(lambda: len(self.st.log.rows) == 2)); await ws.send_json({'a': 'worked', 'v': 'oh1aa'})
        self.assertTrue(await self.until(lambda: any(isinstance(x, dict) and x.get('k') == 'worked' and x['n'] == 1 for x in self.seen)))
        async with self.s.get(self.url + '/loki.adi') as x: t = await x.text()
        self.assertIn('<CALL:5>OH1AA', t); self.assertIn('<BAND:3>80m<MODE:3>SSB<SUBMODE:3>LSB', t); self.assertIn('<COMMENT:10>?ij? <EOR>', t)
        await ws.send_json({'a': 'qsodel', 'v': 1}); self.assertTrue(await self.until(lambda: len(self.st.log.rows) == 1)); self.assertEqual([x['call'] for x in extras.Log(self.st.msgs.home).rows], ['SM/OH2BB'])

    async def test_dx(self):
        n = []
        async def csv(req): n.append(1); return web.Response(text='A^14195.0^dl1abc^cq^1417 2026-12-30^^E^EU^20M^Germany^1\nroskaa\nB^144174.0^T77RN^x^1417 2026-12-30^^^EU^2M^San Marino^2\nC^14196.0^DL1ABC^uusi^1416 2026-12-30^^^EU^20M^Germany^1\n')
        app = web.Application(); app.router.add_get('/x', csv); run = web.AppRunner(app); await run.setup(); site = web.TCPSite(run, '127.0.0.1', 0); await site.start()
        self.st.spots.url = 'http://127.0.0.1:%d/x' % site._server.sockets[0].getsockname()[1]
        ws = await self.join(); await asyncio.sleep(1.2); self.assertEqual(n, [])                       # ei haeta, jos kukaan ei katso
        await ws.send_json({'a': 'dx', 'v': True}); self.assertTrue(await self.until(lambda: any(isinstance(x, dict) and x.get('k') == 'dx' for x in self.seen)))
        self.assertEqual(self.st.spots.list, [{'f': 14195000, 'c': 'DL1ABC', 't': '1417', 'n': 'cq', 'l': 'Germany'}]); await run.cleanup()

    async def test_quiet_microphone(self):
        import types
        x = (np.sin(np.arange(960) * .1) * 300).astype(np.int16)
        for gain, low, high in ((1.0, 290, 301), (20.0, 5500, 6001), (32.0, 9000, 9601)):
            c = types.SimpleNamespace(raw=0.0, cut=0, loud=0, amp=audio.Limiter(gain, .9), bright=audio.Bright(), tint=np.zeros(2)); y = [self.st.speech(c, x) for _ in range(5)][-1]
            self.assertTrue(low <= np.max(np.abs(y)) <= high, np.max(np.abs(y))); self.assertAlmostEqual(c.raw, 300 / 32768, 3)
        c = types.SimpleNamespace(raw=0.0, cut=0, loud=0, amp=audio.Limiter(32.0, .9), bright=audio.Bright(), tint=np.zeros(2)); y = [self.st.speech(c, (x * 60).astype(np.int16)) for _ in range(5)][-1]
        self.assertLessEqual(np.max(np.abs(y.astype(int))), .9 * 32768)

    async def test_new_version(self):
        u = self.st.updates; tag = lambda *a: [{'tag_name': x} for x in a]
        self.assertEqual([u.newest(tag(*x)) for x in ((), ('v0.9.1',), ('v' + VERSION,), ('v0.9.2', 'v0.10', 'roska'), ('v1.0 <b>',))], [None, None, None, '0.10', None])
        for f in ('README.md', 'README.en.md'):
            with open(os.path.join(os.path.dirname(__file__), '..', f), encoding='utf-8') as x: t = x.read(); self.assertIn(' ' + VERSION + '.**', t); self.assertEqual(t.count('/releases/download/'), t.count('/releases/download/v' + VERSION + '/lbkremote-'))
        apk = lambda t, *names, **k: {'tag_name': t, 'assets': [{'name': x, 'browser_download_url': 'https://paha.example/x'} for x in names], **k}
        got = lambda *r: (u.newest_app(r) or {}).get('u', '').replace(u.FILES, '')
        self.assertEqual(got(apk('v0.9.7', 'lbkremote-1.10.apk'), apk('v0.9.6', 'lbkremote-1.9.apk', 'lue.txt')), '/v0.9.7/lbkremote-1.10.apk')
        self.assertEqual(got(apk('v0.9.6', 'lbkremote-1.2.apk'), apk('v0.9.5', 'lbkremote-1.2.apk')), '/v0.9.6/lbkremote-1.2.apk')
        self.assertEqual([got(), got({'tag_name': 'v1.0'}), got(apk('v1.0', 'muu-9.9.apk', 'lbkremote-9.apk/../x')), got(apk('v1/..', 'lbkremote-9.9.apk')), got(apk('v2.0', 'lbkremote-9.9.apk', draft=True))], [''] * 5)
        n = []
        async def rel(req): n.append(1); return web.json_response([apk('v9.1', 'lbkremote-1.3.apk'), *tag('v9.0')])
        app = web.Application(); app.router.add_get('/r', rel); run = web.AppRunner(app); await run.setup(); site = web.TCPSite(run, '127.0.0.1', 0); await site.start()
        u.url = 'http://127.0.0.1:%d/r' % site._server.sockets[0].getsockname()[1]; ver = lambda new: any(x == {'k': 'ver', 'v': VERSION, 'new': new, 'app': new and {'v': '1.3', 'u': u.FILES + '/v9.1/lbkremote-1.3.apk'}, 'pi': extras.PI, 'can': False, 'back': None} for x in self.seen if isinstance(x, dict))
        await self.join(); self.assertTrue(await self.until(lambda: ver(None))); await asyncio.sleep(.7); self.assertEqual(n, []); u.on = True
        self.assertTrue(await self.until(lambda: ver('9.1'))); await asyncio.sleep(1.2); self.assertEqual(n, [1]); await run.cleanup()

    async def test_saving_sends_less(self):
        size = lambda e: sum(len(b) for i in range(50) for b in e.encode(self.frame(i))[0])
        def frame(i):
            import av, fractions
            f = av.AudioFrame.from_ndarray(np.random.default_rng(i).integers(-9000, 9000, 960, np.int16).reshape(1, -1), format='s16', layout='mono'); f.sample_rate, f.pts, f.time_base = 48000, i * 960, fractions.Fraction(1, 48000); return f
        self.frame = frame; low, full = size(audio.LowOpus()), size(audio.OpusEncoder()); self.assertLessEqual(low, 60 * 50); self.assertGreater(full, 2 * low)
        ws = await self.join(); await ws.send_json({'a': 'save', 'v': True}); await self.st.take(); await self.until(lambda: any(isinstance(x, bytes) for x in self.seen)); self.seen.clear()
        await asyncio.sleep(2); self.assertLessEqual(sum(isinstance(x, bytes) for x in self.seen), 7)


class Tools(Page):
    def last(self, k): return next((x for x in reversed(self.seen) if isinstance(x, dict) and x.get('k') == k), {})

    async def ready(self):
        ws = await self.join(); await self.st.take(); self.assertTrue(await self.until(lambda: self.st.radio.state.get('freq') and self.st.radio.state.get('mode') and 's' in self.st.radio.state, 8)); return ws


class Scans(Tools):
    async def test_scan_finds_right_frequency_and_continues(self):
        on = [True]; self.f.voice = (3726000, -1, lambda: on[0]); ws = await self.ready(); go = {'a': 'scan', 'v': True, 'lo': 3722000, 'hi': 3735000, 'step': 1000}
        await ws.send_json({**go, 'step': 1}); self.assertTrue(await self.until(lambda: self.last('err'))); self.assertIsNone(self.st.scan.task)
        await ws.send_json(go); self.assertTrue(await self.until(lambda: self.last('scan').get('hold'), 16)); self.assertEqual((self.f.freq, self.f.span), (3726000, 25000))
        await asyncio.sleep(4); self.assertEqual((self.f.freq, self.last('scan')['hold']), (3726000, True))         # asema puhuu yhä
        on[0] = False; self.assertTrue(await self.until(lambda: not self.last('scan')['hold'], 11)); on[0] = True      # hiljeni: jatketaan
        self.assertTrue(await self.until(lambda: self.last('scan').get('hold'), 9)); await ws.send_json({'a': 'skip'}); await asyncio.sleep(5); self.assertEqual((self.last('scan')['hold'], self.last('scan')['on']), (False, True))     # ohitettuun ei palata
        await ws.send_json({'a': 'ptt', 'v': True}); self.assertTrue(await self.until(lambda: self.f.tx)); f0 = self.f.freq; self.assertIsNone(self.st.scan.task); self.assertFalse(self.last('scan')['on'])
        await ws.send_json(go); await asyncio.sleep(.5); self.assertEqual(self.f.freq, f0); self.assertIsNone(self.st.scan.task)       # ei lähetyksen aikana
        await ws.send_json({'a': 'ptt', 'v': False}); self.assertTrue(await self.until(lambda: not self.f.tx)); self.assertTrue(await self.until(lambda: self.f.span == 100000))

    async def test_scan_passes_crackle(self):
        self.f.crackle = lambda: True; self.f.voice = (14266000, 1, lambda: True); self.f.freq, self.f.mode = 14120000, 1; self.f.center = 1
        ws = await self.ready(); await ws.send_json({'a': 'scan', 'v': True, 'lo': 14101000, 'hi': 14350000, 'step': 1000})
        self.assertTrue(await self.until(lambda: self.last('scan').get('hold'), 30)); self.assertEqual(self.f.freq, 14266000)     # rutina ei pysäyttänyt, asema pysäytti

    def test_place_in_spectrum(self):
        rng = np.random.default_rng(3)
        def frames(dial, side, f0, up=26, n=20, noise=0, tone=0, hump=0):
            hz = dial - 25000 + (np.arange(475) + .5) * 50000 / 475; out = []
            for _ in range(n):
                y = rng.integers(14, 27, 475).astype(float); a = (hz - f0) * side
                y += np.where((a > 200) & (a < 2700), up * (1 - a / 4500) * rng.uniform(0, 1.6, 475), 0) + np.where(rng.random(475) < noise, rng.integers(30, 90, 475), 0)
                y += np.where(abs(hz - dial - 3000) < 120, tone, 0) + np.where(abs(hz - dial - 8000) < 5000, hump, 0)
                out.append((dial - 25000, dial + 25000, np.clip(y, 0, 160).astype(np.uint8).tobytes(), 0))
            return out
        for side in (1, -1):
            for f0 in (14250000, 14255500, 14266000, 14244300):
                for noise in (0, .15): v = scan.voices(frames(14255000, side, f0, noise=noise), side); self.assertEqual(len(v), 1, (side, f0, noise, v)); self.assertLessEqual(abs(v[0][0] - f0), 500 if noise else 300 if f0 % 1000 else 0, (side, f0, noise, v))
            wrong = sum(bool(scan.voices(frames(14255000, side, 0, noise=k), side)) for k in (0, .1, .3, .6) for _ in range(25)); self.assertLessEqual(wrong, 5)     # kovassa rutinassa muutama sadasta
            self.assertEqual(scan.voices(frames(14255000, side, 0, tone=60), side), []); self.assertEqual(scan.voices(frames(14255000, side, 0, hump=30), side), [])      # kantoaalto, leveä häiriö
        self.assertEqual(scan.voices(frames(14080000, 1, 14074000), 1), []); self.assertIsNone(scan.voices([], 1)); self.assertIsNone(scan.find(frames(14265000, 1, 14266000, n=2), 'USB', 14265000))

    async def test_spectrum_is_where_radio_says(self):
        # radio ilmoittaa keskikohdaksi suodattimen keskikohdan: sitä ei saa siirtää toista kertaa (todettu oikealla radiolla)
        ws = await self.ready(); self.f.span = 50000; pics = lambda: [struct.unpack('<BII', x[:9])[1:] for x in self.seen if isinstance(x, bytes)][-1:]
        self.assertTrue(await self.until(lambda: pics() == [(3699000 - 51500, 3699000 + 48500)], 8)); await ws.send_json({'a': 'mode', 'v': 'CW'}); self.assertTrue(await self.until(lambda: pics() == [(3649000, 3749000)]))

    def test_real_radio_pictures(self):
        d = np.load(pathlib.Path(__file__).with_name('oikea40m.npz')); got = []
        for lo, y in zip(d['lo'], d['y']):
            fr = [(int(lo), int(lo) + 50000, x.tobytes(), 0) for x in y]; got.append([x[0] for x in scan.voices(fr, -1)])
            for n in range(4): self.assertTrue(7066000 not in got[0] or 7066000 in [x[0] for x in scan.voices([(int(d['lo'][0]), int(d['lo'][0]) + 50000, x.tobytes(), 0) for x in d['y'][0][n:n + 7]], -1)], n)
        self.assertIn(7066000, got[0]); self.assertIn(7066000, got[1]); self.assertIn(7153000, got[2]); self.assertEqual(got[3], [])       # viimeisessä on tyhjää bandia
        a = [(int(d['lo'][1]), int(d['lo'][1]) + 50000, x.tobytes(), 0) for x in d['y'][1]]; self.assertTrue(scan.busy(a, 'LSB', 7066000)); self.assertFalse(scan.busy(a, 'LSB', 7045000))

    async def test_scan_takes_usual_sideband(self):
        self.f.mode, self.f.freq, self.f.voice = 1, 7010000, (7066000, -1, lambda: time.time() % 1.2 < .6); ws = await self.ready(); await ws.send_json({'a': 'scan', 'v': True, 'lo': 7040000, 'hi': 7079000, 'step': 1000})
        self.assertTrue(await self.until(lambda: self.last('scan').get('hold'), 12)); self.assertEqual((self.f.freq, self.f.mode), (7066000, 0)); await asyncio.sleep(6); self.assertTrue(self.last('scan')['hold'])      # puheen tauot eivät katkaise


class Scans2(Tools):
    async def test_scan_ends_with_tuning_and_last_page(self):
        self.f.s_at = lambda f: 40; ws = await self.ready(); go = {'a': 'scan', 'v': True, 'lo': 3500000, 'hi': 3800000, 'step': 1000}; d = self.st.msgs.home / 'selaus'; d.mkdir(parents=True)
        await ws.send_json(go); self.assertTrue(await self.until(lambda: self.f.freq != 3699000, 8)); await ws.send_json({'a': 'freq', 'v': 7100000}); await asyncio.sleep(1); self.assertEqual(self.f.freq, 7100000); self.assertEqual(np.load(next(d.iterdir()))['y'].shape[1], 475)
        await ws.send_json(go); self.assertTrue(await self.until(lambda: self.st.scan.task)); await ws.close(); self.assertTrue(await self.until(lambda: not self.st.scan.task, 3)); self.assertFalse(self.f.tx)

    async def test_scan_steps_on_fm(self):
        self.f.mode, self.f.freq = 5, 29500000; self.f.s_at = lambda f: 90 if f == 29600000 else 0; ws = await self.ready(); await ws.send_json({'a': 'scan', 'v': True, 'lo': 29510000, 'hi': 29690000, 'step': 10000})
        self.assertTrue(await self.until(lambda: self.last('scan').get('hold'), 12)); self.assertEqual(self.f.freq, 29600000)

    async def test_scan_memories(self):
        self.f.mem = {1: (145500000, 5, b'A'), 4: (29600000, 5, b'B'), 7: (51510000, 5, b'C')}; self.f.s_at = lambda f: 0; ws = await self.ready()
        await ws.send_json({'a': 'scan', 'v': True, 'mem': True}); self.assertTrue(await self.until(lambda: 'muistit' in self.last('err').get('t', '')))
        await ws.send_json({'a': 'mems'}); self.assertTrue(await self.until(lambda: len(self.st.radio.mem) == 99, 8)); await ws.send_json({'a': 'scan', 'v': True, 'mem': True})
        for f in (29600000, 51510000, 145500000): self.assertTrue(await self.until(lambda: self.f.freq == f, 6))
        self.f.s_at = lambda f: 90 if f == 29600000 else 0; self.assertTrue(await self.until(lambda: self.last('scan').get('hold'), 8)); self.assertEqual(self.f.freq, 29600000)

    async def test_scan_memories_stays_on_voice(self):
        on = [True]; self.f.mem = {1: (7050000, 0, b'A'), 2: (7066000, 0, b'B'), 3: (7090000, 0, b'C')}; self.f.s_at = lambda f: 90; self.f.voice = (7066000, -1, lambda: on[0]); self.f.crackle = lambda: True
        ws = await self.ready(); await ws.send_json({'a': 'mems'}); self.assertTrue(await self.until(lambda: len(self.st.radio.mem) == 99, 8)); await ws.send_json({'a': 'scan', 'v': True, 'mem': True})
        self.assertTrue(await self.until(lambda: self.last('scan').get('hold'), 12)); self.assertEqual(self.f.freq, 7066000); await asyncio.sleep(8); self.assertEqual((self.f.freq, self.last('scan')['hold']), (7066000, True))     # jää heti ensimmäisellä kerralla, rutinasta välittämättä
        on[0] = False; self.assertTrue(await self.until(lambda: self.f.freq != 7066000, 25)); await asyncio.sleep(3); self.assertFalse(self.last('scan')['hold'])


class More(Tools):
    async def test_cw_station_is_tuned_in(self):
        ws = await self.ready(); self.assertEqual(civ.decode(b'\x14\x09\x01\x28'), {'pitch': 600}); here, side = 7030000, [1]
        async def tone(pitch, fresh=False, wait=3.0):
            await asyncio.sleep(.1); hz = 600 + side[0] * (self.f.freq - here); return hz if 200 < hz < 1200 else None
        self.st._tone = tone; done = lambda t: self.until(lambda: self.last('err').get('t') == t)
        async def go(start, mode, text='Asema on kohdallaan'):
            await ws.send_json({'a': 'mode', 'v': mode}); await ws.send_json({'a': 'freq', 'v': start}); self.assertTrue(await self.until(lambda: self.f.freq == start and self.st.radio.state.get('mode') == mode and self.st.radio.state.get('freq') == start))
            self.seen.clear(); await ws.send_json({'a': 'zero'}); self.assertTrue(await done(text)); return self.f.freq
        for s, mode in ((1, 'CW'), (-1, 'CW-R'), (-1, 'CW'), (1, 'CW')):        # myös radio, jossa CW:n sivunauha on vaihdettu: toinen painallus korjaa
            side[0] = s
            if (s, mode) == (-1, 'CW'): await go(here + 250, mode, 'Taajuus siirretty, asema ei enää kuulu')
            for start in (here + 250, here - 180): self.assertAlmostEqual(await go(start, mode), here, delta=12)
        self.assertEqual(await go(here + 5000, 'CW', 'CW-asemaa ei kuulu'), here + 5000)

    async def test_fm_speech_level(self):
        ws = await self.ready(); pb = self.st.playback; loud = lambda: max(int(np.abs(x.astype(int)).max()) for x in pb.q)
        with mock.patch.object(settings, 'PATH', tempfile.mktemp()), mock.patch.dict(settings.S, fm_level='50'):
            def level():
                pb.p, pb.t0, old = object(), time.monotonic() - 9, pb.p; pb.q.clear()
                for n in range(8): pb.mic(audio.tone(n * 960, hz=700, level=.9))
                pb.p = old; return loud() / 32768
            self.assertAlmostEqual(level(), .3, delta=.01); await ws.send_json({'a': 'mode', 'v': 'FM'}); self.assertTrue(await self.until(lambda: self.st.radio.state.get('mode') == 'FM'))
            self.assertAlmostEqual(level(), .15, delta=.01); await ws.send_json({'a': 'fmlevel', 'v': 5}); await ws.send_json({'a': 'fmlevel', 'v': 20})
            self.assertTrue(await self.until(lambda: self.last('fml').get('v') == 20)); self.assertAlmostEqual(level(), .06, delta=.01)
            self.assertTrue(await self.until(lambda: os.path.exists(settings.PATH) and settings.load(settings.PATH)['fm_level'] == '20')); pb.q.clear()

    async def test_recording(self):
        import av
        def sound(data):
            with av.open(io.BytesIO(data)) as f: return f.streams.audio[0].rate, np.concatenate([x.to_ndarray().ravel() for x in f.decode(audio=0)])
        ws = await self.join(); await ws.send_json({'a': 'keep', 'v': True}); self.assertTrue(await self.until(lambda: self.last('err'))); self.assertFalse(self.last('tape')['on']); await self.st.take()
        self.assertTrue(await self.until(lambda: len(self.st.capture.past) > 100 and self.st.radio.state.get('mode'), 9)); await ws.send_json({'a': 'keep', 'v': True})
        self.assertTrue(await self.until(lambda: self.last('tape').get('on'))); self.assertGreaterEqual(self.last('tape')['s'], 2); self.assertEqual(self.st.keeps.state()['l'], [])
        first = self.st.keeps.tape; await ws.send_json({'a': 'keep', 'v': True}); await asyncio.sleep(1.5); self.assertIs(self.st.keeps.tape, first)
        await ws.send_json({'a': 'keep', 'v': False}); self.assertTrue(await self.until(lambda: self.last('keeps').get('l'))); self.assertTrue(await self.until(lambda: self.last('kept'))); self.assertFalse(self.last('tape')['on'])
        k = self.last('keeps')['l'][0]; self.assertEqual((k['hz'], k['mode'], k['x']), (3699000, 'LSB', 'mp3')); self.assertGreaterEqual(k['s'], 3); self.assertAlmostEqual(k['s'], self.last('kept')['s'], delta=1); u = self.url + '/nauha/%d.mp3' % k['id']
        async with self.s.get(u) as x: d = await x.read(); self.assertEqual(x.headers['Content-Type'], 'audio/mpeg')
        async with self.s.get(u, headers={'Range': 'bytes=100-199'}) as x: self.assertEqual((x.status, len(await x.read())), (206, 100))
        async with self.s.get(u + '?lataa') as x: self.assertIn('-3699kHz-LSB.mp3', x.headers['Content-Disposition'])
        async with ClientSession() as s:
            async with s.get(u) as x: self.assertEqual(x.status, 403)
        rate, y = sound(d); y = y.astype(float); self.assertEqual(rate, 16000); self.assertAlmostEqual(len(y) / 16000, first.n * .02, delta=.2); y = y[4000:-4000]
        self.assertAlmostEqual(np.abs(np.fft.rfft(y)).argmax() * 16000 / len(y), 440, delta=2); self.assertAlmostEqual(np.sqrt(2 * np.mean(y * y)) * (1 if np.abs(y).max() > 2 else 32768), 8000, delta=500)
        await ws.send_json({'a': 'keepdel', 'v': k['id']}); self.assertTrue(await self.until(lambda: self.last('keeps')['l'] == []))
        # enimmäispituus lopettaa itse, ja radion vapautus tallentaa kesken olevan
        with mock.patch.object(extras.Tape, 'MAX_S', 4): await ws.send_json({'a': 'keep', 'v': True}); self.assertTrue(await self.until(lambda: self.last('kept').get('why') == 'pituus', 8))
        await ws.send_json({'a': 'keep', 'v': True}); self.assertTrue(await self.until(lambda: self.st.keeps.tape)); await ws.close(); await asyncio.sleep(.3); self.assertTrue(self.st.keeps.tape)
        await self.st.give(); self.assertIsNone(self.st.keeps.tape); self.assertEqual((len(self.st.keeps.files()), len(self.st.capture.past)), (2, 0))

    async def test_recording_limits(self):
        k, one = self.st.keeps, [np.zeros(960, np.int16)] * 60
        for _ in range(25): self.assertTrue(k.start(one, 7100000, '')); self.assertEqual(k.stop(), 1)
        self.assertEqual(len(k.files()), 25); self.assertTrue(k.start(one[:20], 7100000, 'USB')); self.assertEqual(k.stop(), 0); self.assertEqual(len(k.files()), 25)
        (k.dir / '1700000000_7100000_LSB.wav').write_bytes(audio.wav(np.zeros(32000, np.int16), 16000)); x = k.state()['l'][0]; self.assertEqual((x['s'], x['x']), (2, 'wav'))
        with mock.patch.object(extras.Tape, 'SPARE', 1 << 60): self.assertFalse(k.start(one, 7100000, ''))
        # tunnin keskustelu: koko ja laskenta pysyvät pieninä
        with mock.patch.object(extras.Tape, '_run', lambda self: None): t = extras.Tape(k.dir / 'x', []); noise = np.random.default_rng(1).integers(-9000, 9000, 960).astype(np.int16); [t.add(noise) for _ in range(50 * 7300)]
        self.assertEqual((t.seconds, t.over), (7200, 'pituus'))
        at = time.process_time(); self.assertTrue(k.start([noise] * 3000, 7100000, 'LSB')); p = k.tape.path; self.assertEqual(k.stop(), 60); self.assertAlmostEqual(p.stat().st_size, 240000, delta=4000); self.assertLess(time.process_time() - at, 6)

    async def test_log_backup_and_known_station(self):
        g = self.st.log; g.add('OH2BB', 3700000, 'LSB'); g.add('SM/OH2BB/P', 14200000, 'USB'); ws = await self.join(); self.assertTrue(await self.until(lambda: self.last('log').get('new') == 2))
        async with self.s.head(self.url + '/loki.adi') as x: self.assertEqual(g.state()['new'], 2)
        async with self.s.get(self.url + '/loki.adi') as x: await x.read()
        self.assertTrue(await self.until(lambda: self.last('log').get('new') == 0)); g.remove(2); g.add('OH3CC', 7100000, 'CW')
        self.assertEqual([extras.Log(self.st.msgs.home).state()['new'], g.rows[-1]['id']], [1, 3])
        await ws.send_json({'a': 'worked', 'v': 'oh2bb/m'}); self.assertTrue(await self.until(lambda: self.last('worked').get('b') == ['80m'])); self.assertEqual((self.last('worked')['n'], self.last('worked')['l'][0]['call']), (1, 'OH2BB'))


class Closing(unittest.IsolatedAsyncioTestCase):
    async def test_closes_even_when_told_twice(self):
        port = 18000 + os.getpid() % 2000
        p = await asyncio.create_subprocess_exec(sys.executable, '-m', 'tests.sim', str(port), stderr=asyncio.subprocess.DEVNULL)
        async with ClientSession() as s:
            for _ in range(100):
                try:
                    async with s.post('http://127.0.0.1:%d/login' % port, json={'pin': '123456'}) as r: cookie = r.cookies['lbk'].value; break
                except OSError: await asyncio.sleep(.1)
            ws = await s.ws_connect('http://127.0.0.1:%d/ws' % port, headers={'Cookie': 'lbk=' + cookie}); await ws.send_json({'a': 'take'})
            async with asyncio.timeout(8):
                while '"link":true' not in str((await ws.receive()).data): pass
            p.terminate(); await asyncio.sleep(.05)
            if p.returncode is None: p.terminate()
            await asyncio.wait_for(p.wait(), 8)


class OwnNet(Page):
    def test_only_private_addresses(self):
        for a in ('10.147.17.20', '192.168.191.5', '172.22.0.9', '100.64.1.2', 'fd80:56c2:e21c::1'): self.assertEqual(ownnet.address(' %s ' % a), a)
        for a in ('', '0.0.0.0', '::', '127.0.0.1', '::1', '8.8.8.8', '2a00:1450::1', '224.0.0.1', '169.254.1.1', 'kissa', '10.0.0.0/8'): self.assertIsNone(ownnet.address(a), a)
        self.assertEqual((ownnet.url('10.1.1.1', 8443), ownnet.url('fd80::1', 8443)), ('https://10.1.1.1:8443', 'https://[fd80::1]:8443'))

    async def test_page_over_own_network(self):
        home, target = pathlib.Path(tempfile.mkdtemp()), int(self.url.rsplit(':', 1)[1])
        with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
        S = {'listen': '10.147.17.20', 'listen_port': str(port), 'cert': '', 'cert_key': ''}
        t = asyncio.create_task(ownnet.run(S, home, target, .1)); await asyncio.sleep(1); self.assertFalse(t.done())      # verkko ei ole ylhäällä: yritetään yhä
        t.cancel()
        self.assertIsNone(await asyncio.wait_for(ownnet.run({**S, 'listen': '8.8.8.8'}, home, target), 1)); self.assertIsNone(await asyncio.wait_for(ownnet.run({**S, 'listen': ''}, home, target), 1))
        with mock.patch.object(ownnet, 'address', lambda a: '127.0.0.1'):
            t = asyncio.create_task(ownnet.run(S, home, target, .1)); u = 'https://127.0.0.1:%d' % port
            async def up():
                try:
                    async with self.s.get(u + '/me', ssl=False) as r: return await r.json()
                except OSError: return None
            for _ in range(60):
                if (got := await up()): break
                await asyncio.sleep(.1)
            self.assertEqual(got, {'set': True, 'in': True}); key = home / 'oma-127.0.0.1.key'; self.assertEqual(oct(os.stat(key).st_mode & 0o777), '0o600')
            ctx = ssl.create_default_context(cafile=str(home / 'oma-127.0.0.1.crt'))         # varmenne kelpaa, kun se on hyväksytty
            async with ClientSession() as new:
                async with new.post(u + '/login', json={'pin': '123456'}, headers={'Origin': u}, ssl=ctx) as r: self.assertEqual(r.status, 200); self.assertIn('Secure', r.headers['Set-Cookie'])
                async with new.post(u + '/login', json={'pin': '123456'}, headers={'Origin': 'https://paha.example'}, ssl=ctx) as r: self.assertEqual(r.status, 403)
            ws = await self.s.ws_connect(u + '/ws', ssl=ctx, headers={'Origin': u}); self.assertEqual(json.loads((await ws.receive()).data)['k'], 'hi')
            await ws.send_json({'a': 'take'}); await self.until(lambda: self.st.radio and self.st.radio.state['link']); await ws.send_json({'a': 'ptt', 'v': True}); await ws.close()
            self.assertTrue(await self.until(lambda: not self.st.clients)); self.assertFalse(self.f.tx)
            t.cancel(); await asyncio.gather(t, return_exceptions=True)
            with self.assertRaises(OSError): await asyncio.open_connection('127.0.0.1', port)


if __name__ == '__main__': unittest.main()
