# LBKREMOTE

*[In English](README.en.md)*

> **Testiversio 0.9.4.** Ohjelmaa on kokeiltu vasta yhdellä IC-7300:lla, eikä asennusta ole vielä kokeiltu tyhjällä
> Raspberryllä. Kokeile ensin pienellä teholla ja keinokuormalla, radion vieressä.
> Kerro vioista kohdassa [Issues](https://github.com/oh6lbk/lbkremote/issues). Älä laita sinne osoitettasi tai PIN-koodiasi.

Icom IC-7300:n etäohjaus puhelimen tai tietokoneen selaimella. Radio on USB-kaapelilla kiinni Raspberry Pissä,
ja puhelin avaa siltä sivun. Puhelimeen ei asenneta mitään.

- Kuuntelu ja puhe (PTT), 1750 Hz:n avausääni FM:llä
- CW yhdellä tai kahdella napilla; merkit lähettää radion oma avain
- CW-lukija kirjoittaa kuullun sähkötyksen tekstinä
- SPLIT: kuuntelu ja lähetys eri taajuuksilla
- Spektri ja vesiputous, myös 3D
- Taajuus, lähetelajit, bandit, muistit, teho, MIC GAIN, NR, NB, COMP, SQL, viritin, radio päälle ja pois
- Suodatin, esivahvistin ja vaimennin, notch, AGC, RIT ja kohinanpoisto kuunteluun
- CW- ja puheviestit yhdellä painalluksella
- DX-lista ja kutsut spektrissä, yhteysloki ja ADIF-tiedosto
- Säästötila hitaaseen verkkoon; suomi ja englanti; kaksi ulkoasua
- Bluetooth-mikrofonin PTT-painike: *Säädöt* → *Bluetooth-PTT* (Android, uusi Chrome). Kokeiltu Inrico B01:llä; Zello pitää sulkea ensin
- Taustamelun ja tuulen vaimennus puheesta

## Vastuu

Lähettäminen vaatii radioamatööriluvan, ja sinä vastaat lähetyksistäsi. **Ohjelma ei estä valitsemasta taajuutta,
jolla sinulla ei ole lupaa lähettää.** Kokeile ensin pienellä teholla ja keinokuormalla. Ohjelmalla ei ole takuuta.
Lähetys päättyy itsestään, jos yhteys katkeaa (1 s), SWR ylittää 4 tai lähetys kestää yli 3 minuuttia, mutta
varmista silti, että saat radion sammutettua muullakin tavalla.

## Tarvitset

- Icom IC-7300 (muita malleja ei ole kokeiltu) ja USB-kaapelin
- Raspberry Pi 4 tai uudemman ja siihen Raspberry Pi OS:n (Debian 13)
- [Tailscale](https://tailscale.com/download)-tunnuksen: Tailscale Raspberryyn ja puhelimeen samalla tunnuksella

## Radion asetukset

Radiossa MENU → SET → Connectors:

| Asetus | Arvo |
|---|---|
| CI-V USB Port | Unlink from [REMOTE] |
| CI-V USB Baud Rate | 115200 |
| CI-V Address | 94h |
| USB SEND ja USB Keying (CW, RTTY) | OFF |
| ACC/USB Output Select | AF |
| DATA OFF MOD | USB |

**USB SEND ja USB Keying pitää olla OFF**, muuten radio voi alkaa lähettää, kun kaapeli kytketään tai Raspberry käynnistyy.

## Asennus

1. Asenna [Tailscale](https://tailscale.com/download) Raspberryyn ja puhelimeen ja kirjaudu molemmissa samalla tunnuksella.
2. Aja Raspberryn komentorivillä tavallisena käyttäjänä:

```sh
sudo apt install -y git
git clone https://github.com/oh6lbk/lbkremote.git ~/lbkremote-lataus
cd ~/lbkremote-lataus
sh asennus/asenna.sh
```

Ensimmäisellä kerralla Tailscale voi näyttää linkin, josta https-osoite pitää sallia. Avaa se ja aja viimeinen komento uudelleen.

Asennus näyttää lopuksi osoitteen, joka on muotoa `https://raspberryn-nimi.verkkosi.ts.net:8443`.
Avaa se puhelimella ja **valitse PIN heti**: ensimmäinen avaaja valitsee sen. Paina sitten *Ota radio käyttöön*
ja *Kuuntele* ja salli mikrofoni. Sopiva MIC GAIN on noin 50–60; ALC ei saa mennä yli.

Ohjelma ei päivity itsestään, mutta kertoo uudesta versiosta välilehdellä *Säädöt* (pois: `update_check = no`). Päivitys: `cd ~/lbkremote-lataus && git pull && sh asennus/asenna.sh`. Asetukset ja PIN säilyvät.

## Turvallisuus

- Sivu näkyy vain oman Tailscale-verkkosi laitteille. Älä avaa sitä koko internetiin (Tailscale Funnel tai reitittimen porttiohjaus).
- Älä anna osoitetta, PIN-koodia tai Tailscale-tunnusta muille.
- Jos unohdat PIN-koodin: `rm ~/.config/lbkremote/config.json && sudo systemctl restart lbkremote`, ja valitse uusi.

## Asetukset ja viat

Kutsumerkin, sarjaportin, äänikortin ja CI-V-osoitteen voi vaihtaa tiedostossa `~/.config/lbkremote/asetukset.ini`.

- *Radio ei vastaa*: tarkista kaapeli ja CI-V-asetukset. Muu radio-ohjelma ei saa käyttää samaa porttia.
- *Ääni on hiljainen*: nosta **Säädöt → RX-ääni** yli sadan tai suurenna radion asetusta ACC/USB AF Output Level.
- *Ääni ei kuulu*: `XDG_RUNTIME_DIR=/run/user/$(id -u) pw-cli ls Node | grep alsa_` näyttää äänikortit.
- *Loki*: `journalctl -u lbkremote -n 50`

Radio vapautuu, kun kukaan ei ole ollut yhteydessä 3 minuuttiin.

## Viestit, DX ja loki

- Viestin napautus **lähettää heti**. Se loppuu uudella napautuksella, PTT:stä tai avaimesta ja sekunnissa, jos yhteys katkeaa.
- DX-lista haetaan [HamQTH.comista](https://www.hamqth.com) vain, kun *DX näkyviin* on päällä. Kutsuasi tai taajuuttasi ei lähetetä sinne.
- Loki, viestit ja nauhoitukset ovat vain omassa Raspberryssäsi kansiossa `~/.config/lbkremote`.

## Kehittäjälle

`lbk/civ.py` radion komennot, `radio.py` ohjaus ja lähetyksen suojat, `audio.py` ääni, `server.py` sivu ja kirjautuminen, `web/` ulkoasu.
Testit simuloidulla radiolla: `sh tests/aja.sh` ja `for f in tests/*_test.js; do node $f; done`. Sivun kokeilu ilman radiota: `python3 -m tests.sim`, osoite <http://localhost:8721>.

## Lisenssi

[MIT](LICENSE). Tehty Claude-tekoälyn avulla. Ohjelma ei ole Icomin tuote eikä Icomin hyväksymä.
