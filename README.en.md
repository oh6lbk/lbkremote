# LBKREMOTE – Icom IC-7300 remote control for Raspberry Pi

*[Suomeksi](README.md)*

### 📱 [Download the Android app](https://github.com/oh6lbk/lbkremote/releases/download/v0.9.8/lbkremote-1.2.apk) · 💻 [Install on the Raspberry Pi](#installing)

> **Test version 0.9.8.** The program has been tried with only one IC-7300, and the installation has not yet been tried
> on a clean Raspberry Pi. Start with low power and a dummy load, next to the radio.
> Report problems in [Issues](https://github.com/oh6lbk/lbkremote/issues). Never post your address or PIN there.

Remote control of the Icom IC-7300 with the web browser of a phone or computer. The radio is connected by USB to a
Raspberry Pi, and the phone opens a page from it. Nothing needs to be installed on the phone; there is also an
optional [Android app](#android-app).

- Listening and voice (PTT), 1750 Hz tone in FM
- CW in three ways: iambic (mode A), bug or straight key; the radio's own keyer sends the characters
- CW reader shows received Morse code as text (experimental)
- SPLIT: listen and transmit on different frequencies
- Spectrum and waterfall, also in 3D
- Frequency, modes, bands, memories, power, MIC GAIN, NR, NB, COMP, SQL, tuner, radio on and off
- Filter, preamp and attenuator, notch, AGC, RIT and noise reduction for listening
- CW and voice messages with one tap
- DX list with calls on the spectrum, contact log and ADIF file
- Scanning: the radio goes through the band or the memories, finds speech in the spectrum and stays to listen (*Tune* → *Scan the band*)
- Keeping the last 30 seconds of what you heard (*● 30 s* below the spectrum; play it on the *Log* tab)
- CW practice: the key and sidetone work, but nothing is transmitted
- Data saver for slow networks; Finnish and English; two looks
- PTT button of a Bluetooth microphone: *Set* → *Bluetooth PTT* (Android, recent Chrome). Tried with the Inrico B01; close Zello first
- Background noise and wind reduction for speech

The user interface is in English or Finnish: *Set → Suomeksi / Säädöt → In English*.

A tap on a message **transmits at once**; tap again, press PTT or the key to stop it. The DX list comes from [HamQTH.com](https://www.hamqth.com) and is loaded only while *Show DX* is on. The log, messages and recordings stay on your own Raspberry Pi in `~/.config/lbkremote`. Download the log as an ADIF file to keep a copy: the page tells how many contacts are only on the memory card.

## Your responsibility

Transmitting requires an amateur radio licence, and you are responsible for your transmissions. **The program does not
stop you from choosing a frequency you are not allowed to transmit on.** Start with low power and a dummy load.
There is no warranty. Transmission ends by itself if the connection is lost (1 s), SWR exceeds 3 or it lasts over
3 minutes, but make sure you can also switch the radio off in another way.

## You need

- Icom IC-7300 (other models have not been tried) and a USB cable
- Raspberry Pi 4 or newer with Raspberry Pi OS (Debian 13)
- A [Tailscale](https://tailscale.com) account. You can make it during the installation

## Installing

The commands are typed on the command line of the Raspberry Pi. If you have never used one, first make the [memory card and connection](#memory-card-and-connection).

1. **Run this one command.** It installs everything, including Tailscale. When a code or link appears, open it with the phone and log in.

   ```sh
   curl -fsSL https://raw.githubusercontent.com/oh6lbk/lbkremote/main/asennus/aloita.sh | sh
   ```

2. **Phone:** install Tailscale from the app store, log in to the **same account** and turn it on.
3. **Scan the code shown at the end** with the phone's camera, or type the address in the browser. **Choose a PIN at once** (6–12 digits): the first visitor chooses it.
4. **Connect the USB cable of the radio**, switch the radio on and press *Take the radio*. The page tells if something is missing, and [corrects the radio settings](#radio-settings) with your permission.
5. Press *Listen* and allow the microphone. A suitable MIC GAIN is about 50–60; keep ALC in its range.

**To update**, run the same command again. Settings and PIN are kept. The *Set* tab tells when there is a new version (off: `update_check = no`).

The command has not yet been tried with an empty card. Please tell if something does not match.

## Memory card and connection

1. Everything on the card is erased. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/) on a computer. Choose the Raspberry Pi model,
   Raspberry Pi OS (64-bit, Debian 13) and the memory card. In the customisation, set the device name (such as `radio`), a user name, a password
   and the Wi-Fi, and turn SSH on. Write down the user name and password.
2. Put the card in the Raspberry Pi, connect the power and wait a few minutes.
3. Open *PowerShell* on Windows (*Terminal* on a Mac) and type `ssh user@radio.local`, with your own user name and device name.
   Answer `yes` and give the password. It does not show while you type. The installing command goes in this same window.

## Radio settings

The program checks these when you take the radio (or *Set* → *Check the radio settings*) and corrects them when you press *Correct the radio settings*.

| Setting (MENU → SET → Connectors) | Value | Changed by |
|---|---|---|
| CI-V USB Port | Unlink from [REMOTE] | **you, on the radio** |
| CI-V USB Baud Rate | 115200 | **you, on the radio** |
| CI-V Address | 94h (factory setting) | you, if you have changed it |
| USB SEND and USB Keying (CW, RTTY) | OFF | the program |
| ACC/USB Output Select | AF | the program |
| DATA OFF MOD | USB (MIC,USB is fine too) | the program |

While DATA OFF MOD is USB, the radio's own microphone does not work. Change it back on the radio (MIC,ACC) when you operate at the radio.
With MIC,USB both work, but then the radio's own microphone is also open during remote transmissions.
**USB SEND and USB Keying must be OFF**, otherwise the radio may start transmitting when the cable is connected or the Raspberry Pi starts.

## Android app

Optional. It shows the same page as the browser, and in addition:

- listening continues with the screen off
- a volume button of the phone can be the PTT: *Set* → *Volume button*
- the PTT button of a Bluetooth microphone works without Chrome. Works with the Inrico B01; the button of a Dellking microphone has not been made to work

You need Android 8 or newer, and version 0.9.5 or newer of the program on the Raspberry Pi.

1. Open this link on the phone: **[Download the Android app](https://github.com/oh6lbk/lbkremote/releases/download/v0.9.8/lbkremote-1.2.apk)**. Then open the downloaded file (in Chrome: menu → *Downloads*).
2. The phone gives a warning because the app does not come from the Play Store. Allow installing from the browser you used, and remove that permission afterwards if you like.
3. Keep Tailscale on, open LBKREMOTE and type the same address as in the browser.

The app has been tried on only one phone (OnePlus). Try transmitting with low power first.
**When a volume button is the PTT, it transmits at once**, so take care not to press it by accident. The app does not update itself, but the *Set* tab tells about a new version and gives a download link.

## Security

- Only devices in your own Tailscale network can open the page. Do not open it to the whole internet (Tailscale Funnel or router port forwarding).
- Do not give the address, PIN or Tailscale account to others.
- Forgotten PIN: `rm ~/.config/lbkremote/config.json && sudo systemctl restart lbkremote`, then choose a new one.

## Settings and problems

Change the callsign on the page: *Set* → *Callsign*. The serial port, sound card and CI-V address can be changed in `~/.config/lbkremote/asetukset.ini`, but this is seldom needed.

- *Radio ei vastaa* (no answer from the radio): the page tells whether the cable or its speed is wrong. No other program may use the same port.
- *Sound is weak*: raise **Set → RX audio** above 100, or increase ACC/USB AF Output Level on the radio.
- *No sound*: `XDG_RUNTIME_DIR=/run/user/$(id -u) pw-cli ls Node | grep alsa_` lists the sound cards.
- *Log*: `journalctl -u lbkremote -n 50`

The radio is released when nobody has been connected for 3 minutes.

## For developers

`lbk/civ.py` radio commands, `radio.py` control and transmit protection, `audio.py` sound, `server.py` page and login, `web/` the page.
Tests with a simulated radio: `sh tests/aja.sh` and `for f in tests/*_test.js; do node $f; done`. The page without a radio: `python3 -m tests.sim`, <http://localhost:8721>.

## Licence

[MIT](LICENSE). Made with the help of Claude AI. Not a product of Icom and not endorsed by Icom.
