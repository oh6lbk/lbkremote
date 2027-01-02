# LBKREMOTE – Icom IC-7300 remote control for Raspberry Pi or Windows

*[Suomeksi](README.md) · [Website](https://oh6lbk.github.io/lbkremote/en.html)*

### 📱 [Download the Android app](https://github.com/oh6lbk/lbkremote/releases/download/v0.9.21/lbkremote-1.13.apk) · 💻 [Install on the Raspberry Pi](#installing) · 🪟 [Install on Windows (trial)](#a-windows-computer-instead-of-a-raspberry-pi)

**The app alone is not enough.** First install the program on a Raspberry Pi or Windows computer. Your phone also needs the free Tailscale app, logged in with the same account.

> **Test version 0.9.21.** The program has been tried with only one IC-7300.
> Start with low power and a dummy load, next to the radio.
> Report problems in [Issues](https://github.com/oh6lbk/lbkremote/issues). Never post your address or PIN there.

Remote control of the Icom IC-7300 with the web browser of a phone or computer. The radio is connected by USB to a
Raspberry Pi or a Windows computer, and the phone opens a page from it. The phone only needs Tailscale; there is also an
optional [Android app](#android-app).
On an iPhone or iPad it should work in Safari, but this has not been tested yet. Let us know if you try it!

<img src="kuvat/en-tietokone.jpg" width="760" alt="LBKREMOTE on a computer: display, 3D waterfall and large tuning knob">

<img src="kuvat/en-pysty.jpg" width="250" alt="Phone upright: spectrum, tuning knob, bands and PTT"> <img src="kuvat/en-cw.jpg" width="250" alt="CW keys and CW reader on a phone"> <img src="kuvat/en-cw-kirjoitus.jpg" width="250" alt="Sending CW by typing: large keyboard and CW reader">

<img src="kuvat/en-karvalakki.jpg" width="250" alt="Simple view: large frequency, large buttons and a large PTT"> <img src="kuvat/en-karvalakki-vaaka.jpg" width="500" alt="Simple view with the phone on its side">

<img src="kuvat/en-vaaka.jpg" width="760" alt="Phone on its side: PTT on the left, display in the middle, tuning knob on the right">

- A view that resembles the front panel of the radio, for computers, tablets and phones, upright and sideways. The earlier view can still be chosen (*Set* → *Program*)
- **Simple view:** large buttons only, for example for low vision or in the car. Change the view with the *View* or *Menu* button; the same menu turns the radio on and off. The radio's memories are behind the *Mem* button, 1750 Hz is shown in FM, and *Split* is in the menu
- Listening and voice (PTT), 1750 Hz tone in FM
- CW in three ways: iambic (mode A), bug or straight key; the radio's own keyer sends the characters
- CW reader shows received Morse code as text (experimental), in a small or large window. The AUTO button tunes to the CW station you hear
- **Microphone test:** speak for 6 seconds, hear yourself and get suggested settings. Nothing is transmitted (*Set* → *Microphone* → *Test the microphone*)
- Touch the frequency display to type a new frequency
- CW can also be sent by typing: large on-screen keyboard, or a computer keyboard; the text goes out at once or live, letter by letter
- SPLIT: listen and transmit on different frequencies
- Spectrum and waterfall, also in 3D
- Frequency, modes, bands, memories, power, MIC GAIN, NR, NB, COMP, SQL, tuner, radio on and off
- Filter, preamp and attenuator, notch, AGC, RIT and noise reduction for listening
- CW and voice messages with one tap
- DX list with calls on the spectrum, contact log and ADIF file
- Scanning: the radio goes through the band or the memories, finds speech in the spectrum and stays to listen (*Tune* → *Scan the band*)
- Recording what you hear, up to 2 hours at a time (*● REC* below the spectrum). The previous 30 seconds are included. Play and download (MP3, about 14 MB per hour) on the *Log* tab; recordings are kept until you delete them
- Shutting down and restarting the Raspberry Pi from the page (*Set* → *Program*)
- CW practice: the key and sidetone work, but nothing is transmitted
- Data saver for slow networks; Finnish and English; two looks
- PTT button of a Bluetooth microphone: *Set* → *Microphone* → *Bluetooth PTT* (Android, recent Chrome). Tried with the Inrico B01; close Zello first
- PTT lock: one tap starts transmitting and another stops it (*Set* → *Microphone*)
- Background noise and wind reduction for speech
- If the transmitted signal disturbs the USB link, the program reopens the link at once and the transmission goes on. If the link does not return in about a second, the transmission ends and the power is halved before the next one
- A beep tells that the transmission has ended, and two beeps warn 20 seconds before the three-minute limit. The beeps are not transmitted, and you can turn them off: *Set* → *Microphone* → *Transmit beep*

The user interface is in English or Finnish: *Set → Program → Suomeksi / Säädöt → Ohjelma → In English*.

A tap on a message **transmits at once**; tap again, press PTT or the key to stop it. The DX list comes from [HamQTH.com](https://www.hamqth.com) and is loaded only while *Show DX* is on. The log, messages and recordings stay on your own Raspberry Pi in `~/.config/lbkremote`. Download the log as an ADIF file to keep a copy: the page tells how many contacts are only on the memory card.

## Your responsibility

Transmitting requires an amateur radio licence, and you are responsible for your transmissions. **The program does not
stop you from choosing a frequency you are not allowed to transmit on.** Start with low power and a dummy load.
There is no warranty. Transmission ends by itself if the connection is lost (1 s), SWR exceeds 3 or it lasts over
3 minutes, but make sure you can also switch the radio off in another way.

## You need

- Icom IC-7300 (other models have not been tried) and a USB cable
- Raspberry Pi 4 or newer (a 3 B has worked too) with Raspberry Pi OS (Debian 13), or a [Linux computer](#a-linux-computer-instead-of-a-raspberry-pi) (untested), or a [Windows computer](#a-windows-computer-instead-of-a-raspberry-pi) (trial version)
- A [Tailscale](https://tailscale.com) account. You can make it during the installation

## Installing

You can do the whole installation without earlier experience. Allow about an hour. The parts are:
**A** memory card, **B** connection to the Raspberry Pi, **C** program and Tailscale, **D** phone and radio.
If your Raspberry Pi is already running and you know how to open its command line, start from C.

### A. Memory card

You need a card of at least 8 GB (16 or 32 is better) and a computer with a card reader. **Everything on the card is erased.**

1. Install the newest [Raspberry Pi Imager](https://www.raspberrypi.com/software/) on the computer. The version must start with 2; the old 1.8 does not always write the settings correctly.
2. Put the card in the reader. If Windows offers to format it or asks which app to use, press *Cancel*.
3. Open Imager and go through the steps. *Next* takes you forward.

   | On the screen | Choose or type |
   |---|---|
   | Device | your Raspberry Pi model |
   | OS | Raspberry Pi OS (64-bit). For an 8 GB card: *Raspberry Pi OS (other)* → *Raspberry Pi OS Lite (64-bit)* |
   | Storage | the memory card. **Check the size.** If unsure, take the card out: the right line disappears from the list |
   | Hostname | a name for the device, such as `radio` |
   | Localisation | your city and keyboard |
   | Username and Password | your own user name (such as `pi`) and password. **Write them on paper** |
   | Wi-Fi: SSID and Password | the name and password of your home network. *Hidden SSID* usually stays off |
   | Enable SSH | **on**, and *Use password authentication* |
   | Raspberry Pi Connect | off |

4. Press *Write* and wait until the card has been written and verified. **If the program asks you to type the name of the drive, press *Cancel***: you have probably chosen the computer's own disk.
5. Put the card in the Raspberry Pi, connect the power and wait five minutes. Keep the USB cable of the radio disconnected for now.

The Android app (`.apk`) is not needed on the card and cannot be opened on a computer. It is only for the phone.

### B. Connection to the Raspberry Pi

1. On Windows: press the Windows key, type `powershell` and open *Windows PowerShell*. On a Mac: open *Terminal*. The computer must be in the same home network.
2. Type this and press Enter. Use your own user name and device name:

   ```sh
   ssh pi@radio.local
   ```

3. Answer `yes` and type the password. **It does not show on the screen**, but it is received.
4. When the line starts with, for example, `pi@radio`, you are on the command line of the Raspberry Pi.

If the name is not found, wait a few more minutes. If that does not help, the name or password of the Wi-Fi is probably wrong: make the card again or connect the Raspberry Pi to the router with a network cable.

### C. Program and Tailscale

Tailscale is a free service that connects your phone and Raspberry Pi securely wherever you are. **The same command installs it on the Raspberry Pi.** You do not need to change anything in your router.

1. Copy this to the same window (in PowerShell the right mouse button pastes) and press Enter:

   ```sh
   curl -fsSL https://raw.githubusercontent.com/oh6lbk/lbkremote/main/asennus/aloita.sh | sh
   ```

2. When a square code and a link `https://login.tailscale.com/…` appear, scan the code with the phone's camera or open the link in a browser.
3. Log in with your Google, Microsoft or Apple account. If you have no Tailscale account, this creates one. Press *Connect*. **Remember which account you used.**
4. The installation continues by itself. If another link appears and asks you to allow *HTTPS* or *Serve*, open it too and accept.
5. At the end the screen shows **DONE**, the address of the page and its square code.
6. Recommended: open <https://console.tailscale.com/admin/machines>, press `…` at the end of the Raspberry Pi's line and choose *Disable Key Expiry*. Otherwise its login expires about every six months and the remote connection stops until you log in again.

Do not show the codes, links or address to others.

### D. Phone and radio

1. Install **Tailscale** on the phone from the app store, log in to the **same account** as in part C, allow the VPN connection and turn it on. It must be on whenever you use the radio.
2. Scan the code shown at the end of the installation with the phone's camera, or type the address in the browser, including `:8443` at the end. **Choose a PIN at once** (6–12 digits): the first visitor chooses it.
3. **Connect the USB cable of the radio**, switch the radio on and press *Take the radio*. The page tells if something is missing, and [corrects the radio settings](#radio-settings) with your permission.
4. Press *Listen* and allow the microphone. A suitable MIC GAIN is about 50–60; keep ALC in its range.

If the page does not open, first check that Tailscale is on in the phone and uses the same account as the Raspberry Pi.

### Updating and power cuts

**To update** when there is a new version, press *Set* → *Program* → *Update*. The program fetches it from GitHub, tries it and restarts. If the new version does not start, the old one comes back by itself. Settings and PIN are kept. The button is in version 0.9.21 and later. Older versions are updated with the command in part C, which also always works. To turn off the notice about new versions: `update_check = no`.

The Raspberry Pi and the program start by themselves when the power returns. Before unplugging, press *Set* → *Program* → *Shut down the Raspberry Pi*, type `SHUTDOWN` and wait until the green light no longer blinks. A sudden power cut can sometimes damage the memory card.

The installation has been tried with an empty card (Raspberry Pi 4, 64 GB). Please tell in [Issues](https://github.com/oh6lbk/lbkremote/issues) if something does not match.

### A Windows computer instead of a Raspberry Pi

> **Trial version.** Tried with one Windows 11 computer and an IC-7300. Start with low power and a dummy load, and tell how it went in [Issues](https://github.com/oh6lbk/lbkremote/issues).

The radio is connected to the computer, and you can use it on the same computer, a phone or another computer. You need 64-bit Windows 10 or 11. Parts A–C are not needed.

1. To use the radio from elsewhere, first install [Tailscale](https://tailscale.com/download) on the computer and log in. Install it on the phone with the same account too.
2. Press the Windows key, type `powershell` and open *Windows PowerShell*. Copy this, paste it with the right mouse button and press Enter:

   ```powershell
   irm https://raw.githubusercontent.com/oh6lbk/lbkremote/main/windows/asenna.ps1 | iex
   ```

3. Connect the USB cable of the radio and start **LBKREMOTE** from the desktop icon. The page opens in the browser. **Choose a PIN right away** and take the radio into use.
4. The address for the phone is shown at the end of the installation. Continue from [D](#d-phone-and-radio).

- **Keep the black window of the program open.** Closing it releases the radio and ends remote use. The computer does not go to sleep by itself while the program runs, but do not close the lid of a laptop.
- The program does not start by itself when the computer starts.
- **If the received sound is distorted**, press *Set* → *Listening* → *Correct the level*. Windows often amplifies the sound of the radio too much.
- **Do not choose the radio (*USB Audio CODEC*) as the default speaker in Windows.** Otherwise the sounds of the computer can be heard in your transmission.
- If the radio is not found, install the Icom USB driver from Icom's website and close other radio programs.
- To update, run the same command again. Close the program first. From version 0.9.21 on, the button *Set* → *Program* → *Update* is enough. Settings and PIN are kept.
- To remove, delete the folder `LBKREMOTE` in your user folder and the desktop icon. Your own data is in `.config\lbkremote`. If you use Tailscale: `tailscale serve --https=8443 off`.

### A Linux computer instead of a Raspberry Pi

> **This has not been tried on a real computer and radio.** Start with low power and a dummy load, and tell how it went in [Issues](https://github.com/oh6lbk/lbkremote/issues).

The radio can also be connected to a Linux computer. It needs Debian 13, Ubuntu 26.04 or newer. Ubuntu 24.04 and Linux Mint 22 are too old; the installation says so and changes nothing.

Skip A and B, open a terminal on the computer and continue from C. Also note:

- Install as the same user that uses the computer. Do not put `sudo` in front of the command.
- **Choose the computer's own speakers as the sound output**, not *USB Audio CODEC*. Otherwise sounds of the computer go to the radio and may be transmitted.
- Turn off automatic suspend in the power settings, or the remote connection is lost.
- The page cannot shut down or restart the computer.
- If the radio is not found, the braille program `brltty` may hold the port: `sudo apt remove brltty`. Keep it if you use a braille display.

### Your own network instead of Tailscale (ZeroTier)

> For experienced users. One user has reported that this works in ZeroTier with both the browser and the app. For the app, the address needed a Let's Encrypt certificate. Tell how it went in [Issues](https://github.com/oh6lbk/lbkremote/issues).

If your devices are already in ZeroTier, WireGuard or another private network, Tailscale is not needed. Join the Raspberry Pi to your network first and run this instead of the command in C. Put **the address of the Raspberry Pi in that network** at the end:

```sh
curl -fsSL https://raw.githubusercontent.com/oh6lbk/lbkremote/main/asennus/aloita.sh | sh -s -- 10.147.17.20
```

- Then open `https://10.147.17.20:8443` with your own address. The microphone needs https, so the program makes a certificate itself and **the browser warns about it**. Accept the warning only in your own network.
- The warning goes away when you install the certificate `~/.config/lbkremote/oma-….crt` on your device, or set your own with `cert` and `cert_key` in the settings file.
- **The Android app, and probably the iPhone too,** do not accept a self-made certificate. They need a name of your own and a publicly trusted certificate (e.g. Let's Encrypt). Chrome on Android gets you started.
- Choose the PIN at once: the first one to open the page chooses it. Everybody in the same network sees the login page.
- A public address is refused. Change or remove the address in `~/.config/lbkremote/asetukset.ini` (`listen`), then run `sudo systemctl restart lbkremote`.

## Radio settings

The program checks these when you take the radio (or *Set* → *Radio* → *Check the radio settings*) and corrects them when you press *Correct the radio settings*.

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

**Turn on the radio's own time limit:** MENU → SET → Function → *Time-Out Timer (CI-V)* → *3 min*. It is off by default.
A strong transmitted signal can break the USB link to the radio, and then no program can stop the transmission. The program stops it as soon as the link returns, and warns you.
If this happens, reduce the power, tune the antenna and put a ferrite ring on both ends of the USB cable. Moving the antenna and its feed line away from the radio and the Raspberry Pi helps too: on 80 metres our breaks ended when the antenna was further away, and also when the Raspberry Pi was in a metal case.

## Android app

Optional. It shows the same page as the browser, and in addition:

- listening continues with the screen off
- a volume button of the phone can be the PTT: *Set* → *Program* → *Volume button*
- the PTT button of a Bluetooth microphone works without Chrome. Works with the Inrico B01; the button of a Dellking microphone has not been made to work
- **Map** (in the simple view) opens Google Maps while the radio keeps playing. The back button of the phone brings the radio back to the front. The button is also shown in the browser of the phone, but listening in the background is more reliable in the app. Drive safely
- **a wired microphone** in the headphone socket, or in the charging port with an adapter, including its PTT: plug it in and press *Mic* in the simple view (or *Set* → *Microphone* → *Wired PTT*). If the microphone only gives a short pulse, the program notices it: the first pulse starts transmitting and the next one stops it. **Check on the screen that the transmission has ended.** Tried with one microphone in the headphone socket; the PTT works only while LBKREMOTE is visible
- during a phone call the radio is muted and transmitting is blocked (not yet tried with a real call)

You need Android 8 or newer, and version 0.9.5 or newer of the program on the Raspberry Pi. The map button, wired microphone and call detection need version 0.9.18 and app 1.9.
If you have more than one radio, or both a Raspberry Pi and a computer, app 1.12 remembers their addresses: *Menu* → *Add another radio*, and after that *Go to*. The view and settings stay the same.

1. Open this link on the phone: **[Download the Android app](https://github.com/oh6lbk/lbkremote/releases/download/v0.9.21/lbkremote-1.13.apk)**. Then open the downloaded file (in Chrome: menu → *Downloads*).
2. The phone gives a warning because the app does not come from the Play Store. Allow installing from the browser you used, and remove that permission afterwards if you like.
3. Keep Tailscale on, open LBKREMOTE and type the same address as in the browser.

The app has been tried on only one phone (OnePlus). Try transmitting with low power first.
**When a volume button is the PTT, it transmits at once**, so take care not to press it by accident. The app does not update itself, but the *Set* tab tells about a new version and gives a download link.

## Security

- Only devices in your own Tailscale network can open the page. Do not open it to the whole internet (Tailscale Funnel or router port forwarding).
- Do not give the address, PIN or Tailscale account to others.
- Forgotten PIN: `rm ~/.config/lbkremote/config.json && sudo systemctl restart lbkremote`, then choose a new one.

## Settings and problems

**[User guide: what the controls do and how to fix the sound](https://oh6lbk.github.io/lbkremote/en-ohje.html)**

Change the callsign on the page: *Set* → *Program* → *Callsign*. The serial port, sound card and CI-V address can be changed in `~/.config/lbkremote/asetukset.ini`, but this is seldom needed.

- *Radio ei vastaa* (no answer from the radio): the page tells whether the cable or its speed is wrong. No other program may use the same port.
- *Sound is weak*: raise **Set → Receive → RX audio** above 100, or increase ACC/USB AF Output Level on the radio.
- *No sound*: `XDG_RUNTIME_DIR=/run/user/$(id -u) pw-cli ls Node | grep alsa_` lists the sound cards.
- *Log*: `journalctl -u lbkremote -n 50`

The radio is released when nobody has been connected for 3 minutes.

## For developers

`lbk/civ.py` radio commands, `radio.py` control and transmit protection, `audio.py` sound, `server.py` page and login, `web/` the page.
Tests with a simulated radio: `sh tests/aja.sh` and `for f in tests/*_test.js; do node $f; done`. The page without a radio: `python3 -m tests.sim`, <http://localhost:8721>.

## Licence

[MIT](LICENSE). Made with the help of Claude AI. Not a product of Icom and not endorsed by Icom.
