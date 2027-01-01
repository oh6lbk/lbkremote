#!/bin/sh
# LBKREMOTE: koko asennus yhdellä komennolla / the whole installation with one command
#   curl -fsSL https://raw.githubusercontent.com/oh6lbk/lbkremote/main/asennus/aloita.sh | sh
# Asentaa puuttuvat ohjelmat, Tailscalen ja LBKREMOTEn. Saman voi ajaa uudelleen: se päivittää. / Safe to run again: it updates.
set -e

stop() { printf '\n%s\n' "$1" >&2; exit 1; }
step() { printf '\n== %s\n' "$1"; }

# Ratkaiseva osa on ääniyhteyden kirjasto: vanhempi kuin 1.11 ei käy / the audio library decides: 1.11 or newer
new_enough() {
  v=$(LC_ALL=C apt-cache policy python3-aiortc 2>/dev/null | sed -n 's/^ *Candidate: *//p')
  [ -n "$v" ] && [ "$v" != "(none)" ] && dpkg --compare-versions "$v" ge 1.11
}

main() {
  [ "$(id -u)" != 0 ] || stop "Aja ilman sudoa / run without sudo"
  old="Tämä järjestelmä on liian vanha tai vääränlainen. Tarvitaan Raspberry Pi OS (Debian 13), Debian 13 tai Ubuntu 26.04, tai uudempi. / This system is too old or not supported. Raspberry Pi OS (Debian 13), Debian 13 or Ubuntu 26.04, or newer, is needed."
  command -v apt-get >/dev/null || stop "$old"
  new_enough || { sudo apt-get update; new_enough || stop "$old"; }

  step "1/3 Apuohjelmat / tools"
  dpkg -s git curl qrencode >/dev/null 2>&1 || { sudo apt-get update; sudo apt-get install -y git curl qrencode; }

  step "2/3 Tailscale"
  command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
  if ! tailscale status >/dev/null 2>&1; then
    echo "Lue ruutu puhelimen kameralla tai avaa linkki, ja kirjaudu. / Scan the code or open the link, and log in."
    sudo tailscale up --qr
  fi

  step "3/3 LBKREMOTE"
  d="$HOME/lbkremote-lataus"
  if [ -d "$d/.git" ]; then git -C "$d" pull --ff-only; else git clone --depth 1 https://github.com/oh6lbk/lbkremote.git "$d"; fi
  sh "$d/asennus/asenna.sh"
}

main </dev/null      # vasta tässä: katkennut lataus ei aja puolikasta ohjelmaa
