# LBKREMOTE – Icom IC-7300:n etäohjaus Raspberry Pi:llä tai Windowsilla

*[In English](README.en.md) · [Esittelysivu](https://oh6lbk.github.io/lbkremote/)*

### 📱 [Lataa Android-sovellus](https://github.com/oh6lbk/lbkremote/releases/download/v0.9.21/lbkremote-1.13.apk) · 💻 [Asenna Raspberryyn](#asennus) · 🪟 [Asenna Windowsiin (kokeilu)](#windows-tietokone-raspberryn-sijasta)

**Pelkkä sovellus ei riitä.** Asenna ensin ohjelma Raspberryyn tai Windowsiin. Puhelimeen tarvitset myös ilmaisen Tailscalen, kirjautuneena samalla tilillä.

> **Testiversio 0.9.21.** Ohjelmaa on kokeiltu vasta yhdellä IC-7300:lla.
> Kokeile ensin pienellä teholla ja keinokuormalla, radion vieressä.
> Kerro vioista kohdassa [Issues](https://github.com/oh6lbk/lbkremote/issues). Älä laita sinne osoitettasi tai PIN-koodiasi.

Icom IC-7300:n etäohjaus puhelimen tai tietokoneen selaimella. Radio on USB-kaapelilla kiinni Raspberry Pissä
tai Windows-tietokoneessa, ja puhelin avaa siltä sivun. Puhelimeen tarvitaan vain Tailscale; Androidille on halutessa myös [sovellus](#android-sovellus).
iPhonella ja iPadilla ohjelman pitäisi toimia Safarissa, mutta sitä ei ole vielä kokeiltu. Kerro, jos kokeilet!

<img src="kuvat/tietokone.jpg" width="760" alt="LBKREMOTE tietokoneella: näyttö, 3D-vesiputous ja iso viritysnuppi">

<img src="kuvat/pysty.jpg" width="250" alt="Puhelin pystyssä: spektri, viritysnuppi, bandit ja PTT"> <img src="kuvat/cw.jpg" width="250" alt="CW-painikkeet ja CW-lukija puhelimessa"> <img src="kuvat/cw-kirjoitus.jpg" width="250" alt="CW:n lähetys kirjoittamalla: iso näppäimistö ja CW-lukija">

<img src="kuvat/karvalakki.jpg" width="250" alt="Karvalakkimalli: iso taajuus, isot napit ja iso PTT"> <img src="kuvat/karvalakki-vaaka.jpg" width="500" alt="Karvalakkimalli puhelin vaakatasossa">

<img src="kuvat/vaaka.jpg" width="760" alt="Puhelin vaakatasossa: PTT vasemmalla, näyttö keskellä, viritysnuppi oikealla">

- Radion etupaneelia muistuttava näkymä tietokoneelle, tabletille ja puhelimelle, pystyssä ja vaakatasossa. Entinen näkymä jää valittavaksi (*Säädöt* → *Ohjelma*)
- **Karvalakkimalli:** pelkistetty näkymä isoilla napeilla, esim. heikkonäköiselle tai autoon. Näkymä vaihtuu napista *Näkymä* tai *Valikko*; samasta valikosta radio menee päälle ja pois. Radion muistit löytyvät napista *Muistit*, 1750 Hz on esillä FM:llä ja *Split* on valikossa
- Kuuntelu ja puhe (PTT), 1750 Hz:n avausääni FM:llä
- CW kolmella tavalla: iambic (A), bug tai käsiavain; merkit lähettää radion oma avain
- CW-lukija kirjoittaa kuullun sähkötyksen tekstinä (kokeilu); lukuikkunan saa suureksi. AUTO-nappi virittää kuuluvan CW-aseman kohdalleen
- Taajuuden voi kirjoittaa koskettamalla taajuusnäyttöä
- CW:tä voi lähettää myös kirjoittamalla: iso näppäimistö ruudulla, tai tietokoneen näppäimistö; teksti lähtee kerralla tai kirjain kerrallaan suorana
- SPLIT: kuuntelu ja lähetys eri taajuuksilla
- Spektri ja vesiputous, myös 3D
- Taajuus, lähetelajit, bandit, muistit, teho, MIC GAIN, NR, NB, COMP, SQL, viritin, radio päälle ja pois
- Suodatin, esivahvistin ja vaimennin, notch, AGC, RIT ja kohinanpoisto kuunteluun
- CW- ja puheviestit yhdellä painalluksella
- DX-lista ja kutsut spektrissä, yhteysloki ja ADIF-tiedosto
- Selaus: radio käy bandin tai muistit läpi, etsii puheen spektristä ja jää kuuntelemaan (*Viritys* → *Selaa bandia*)
- Kuuntelun nauhoitus enintään 2 tuntia kerrallaan (*● REC* spektrin alla). Mukaan tulevat myös edelliset 30 sekuntia. Kuuntelu ja lataus (MP3, noin 14 Mt tunnissa) välilehdellä *Loki*; nauhoitukset säilyvät, kunnes poistat ne
- Raspberryn sammutus ja uudelleenkäynnistys sivulta (*Säädöt* → *Ohjelma*)
- CW-harjoittelu: avain ja sivuääni toimivat, mutta mitään ei lähetetä
- Säästötila hitaaseen verkkoon; suomi ja englanti; kaksi ulkoasua
- Bluetooth-mikrofonin PTT-painike: *Säädöt* → *Mikrofoni* → *Bluetooth-PTT* (Android, uusi Chrome). Kokeiltu Inrico B01:llä; Zello pitää sulkea ensin
- PTT-lukitus: yksi napautus aloittaa lähetyksen ja toinen lopettaa sen (*Säädöt* → *Mikrofoni*)
- Taustamelun ja tuulen vaimennus puheesta
- **Mikrofonin kokeilu:** puhu 6 sekuntia, kuulet itsesi ja ohjelma ehdottaa säädöt. Mitään ei lähetetä (*Säädöt* → *Mikrofoni* → *Kokeile mikrofonia*)

- Jos lähete häiritsee USB-yhteyttä, ohjelma avaa yhteyden heti uudelleen ja lähetys jatkuu. Jos yhteys ei palaa noin sekunnissa, lähetys loppuu ja teho pudotetaan puoleen ennen seuraavaa lähetystä
- Lähetyksen loppuessa kuuluu merkkiääni, ja kaksi ääntä varoittaa 20 sekuntia ennen kolmen minuutin aikarajaa. Äänet eivät mene lähetykseen, ja ne saa pois: *Säädöt* → *Mikrofoni* → *Lähetyksen merkkiääni*

## Vastuu

Lähettäminen vaatii radioamatööriluvan, ja sinä vastaat lähetyksistäsi. **Ohjelma ei estä valitsemasta taajuutta,
jolla sinulla ei ole lupaa lähettää.** Kokeile ensin pienellä teholla ja keinokuormalla. Ohjelmalla ei ole takuuta.
Lähetys päättyy itsestään, jos yhteys katkeaa (1 s), SWR ylittää 3 tai lähetys kestää yli 3 minuuttia, mutta
varmista silti, että saat radion sammutettua muullakin tavalla.

## Tarvitset

- Icom IC-7300 (muita malleja ei ole kokeiltu) ja USB-kaapelin
- Raspberry Pi 4:n tai uudemman (myös 3 B on toiminut) ja siihen Raspberry Pi OS:n (Debian 13), tai [Linux-tietokoneen](#linux-tietokone-raspberryn-sijasta) (kokeilematon), tai [Windows-tietokoneen](#windows-tietokone-raspberryn-sijasta) (kokeiluversio)
- [Tailscale](https://tailscale.com)-tunnuksen. Sen voi tehdä asennuksen aikana

## Asennus

Koko asennuksen voi tehdä ilman aiempaa kokemusta. Varaa siihen noin tunti. Vaiheet ovat:
**A** muistikortti, **B** yhteys Raspberryyn, **C** ohjelma ja Tailscale, **D** puhelin ja radio.
Jos Raspberry on jo käytössä ja osaat avata sen komentorivin, aloita kohdasta C.

### A. Muistikortti

Tarvitset vähintään 8 Gt:n kortin (16 tai 32 on parempi) ja tietokoneen, jossa on kortinlukija. **Kortilta häviää kaikki vanha.**

1. Asenna tietokoneeseen uusin [Raspberry Pi Imager](https://www.raspberrypi.com/software/). Version pitää alkaa numerolla 2; vanha 1.8 ei aina vie asetuksia kortille oikein.
2. Laita kortti lukijaan. Jos Windows ehdottaa alustamista tai kysyy, millä sovelluksella avataan, paina *Peruuta*.
3. Avaa Imager ja täytä kohdat järjestyksessä. *Next* vie eteenpäin.

   | Ruudulla lukee | Valitse tai kirjoita |
   |---|---|
   | Device | Raspberryn malli |
   | OS | Raspberry Pi OS (64-bit). 8 Gt:n kortille: *Raspberry Pi OS (other)* → *Raspberry Pi OS Lite (64-bit)* |
   | Storage | muistikortti. **Tarkista koko.** Jos olet epävarma, ota kortti pois: oikea rivi katoaa listasta |
   | Hostname | laitteen nimi, esim. `radio` |
   | Localisation | Helsinki, näppäimistö `fi` |
   | Username ja Password | oma tunnus (esim. `pi`) ja salasana. **Kirjoita ne paperille** |
   | Wi-Fi: SSID ja Password | kotiverkon nimi ja salasana. *Hidden SSID* jää yleensä pois päältä |
   | Enable SSH | **päälle** ja *Use password authentication* |
   | Raspberry Pi Connect | pois päältä |

4. Paina *Write* ja odota, kunnes kortti on kirjoitettu ja tarkistettu. **Jos ohjelma pyytää kirjoittamaan levyn nimen, paina *Cancel***: silloin valittuna on luultavasti tietokoneen oma levy.
5. Laita kortti Raspberryyn, kytke virta ja odota viisi minuuttia. Pidä radion USB-kaapeli vielä irti.

Android-sovellusta (`.apk`) ei tarvita kortilla, eikä sitä voi avata tietokoneella. Se on vain puhelimelle.

### B. Yhteys Raspberryyn

1. Windowsissa: paina Windows-näppäintä, kirjoita `powershell` ja avaa *Windows PowerShell*. Macissa: avaa *Pääte*. Tietokoneen pitää olla samassa kotiverkossa.
2. Kirjoita tämä ja paina Enter. Vaihda tilalle oma tunnuksesi ja laitteen nimi:

   ```sh
   ssh pi@radio.local
   ```

3. Vastaa kysymykseen `yes` ja kirjoita salasana. **Se ei näy ruudulla**, mutta menee silti perille.
4. Kun rivin alussa lukee esimerkiksi `pi@radio`, olet Raspberryn komentorivillä.

Jos nimeä ei löydy, odota vielä muutama minuutti. Jos se ei auta, Wi-Fin nimi tai salasana on luultavasti väärin: tee kortti uudelleen tai kytke Raspberry reitittimeen verkkojohdolla.

### C. Ohjelma ja Tailscale

Tailscale on ilmainen palvelu, joka yhdistää puhelimesi ja Raspberrysi suojatusti, missä tahansa oletkin. **Se asentuu Raspberryyn samalla komennolla.** Reitittimen asetuksiin ei tarvitse koskea.

1. Kopioi tämä samaan ikkunaan (PowerShellissä hiiren oikea painike liittää) ja paina Enter:

   ```sh
   curl -fsSL https://raw.githubusercontent.com/oh6lbk/lbkremote/main/asennus/aloita.sh | sh
   ```

2. Kun ruutuun tulee ruutukoodi ja linkki `https://login.tailscale.com/…`, lue koodi puhelimen kameralla tai avaa linkki selaimeen.
3. Kirjaudu Google-, Microsoft- tai Apple-tililläsi. Jos sinulla ei ole Tailscale-tunnusta, se syntyy samalla. Paina *Connect*. **Muista, millä tilillä kirjauduit.**
4. Asennus jatkuu itsestään. Jos ruutuun tulee toinen linkki, jossa pyydetään sallimaan *HTTPS* tai *Serve*, avaa sekin ja hyväksy.
5. Lopuksi ruudussa lukee **VALMIS**, sivun osoite ja sen ruutukoodi.
6. Suositus: avaa <https://console.tailscale.com/admin/machines>, paina Raspberryn rivin lopusta `…` ja valitse *Disable Key Expiry*. Muuten Raspberryn kirjautuminen vanhenee noin puolen vuoden välein ja etäyhteys katkeaa, kunnes kirjaudut uudelleen.

Älä näytä ruutukoodeja, linkkejä tai osoitetta muille.

### D. Puhelin ja radio

1. Asenna puhelimeen **Tailscale** sovelluskaupasta, kirjaudu **samalla tilillä** kuin kohdassa C, salli VPN-yhteys ja kytke se päälle. Sen pitää olla päällä aina, kun käytät radiota.
2. Lue asennuksen lopuksi näkyvä koodi puhelimen kameralla tai kirjoita osoite selaimeen, myös lopun `:8443`. **Valitse PIN heti** (6–12 numeroa): ensimmäinen avaaja valitsee sen.
3. **Kytke radion USB-kaapeli** ja virta ja paina sivulla *Ota radio käyttöön*. Sivu kertoo, jos jotain puuttuu, ja [korjaa radion asetukset](#radion-asetukset) luvallasi.
4. Paina *Kuuntele* ja salli mikrofoni. Sopiva MIC GAIN on noin 50–60; ALC ei saa mennä yli.

Jos sivu ei aukea, tarkista ensin, että puhelimessa on Tailscale päällä ja sama tili kuin Raspberryssä.

### Päivitys ja sähkökatkot

**Päivitys:** kun uusi versio on tarjolla, paina *Säädöt* → *Ohjelma* → *Päivitä*. Ohjelma hakee sen GitHubista, kokeilee sitä ja käynnistyy uudelleen. Jos uusi versio ei käynnisty, vanha palautuu itsestään. Asetukset ja PIN säilyvät. Nappi on versiossa 0.9.21 ja uudemmissa. Vanhemmasta päivitetään vielä kohdan C komennolla, ja komento toimii aina muutenkin. Ilmoituksen uudesta versiosta saa pois: `update_check = no`.

Raspberry ja ohjelma käynnistyvät itsestään, kun virta palaa. Ennen virtajohdon irrottamista paina *Säädöt* → *Ohjelma* → *Sammuta Raspberry*, kirjoita `SAMMUTA` ja odota, kunnes vihreä valo ei enää vilku. Äkillinen katkos voi joskus vioittaa muistikortin.

Asennus on kokeiltu tyhjällä kortilla (Raspberry Pi 4, 64 Gt). Kerro kohdassa [Issues](https://github.com/oh6lbk/lbkremote/issues), jos jokin kohta ei täsmää.

### Windows-tietokone Raspberryn sijasta

> **Kokeiluversio.** Ohjelmaa on kokeiltu yhdellä Windows 11 -tietokoneella ja IC-7300:lla. Kokeile ensin pienellä teholla ja keinokuormalla, ja kerro tuloksesta kohdassa [Issues](https://github.com/oh6lbk/lbkremote/issues).

Radio kytketään tietokoneeseen, ja sitä voi käyttää samalla koneella, puhelimella tai toisella tietokoneella. Tarvitset 64-bittisen Windows 10:n tai 11:n. Kohtia A–C ei tarvita.

1. Jos haluat käyttää radiota muualta, asenna koneeseen ensin [Tailscale](https://tailscale.com/download) ja kirjaudu. Asenna se myös puhelimeen samalla tilillä.
2. Paina Windows-näppäintä, kirjoita `powershell` ja avaa *Windows PowerShell*. Kopioi tämä, liitä se hiiren oikealla painikkeella ja paina Enter:

   ```powershell
   irm https://raw.githubusercontent.com/oh6lbk/lbkremote/main/windows/asenna.ps1 | iex
   ```

3. Kytke radion USB-kaapeli ja käynnistä **LBKREMOTE** työpöydän kuvakkeesta. Sivu avautuu selaimeen. **Valitse PIN heti** ja paina *Ota radio käyttöön*.
4. Puhelimelle osoite näkyy asennuksen lopussa. Jatka kohdasta [D](#d-puhelin-ja-radio).

- **Pidä ohjelman musta ikkuna auki.** Kun suljet sen, radio vapautuu ja etäkäyttö loppuu. Kone ei mene itsestään lepotilaan, kun ohjelma on käynnissä, mutta kannettavan kantta ei saa sulkea.
- Ohjelma ei käynnisty itsestään, kun tietokone käynnistyy.
- **Jos kuuntelu särkyy**, paina *Säädöt* → *Kuuntelu* → *Korjaa äänitaso*. Windows vahvistaa radion ääntä usein liikaa.
- **Älä valitse radiota (*USB Audio CODEC*) Windowsin oletuskaiuttimeksi.** Muuten tietokoneen äänet voivat kuulua lähetyksessä.
- Jos radiota ei löydy, asenna Icomin USB-ajuri Icomin sivuilta ja sulje muut radio-ohjelmat.
- Päivitys on sama komento uudelleen. Sulje ohjelma ensin. Versiosta 0.9.21 alkaen riittää nappi *Säädöt* → *Ohjelma* → *Päivitä*. Asetukset ja PIN säilyvät.
- Poisto: poista kansio `LBKREMOTE` käyttäjäkansiostasi ja kuvake työpöydältä. Omat tiedot ovat kansiossa `.config\lbkremote`. Jos Tailscale on käytössä: `tailscale serve --https=8443 off`.

### Linux-tietokone Raspberryn sijasta

> **Tätä ei ole kokeiltu oikealla tietokoneella ja radiolla.** Kokeile ensin pienellä teholla ja keinokuormalla, ja kerro tuloksesta kohdassa [Issues](https://github.com/oh6lbk/lbkremote/issues).

Radion voi kytkeä myös Linux-tietokoneeseen. Järjestelmän pitää olla Debian 13, Ubuntu 26.04 tai uudempi. Ubuntu 24.04 ja Linux Mint 22 ovat liian vanhoja; asennus kertoo sen eikä muuta silloin mitään.

Ohita kohdat A ja B, avaa tietokoneen *Pääte* ja jatka kohdasta C. Ota lisäksi huomioon:

- Asenna samalla käyttäjällä, jolla käytät konetta. Älä kirjoita komennon eteen `sudo`.
- **Valitse äänen ulostuloksi tietokoneen omat kaiuttimet**, ei *USB Audio CODEC*. Muuten tietokoneen äänet menevät radioon ja voivat kuulua lähetyksessä.
- Estä koneen nukahtaminen virta-asetuksista, muuten etäyhteys katkeaa.
- Sivulta ei voi sammuttaa tietokonetta eikä käynnistää sitä uudelleen.
- Jos radiota ei löydy, näppäinlukuohjelma `brltty` voi varata portin: `sudo apt remove brltty`. Älä poista sitä, jos käytät pistenäyttöä.

### Oma verkko Tailscalen sijasta (ZeroTier)

> Osaavalle käyttäjälle. Yksi käyttäjä on kertonut tämän toimivan ZeroTierissä sekä selaimella että sovelluksella. Sovellusta varten hän hankki osoitteelle Let's Encrypt -varmenteen. Kerro tuloksesta kohdassa [Issues](https://github.com/oh6lbk/lbkremote/issues).

Jos laitteesi ovat jo ZeroTierissä, WireGuardissa tai muussa suojatussa verkossa, Tailscalea ei tarvita. Liitä Raspberry ensin verkkoosi ja aja kohdan C komennon sijasta tämä. Vaihda loppuun **Raspberryn oma osoite siinä verkossa**:

```sh
curl -fsSL https://raw.githubusercontent.com/oh6lbk/lbkremote/main/asennus/aloita.sh | sh -s -- 10.147.17.20
```

- Avaa sitten `https://10.147.17.20:8443` omalla osoitteellasi. Mikrofoni vaatii https-yhteyden, joten ohjelma tekee varmenteen itse, ja **selain varoittaa siitä**. Hyväksy varoitus vain omassa verkossasi.
- Varoitus häviää, kun asennat laitteeseesi varmenteen `~/.config/lbkremote/oma-….crt` tai annat oman varmenteen asetuksissa `cert` ja `cert_key`.
- **Android-sovellus ja luultavasti myös iPhone** eivät hyväksy itse tehtyä varmennetta. Niihin tarvitaan oma verkkonimi ja yleisesti luotettu varmenne (esim. Let's Encrypt). Androidin Chromella pääsee alkuun.
- Valitse PIN heti: verkon ensimmäinen avaaja valitsee sen. Kaikki samassa verkossa olevat näkevät kirjautumissivun.
- Julkinen osoite ei kelpaa. Osoitteen voi vaihtaa tai poistaa tiedostossa `~/.config/lbkremote/asetukset.ini` (`listen`), ja muutos tulee voimaan komennolla `sudo systemctl restart lbkremote`.

## Radion asetukset

Ohjelma tarkistaa nämä, kun otat radion käyttöön (tai *Säädöt* → *Radio* → *Tarkista radion asetukset*), ja korjaa ne, kun painat *Korjaa radion asetukset*.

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

**Laita radion oma aikaraja päälle:** MENU → SET → Function → *Time-Out Timer (CI-V)* → *3 min*. Tehtaalta se on pois päältä.
Voimakas lähete voi katkaista USB-yhteyden radioon, eikä mikään ohjelma silloin pysty lopettamaan lähetystä. Ohjelma lopettaa sen heti, kun yhteys palaa, ja varoittaa.
Jos yhteys katkeilee isolla teholla, pienennä tehoa tai vie antenni ja syöttöjohto kauemmas radiosta ja Raspberrystä. Meillä katkot loppuivat 80 metrillä, kun antenni oli kauempana, ja myös, kun Raspberry oli metallikotelossa.
Jos näin käy, pienennä tehoa, viritä antenni ja laita USB-kaapelin molempiin päihin ferriittirengas.

## Android-sovellus

Vapaaehtoinen. Se näyttää saman sivun kuin selain, ja lisäksi:

- kuuntelu jatkuu, kun näyttö on kiinni
- puhelimen äänenvoimakkuuspainike voi olla PTT: *Säädöt* → *Ohjelma* → *Äänenvoimakkuuspainike*
- Bluetooth-mikrofonin PTT-painike toimii ilman Chromea. Toimii Inrico B01:llä; Dellkingin painiketta ei ole saatu toimimaan
- **Navi** (karvalakkimallissa) avaa Google Mapsin, ja radio kuuluu taustalla. Puhelimen paluunuoli tuo radion takaisin esiin. Nappi näkyy myös puhelimen selaimessa, mutta sovelluksessa kuuntelu jatkuu taustalla varmemmin. Aja turvallisesti
- **langallinen mikrofoni** kuulokeliitännässä tai latausliitännän sovittimella, myös sen PTT: kytke mikrofoni ja paina karvalakkimallissa *Mikki* (tai *Säädöt* → *Mikrofoni* → *Langallinen PTT*). Jos mikrofoni antaa vain lyhyen pulssin, ohjelma huomaa sen: ensimmäinen pulssi aloittaa lähetyksen ja seuraava lopettaa. **Katso ruudulta, että lähetys loppui.** Kokeiltu yhdellä mikrofonilla kuulokeliitännässä; PTT toimii vain, kun LBKREMOTE on näkyvissä
- puhelun ajaksi radio hiljenee ja lähetys lukittuu (kokeilematta oikealla puhelulla)

Tarvitset Android 8:n tai uudemman ja Raspberryyn ohjelman version 0.9.5 tai uudemman. Navi, langallinen mikrofoni ja puhelun tunnistus vaativat version 0.9.18 ja sovelluksen 1.9.
Jos sinulla on useampi radio tai sekä Raspberry että tietokone, sovellus 1.12 muistaa niiden osoitteet: *Valikko* → *Lisää toinen radio*, ja sen jälkeen *Siirry*. Näkymä ja asetukset pysyvät samoina.

1. Avaa puhelimella tämä linkki: **[Lataa Android-sovellus](https://github.com/oh6lbk/lbkremote/releases/download/v0.9.21/lbkremote-1.13.apk)**. Avaa sitten ladattu tiedosto (Chromessa valikko → *Lataukset*).
2. Puhelin varoittaa, koska sovellus ei tule Play-kaupasta. Salli asennus siitä selaimesta, jolla latasit, ja ota lupa halutessasi pois asennuksen jälkeen.
3. Pidä Tailscale päällä, avaa LBKREMOTE ja kirjoita sama osoite kuin selaimessa.

Sovellusta on kokeiltu vasta yhdellä puhelimella (OnePlus). Kokeile lähetystä ensin pienellä teholla.
**Kun äänenvoimakkuuspainike on PTT, se lähettää heti**, joten varo painamasta sitä vahingossa. Sovellus ei päivity itsestään, mutta uudesta versiosta tulee ilmoitus ja latauslinkki välilehdelle *Säädöt*.

## Turvallisuus

- Sivu näkyy vain oman Tailscale-verkkosi laitteille. Älä avaa sitä koko internetiin (Tailscale Funnel tai reitittimen porttiohjaus).
- Älä anna osoitetta, PIN-koodia tai Tailscale-tunnusta muille.
- Jos unohdat PIN-koodin: `rm ~/.config/lbkremote/config.json && sudo systemctl restart lbkremote`, ja valitse uusi.

## Asetukset ja viat

**[Käyttöohje: mitä säätimet tekevät ja miten korjaat äänen](https://oh6lbk.github.io/lbkremote/ohje.html)**

Kutsumerkin voi vaihtaa sivulla: *Säädöt* → *Ohjelma* → *Kutsumerkki*. Sarjaportin, äänikortin ja CI-V-osoitteen voi vaihtaa tiedostossa `~/.config/lbkremote/asetukset.ini`, mutta yleensä niihin ei tarvitse koskea.

- *Radio ei vastaa*: sivu kertoo, onko vika kaapelissa vai nopeudessa. Muu radio-ohjelma ei saa käyttää samaa porttia.
- *Ääni on hiljainen*: nosta **Säädöt → Kuuntelu → RX-ääni** yli sadan tai suurenna radion asetusta ACC/USB AF Output Level.
- *Lähetysääni särkyy FM:llä*: laske **Säädöt → Mikrofoni → FM-puhe** (näkyy FM:llä). FM:llä radio ei hillitse liian voimakasta ääntä.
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
