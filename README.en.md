# LBKREMOTE

*[Suomeksi](README.md)*

> **Test version 0.9.5.** The program has been tried with only one IC-7300, and the installation has not yet been tried
> on a clean Raspberry Pi. Start with low power and a dummy load, next to the radio.
> Report problems in [Issues](https://github.com/oh6lbk/lbkremote/issues). Never post your address or PIN there.

Remote control of the Icom IC-7300 with the web browser of a phone or computer. The radio is connected by USB to a
Raspberry Pi, and the phone opens a page from it. Nothing needs to be installed on the phone; there is also an
optional [Android app](#android-app).

- Listening and voice (PTT), 1750 Hz tone in FM
- CW with one or two keys; the radio's own keyer sends the characters
- CW reader shows received Morse code as text (experimental)
- SPLIT: listen and transmit on different frequencies
- Spectrum and waterfall, also in 3D
- Frequency, modes, bands, memories, power, MIC GAIN, NR, NB, COMP, SQL, tuner, radio on and off
- Filter, preamp and attenuator, notch, AGC, RIT and noise reduction for listening
- CW and voice messages with one tap
- DX list with calls on the spectrum, contact log and ADIF file
- Data saver for slow networks; Finnish and English; two looks
- PTT button of a Bluetooth microphone: *Set* → *Bluetooth PTT* (Android, recent Chrome). Tried with the Inrico B01; close Zello first
- Background noise and wind reduction for speech

The user interface is in English or Finnish: *Set → Suomeksi / Säädöt → In English*.

A tap on a message **transmits at once**; tap again, press PTT or the key to stop it. The DX list comes from [HamQTH.com](https://www.hamqth.com) and is loaded only while *Show DX* is on. The log, messages and recordings stay on your own Raspberry Pi in `~/.config/lbkremote`.

## Your responsibility

Transmitting requires an amateur radio licence, and you are responsible for your transmissions. **The program does not
stop you from choosing a frequency you are not allowed to transmit on.** Start with low power and a dummy load.
There is no warranty. Transmission ends by itself if the connection is lost (1 s), SWR exceeds 4 or it lasts over
3 minutes, but make sure you can also switch the radio off in another way.

## You need

- Icom IC-7300 (other models have not been tried) and a USB cable
- Raspberry Pi 4 or newer with Raspberry Pi OS (Debian 13)
- A [Tailscale](https://tailscale.com/download) account, with Tailscale on the Raspberry Pi and the phone

## Radio settings

On the radio, MENU → SET → Connectors:

| Setting | Value |
|---|---|
| CI-V USB Port | Unlink from [REMOTE] |
| CI-V USB Baud Rate | 115200 |
| CI-V Address | 94h |
| USB SEND and USB Keying (CW, RTTY) | OFF |
| ACC/USB Output Select | AF |
| DATA OFF MOD | USB |

**USB SEND and USB Keying must be OFF**, otherwise the radio may start transmitting when the cable is connected or the Raspberry Pi starts.

## Installing

If you have never used a Raspberry Pi, do the steps [For beginners](#for-beginners) first.

1. Install [Tailscale](https://tailscale.com/download) on the Raspberry Pi and the phone, and log in to the same account on both.
2. On the command line of the Raspberry Pi, as a normal user:

```sh
sudo apt install -y git
git clone https://github.com/oh6lbk/lbkremote.git ~/lbkremote-lataus
cd ~/lbkremote-lataus
sh asennus/asenna.sh
```

The first time, Tailscale may show a link for allowing the https address. Open it and run the last command again.

At the end it shows the address, like `https://raspberry-name.your-net.ts.net:8443`. Open it on the phone and
**choose a PIN at once** (6–12 digits): the first visitor chooses it. Then press *Take the radio*
and *Listen*, and allow the microphone. A suitable MIC GAIN is about 50–60; keep ALC in its range.

The program does not update itself, but the *Set* tab tells when there is a new version (off: `update_check = no`). To update: `cd ~/lbkremote-lataus && git pull && sh asennus/asenna.sh`. Settings and PIN are kept.

## For beginners

Take your time, and ask someone who has used a Raspberry Pi for help if needed. These steps have not yet been tried from start to finish
with an empty card, so please tell if something does not match. **Do not connect the radio yet.**

1. **Memory card.** Everything on the card is erased. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/) on a computer. Choose the Raspberry Pi model,
   Raspberry Pi OS (64-bit, Debian 13) and the memory card. In the customisation, set the device name (such as `radio`), a user name, a password
   and the Wi-Fi, and turn SSH on. Write down the user name and password.
2. **Start.** Put the card in the Raspberry Pi, connect the power and wait a few minutes.
3. **Command line.** Open *PowerShell* on Windows (*Terminal* on a Mac) and type `ssh user@radio.local`, with your own user name and device name.
   Answer `yes` and give the password. It does not show while you type. The next commands go in this same window.
4. **Tailscale on the Raspberry Pi.** Run the commands one at a time. The second one shows a link: open it and log in.

   ```sh
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up
   ```

5. **Tailscale on the phone.** Install it from the app store, log in to the same account and turn it on.
6. **Radio.** Make the [radio settings](#radio-settings) first, and only then connect the USB cable.
7. **The program.** Run the commands under [Installing](#installing) one line at a time. At the end you see the address to open on the phone.

## Android app

Optional. It shows the same page as the browser, and in addition:

- listening continues with the screen off
- a volume button of the phone can be the PTT: *Set* → *Volume button*
- the PTT button of a Bluetooth microphone works without Chrome. Works with the Inrico B01; the button of a Dellking microphone has not been made to work

You need Android 8 or newer, and version 0.9.5 or newer of the program on the Raspberry Pi.

1. On the phone, download `lbkremote-1.2.apk` from [Releases](https://github.com/oh6lbk/lbkremote/releases) (under *Assets*) and open it.
2. The phone gives a warning because the app does not come from the Play Store. Allow installing from the browser you used, and remove that permission afterwards if you like.
3. Keep Tailscale on, open LBKREMOTE and type the same address as in the browser.

The app has been tried on only one phone (OnePlus). Try transmitting with low power first.
**When a volume button is the PTT, it transmits at once**, so take care not to press it by accident. The app does not update itself or tell about its own new versions.

## Security

- Only devices in your own Tailscale network can open the page. Do not open it to the whole internet (Tailscale Funnel or router port forwarding).
- Do not give the address, PIN or Tailscale account to others.
- Forgotten PIN: `rm ~/.config/lbkremote/config.json && sudo systemctl restart lbkremote`, then choose a new one.

## Settings and problems

Callsign, serial port, sound card and CI-V address can be changed in `~/.config/lbkremote/asetukset.ini`.

- *Radio ei vastaa* (no answer from the radio): check the cable and the CI-V settings. No other program may use the same port.
- *Sound is weak*: raise **Set → RX audio** above 100, or increase ACC/USB AF Output Level on the radio.
- *No sound*: `XDG_RUNTIME_DIR=/run/user/$(id -u) pw-cli ls Node | grep alsa_` lists the sound cards.
- *Log*: `journalctl -u lbkremote -n 50`

The radio is released when nobody has been connected for 3 minutes.

## For developers

`lbk/civ.py` radio commands, `radio.py` control and transmit protection, `audio.py` sound, `server.py` page and login, `web/` the page.
Tests with a simulated radio: `sh tests/aja.sh` and `for f in tests/*_test.js; do node $f; done`. The page without a radio: `python3 -m tests.sim`, <http://localhost:8721>.

## Licence

[MIT](LICENSE). Made with the help of Claude AI. Not a product of Icom and not endorsed by Icom.
