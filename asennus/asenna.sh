#!/bin/sh
# Asentaa tai päivittää ohjelman / installs or updates the program.  Aja tavallisena käyttäjänä: sh asennus/asenna.sh
# Oma verkko Tailscalen sijasta, esim. ZeroTier / your own network, e.g. ZeroTier:  sh asennus/asenna.sh 10.147.17.20
set -e
cd "$(dirname "$0")/.."
[ "$(id -u)" != 0 ] || { echo "Aja ilman sudoa / run without sudo"; exit 1; }
P="python3-aiortc python3-aiohttp python3-numpy pipewire-bin pipewire-pulse wireplumber curl"
dpkg -s $P >/dev/null 2>&1 || { sudo apt-get update; sudo apt-get install -y $P; }
pi=0; if grep -qs Raspberry "${LBK_MODEL:-/proc/device-tree/model}"; then pi=1; fi
D="$HOME/lbkremote" C="$HOME/.config/lbkremote"
[ "$(pwd -P)" != "$D" ] || { echo "Pura ohjelma muuhun kansioon kuin $D / unpack elsewhere than $D"; exit 1; }
sudo loginctl enable-linger "$(id -un)"          # ääni toimii ilman kirjautumista / sound works without a login
mkdir -p "$D" "$C"
[ -e "$C/asetukset.ini" ] || cp asennus/asetukset.ini "$C/"
if [ -n "${1:-}" ]; then
  LBKREMOTE_SETTINGS="$C/asetukset.ini" python3 -B -c '
import sys
from lbk import ownnet, settings
a = ownnet.address(sys.argv[1])
if not a: sys.exit("Osoite ei kelpaa. Anna tämän laitteen osoite omassa verkossa, ei julkista osoitetta. / Not a private address: " + sys.argv[1])
settings.save("listen", a)' "$1"
fi
L=$(LBKREMOTE_SETTINGS="$C/asetukset.ini" python3 -B -c '
from lbk import ownnet, settings
s = settings.S; a = ownnet.address(s["listen"])
if a: print(ownnet.url(a, int(s["listen_port"])))')
# uusi versio valmiiksi viereen, vasta sitten vaihto: keskeytyminen ei jätä ohjelmaa vajaaksi
rm -rf "$D/uusi" "$D/vanha"
mkdir "$D/uusi" "$D/vanha"
cp -r lbk web LICENSE "$D/uusi/"
for d in lbk web LICENSE; do
  [ ! -e "$D/$d" ] || mv "$D/$d" "$D/vanha/"
  mv "$D/uusi/$d" "$D/"
done
sed "s|@USER@|$(id -un)|; s|@UID@|$(id -u)|g; s|@HOME@|$HOME|" asennus/lbkremote.service | sudo tee /etc/systemd/system/lbkremote.service >/dev/null
# lupa vain kahteen komentoon: sivun painikkeet sammutus ja uudelleenkäynnistys / two commands only: shutdown and restart buttons
# vain Raspberryssä: tavallista tietokonetta ei sammuteta sivulta / Raspberry Pi only
t=$(mktemp)
echo "$(id -un) ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff, /usr/bin/systemctl reboot" > "$t"
if [ $pi = 0 ]; then sudo rm -f /etc/sudoers.d/lbkremote; elif sudo visudo -cqf "$t"; then sudo install -m 440 -o root -g root "$t" /etc/sudoers.d/lbkremote; fi
rm -f "$t"
if [ $pi = 0 ]; then
  # Tietokoneen ModemManager ei saa kokeilla radion porttia modeemina / keeps ModemManager away from the radio
  echo 'ATTRS{idVendor}=="10c4", ATTRS{idProduct}=="ea60", ENV{ID_MM_DEVICE_IGNORE}="1"' | sudo tee /etc/udev/rules.d/70-lbkremote.rules >/dev/null
  sudo udevadm control --reload || true
  if dpkg -s brltty >/dev/null 2>&1; then echo "HUOM: brltty voi varata radion portin. Jos radiota ei löydy / if the radio is not found:  sudo apt remove brltty"; fi
fi
sudo systemctl daemon-reload
sudo systemctl enable -q lbkremote
sudo systemctl restart lbkremote
rm -rf "$D/uusi" "$D/vanha"
ok=0; for i in 1 2 3 4 5 6 7 8 9 10; do curl -sf -o /dev/null http://127.0.0.1:8720/me && { ok=1; break; }; sleep 1; done
[ $ok = 1 ] || { echo "Ohjelma ei käynnistynyt / did not start:  journalctl -u lbkremote -n 30"; exit 1; }
echo "Ohjelma on käynnissä / the program is running."
if command -v tailscale >/dev/null && tailscale status >/dev/null 2>&1; then
  echo "Jos alle tulee linkki, avaa se ja salli https. / If a link appears below, open it and allow https."
  sudo tailscale serve --bg --https=8443 http://127.0.0.1:8720
  a=$(tailscale status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
  printf '\n%s\n\n    https://%s:8443\n\n' "VALMIS. Avaa puhelimella, jossa Tailscale on päällä / DONE. Open on a phone with Tailscale on:" "$a"
  if command -v qrencode >/dev/null; then qrencode -t ANSIUTF8 "https://$a:8443"; fi
elif [ -z "$L" ]; then
  echo "Asenna vielä Tailscale ja aja tämä uudelleen / install Tailscale, then run this again: https://tailscale.com/download"
fi
if [ -n "$L" ]; then
  ok=0; for i in 1 2 3 4 5 6 7 8 9 10 11 12; do curl -skf -o /dev/null "$L/me" && { ok=1; break; }; sleep 1; done
  [ $ok = 1 ] || echo "Oman verkon osoite ei vielä vastaa. Onko osoite oikein ja verkko päällä? / Your own network does not answer yet:  journalctl -u lbkremote -n 30"
  printf '\n%s\n\n    %s\n\n' "Osoite omassa verkossa. Selain varoittaa varmenteesta ensimmäisellä kerralla. / Address in your own network. The browser warns about the certificate the first time:" "$L"
fi
