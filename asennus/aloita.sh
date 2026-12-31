#!/bin/sh
# LBKREMOTE: koko asennus yhdellä komennolla / the whole installation with one command
#   curl -fsSL https://raw.githubusercontent.com/oh6lbk/lbkremote/main/asennus/aloita.sh | sh
# Asentaa puuttuvat ohjelmat, Tailscalen ja LBKREMOTEn. Saman voi ajaa uudelleen: se päivittää. / Safe to run again: it updates.
set -e

stop() { printf '\n%s\n' "$1" >&2; exit 1; }
step() { printf '\n== %s\n' "$1"; }

main() {
  [ "$(id -u)" != 0 ] || stop "Aja ilman sudoa / run without sudo"
  command -v apt-get >/dev/null || stop "Tarvitaan Raspberry Pi OS / Raspberry Pi OS is needed"
  v=$(. "${OS_RELEASE:-/etc/os-release}"; echo "${VERSION_ID:-0}")
  [ "${v%%.*}" -ge 13 ] 2>/dev/null || stop "Tarvitaan Raspberry Pi OS, jossa on Debian 13. Tee muistikortti uudelleen. / Raspberry Pi OS with Debian 13 is needed."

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
