# LBKREMOTE – Icom IC-7300:n etäohjaus Raspberry Pi:llä

*[In English](README.en.md)*

### 📱 [Lataa Android-sovellus](https://github.com/oh6lbk/lbkremote/releases/download/v0.9.8/lbkremote-1.2.apk) · 💻 [Asenna Raspberryyn](#asennus)

> **Testiversio 0.9.8.** Ohjelmaa on kokeiltu vasta yhdellä IC-7300:lla, eikä asennusta ole vielä kokeiltu tyhjällä
> Raspberryllä. Kokeile ensin pienellä teholla ja keinokuormalla, radion vieressä.
> Kerro vioista kohdassa [Issues](https://github.com/oh6lbk/lbkremote/issues). Älä laita sinne osoitettasi tai PIN-koodiasi.

Icom IC-7300:n etäohjaus puhelimen tai tietokoneen selaimella. Radio on USB-kaapelilla kiinni Raspberry Pissä,
ja puhelin avaa siltä sivun. Puhelimeen ei tarvitse asentaa mitään; Androidille on halutessa myös [sovellus](#android-sovellus).

- Kuuntelu ja puhe (PTT), 1750 Hz:n avausääni FM:llä
- CW kolmella tavalla: iambic (A), bug tai käsiavain; merkit lähettää radion oma avain
- CW-lukija kirjoittaa kuullun sähkötyksen tekstinä (kokeilu)
- SPLIT: kuuntelu ja lähetys eri taajuuksilla
- Spektri ja vesiputous, myös 3D
- Taajuus, lähetelajit, bandit, muistit, teho, MIC GAIN, NR, NB, COMP, SQL, viritin, radio päälle ja pois
- Suodatin, esivahvistin ja vaimennin, notch, AGC, RIT ja kohinanpoisto kuunteluun
- CW- ja puheviestit yhdellä painalluksella
- DX-lista ja kutsut spektrissä, yhteysloki ja ADIF-tiedosto
- Selaus: radio käy bandin tai muistit läpi, etsii puheen spektristä ja jää kuuntelemaan (*Viritys* → *Selaa bandia*)
- Kuuntelun viimeisten 30 sekunnin tallennus (*● 30 s* spektrin alla; kuuntelu välilehdellä *Loki*)
- CW-harjoittelu: avain ja sivuääni toimivat, mutta mitään ei lähetetä
- Säästötila hitaaseen verkkoon; suomi ja englanti; kaksi ulkoasua
- Bluetooth-mikrofonin PTT-painike: *Säädöt* → *Bluetooth-PTT* (Android, uusi Chrome). Kokeiltu Inrico B01:llä; Zello pitää sulkea ensin
- Taustamelun ja tuulen vaimennus puheesta

## Vastuu

Lähettäminen vaatii radioamatööriluvan, ja sinä vastaat lähetyksistäsi. **Ohjelma ei estä valitsemasta taajuutta,
jolla sinulla ei ole lupaa lähettää.** Kokeile ensin pienellä teholla ja keinokuormalla. Ohjelmalla ei ole takuuta.
Lähetys päättyy itsestään, jos yhteys katkeaa (1 s), SWR ylittää 3 tai lähetys kestää yli 3 minuuttia, mutta
varmista silti, että saat radion sammutettua muullakin tavalla.

## Tarvitset

- Icom IC-7300 (muita malleja ei ole kokeiltu) ja USB-kaapelin
- Raspberry Pi 4 tai uudemman ja siihen Raspberry Pi OS:n (Debian 13)
- [Tailscale](https://tailscale.com)-tunnuksen. Sen voi tehdä asennuksen aikana

## Asennus

Komennot kirjoitetaan Raspberryn komentoriville. Jos et ole ennen käyttänyt Raspberryä, tee ensin [muistikortti ja yhteys](#muistikortti-ja-yhteys-raspberryyn).

1. **Aja tämä yksi komento.** Se asentaa kaiken, myös Tailscalen. Kun ruutuun tulee koodi tai linkki, avaa se puhelimella ja kirjaudu.

   ```sh
   curl -fsSL https://raw.githubusercontent.com/oh6lbk/lbkremote/main/asennus/aloita.sh | sh
   ```

2. **Puhelin:** asenna Tailscale sovelluskaupasta, kirjaudu **samalla tunnuksella** ja kytke se päälle.
3. **Lue asennuksen lopuksi näkyvä koodi** puhelimen kameralla tai kirjoita osoite selaimeen. **Valitse PIN heti**: ensimmäinen avaaja valitsee sen.
4. **Kytke radion USB-kaapeli** ja virta ja paina sivulla *Ota radio käyttöön*. Sivu kertoo, jos jotain puuttuu, ja [korjaa radion asetukset](#radion-asetukset) luvallasi.
5. Paina *Kuuntele* ja salli mikrofoni. Sopiva MIC GAIN on noin 50–60; ALC ei saa mennä yli.

**Päivitys** on sama komento uudelleen. Asetukset ja PIN säilyvät. Ohjelma kertoo uudesta versiosta välilehdellä *Säädöt* (pois: `update_check = no`).

Asennuskomentoa ei ole vielä kokeiltu tyhjällä kortilla. Kerro, jos jokin kohta ei täsmää.

## Muistikortti ja yhteys Raspberryyn

1. Kortilta häviää kaikki vanha. Asenna tietokoneeseen [Raspberry Pi Imager](https://www.raspberrypi.com/software/). Valitse siinä Raspberryn malli,
   Raspberry Pi OS (64-bit, Debian 13) ja muistikortti. Anna mukautuskohdassa laitteen nimi (esim. `radio`), käyttäjätunnus, salasana
   ja Wi-Fi ja ota SSH käyttöön. Kirjoita tunnus ja salasana muistiin.
2. Laita kortti Raspberryyn, kytke virta ja odota muutama minuutti.
3. Avaa Windowsissa *PowerShell* (Macissa *Pääte*) ja kirjoita `ssh tunnus@radio.local`, omalla tunnuksellasi ja laitteen nimellä.
   Vastaa kysymykseen `yes` ja anna salasana. Se ei näy, kun kirjoitat sitä. Tähän ikkunaan kirjoitetaan myös asennuskomento.

## Radion asetukset

Ohjelma tarkistaa nämä, kun otat radion käyttöön (tai *Säädöt* → *Tarkista radion asetukset*), ja korjaa ne, kun painat *Korjaa radion asetukset*.

| Asetus (MENU → SET → Connectors) | Arvo | Kuka vaihtaa |
|---|---|---|
| CI-V USB Port | Unlink from [REMOTE] | **sinä, radiosta** |
| CI-V USB Baud Rate | 115200 | **sinä, radiosta** |
| CI-V Address | 94h (tehdasasetus) | sinä, jos olet muuttanut sitä |
| USB SEND ja USB Keying (CW, RTTY) | OFF | ohjelma |
| ACC/USB Output Select | AF | ohjelma |
| DATA OFF MOD | USB (myös MIC,USB käy) | ohjelma |

Kun DATA OFF MOD on USB, radion oma mikrofoni ei toimi. Palauta se radion valikosta (MIC,ACC), kun käytät radiota paikan päällä.
Arvolla MIC,USB molemmat toimivat, mutta silloin radion oma mikrofoni on auki myös etälähetyksessä.
**USB SEND ja USB Keying pitää olla OFF**, muuten radio voi alkaa lähettää, kun kaapeli kytketään tai Raspberry käynnistyy.

## Android-sovellus

Vapaaehtoinen. Se näyttää saman sivun kuin selain, ja lisäksi:

- kuuntelu jatkuu, kun näyttö on kiinni
- puhelimen äänenvoimakkuuspainike voi olla PTT: *Säädöt* → *Äänenvoimakkuuspainike*
- Bluetooth-mikrofonin PTT-painike toimii ilman Chromea. Toimii Inrico B01:llä; Dellkingin painiketta ei ole saatu toimimaan

Tarvitset Android 8:n tai uudemman ja Raspberryyn ohjelman version 0.9.5 tai uudemman.

1. Avaa puhelimella tämä linkki: **[Lataa Android-sovellus](https://github.com/oh6lbk/lbkremote/releases/download/v0.9.8/lbkremote-1.2.apk)**. Avaa sitten ladattu tiedosto (Chromessa valikko → *Lataukset*).
2. Puhelin varoittaa, koska sovellus ei tule Play-kaupasta. Salli asennus siitä selaimesta, jolla latasit, ja ota lupa halutessasi pois asennuksen jälkeen.
3. Pidä Tailscale päällä, avaa LBKREMOTE ja kirjoita sama osoite kuin selaimessa.

Sovellusta on kokeiltu vasta yhdellä puhelimella (OnePlus). Kokeile lähetystä ensin pienellä teholla.
**Kun äänenvoimakkuuspainike on PTT, se lähettää heti**, joten varo painamasta sitä vahingossa. Sovellus ei päivity itsestään, mutta uudesta versiosta tulee ilmoitus ja latauslinkki välilehdelle *Säädöt*.

## Turvallisuus

- Sivu näkyy vain oman Tailscale-verkkosi laitteille. Älä avaa sitä koko internetiin (Tailscale Funnel tai reitittimen porttiohjaus).
- Älä anna osoitetta, PIN-koodia tai Tailscale-tunnusta muille.
- Jos unohdat PIN-koodin: `rm ~/.config/lbkremote/config.json && sudo systemctl restart lbkremote`, ja valitse uusi.

## Asetukset ja viat

Kutsumerkin voi vaihtaa sivulla: *Säädöt* → *Kutsumerkki*. Sarjaportin, äänikortin ja CI-V-osoitteen voi vaihtaa tiedostossa `~/.config/lbkremote/asetukset.ini`, mutta yleensä niihin ei tarvitse koskea.

- *Radio ei vastaa*: sivu kertoo, onko vika kaapelissa vai nopeudessa. Muu radio-ohjelma ei saa käyttää samaa porttia.
- *Ääni on hiljainen*: nosta **Säädöt → RX-ääni** yli sadan tai suurenna radion asetusta ACC/USB AF Output Level.
- *Lähetysääni särkyy FM:llä*: laske **Säädöt → FM-puhe** (näkyy FM:llä). FM:llä radio ei hillitse liian voimakasta ääntä.
- *Ääni ei kuulu*: `XDG_RUNTIME_DIR=/run/user/$(id -u) pw-cli ls Node | grep alsa_` näyttää äänikortit.
- *Loki*: `journalctl -u lbkremote -n 50`

Radio vapautuu, kun kukaan ei ole ollut yhteydessä 3 minuuttiin.

## Viestit, DX ja loki

- Viestin napautus **lähettää heti**. Se loppuu uudella napautuksella, PTT:stä tai avaimesta ja sekunnissa, jos yhteys katkeaa.
- DX-lista haetaan [HamQTH.comista](https://www.hamqth.com) vain, kun *DX näkyviin* on päällä. Kutsuasi tai taajuuttasi ei lähetetä sinne.
- Loki, viestit ja nauhoitukset ovat vain omassa Raspberryssäsi kansiossa `~/.config/lbkremote`. Lataa loki ADIF-tiedostona talteen: ohjelma kertoo, montako yhteyttä on vain muistikortilla.

## Kehittäjälle

`lbk/civ.py` radion komennot, `radio.py` ohjaus ja lähetyksen suojat, `audio.py` ääni, `server.py` sivu ja kirjautuminen, `web/` ulkoasu.
Testit simuloidulla radiolla: `sh tests/aja.sh` ja `for f in tests/*_test.js; do node $f; done`. Sivun kokeilu ilman radiota: `python3 -m tests.sim`, osoite <http://localhost:8721>.

## Lisenssi

[MIT](LICENSE). Tehty Claude-tekoälyn avulla. Ohjelma ei ole Icomin tuote eikä Icomin hyväksymä.
