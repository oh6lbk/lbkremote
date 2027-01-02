#!/bin/sh
# Ajaa testiluokat rinnakkain; tulostaa vain yhteenvedon ja virheet
cd "$(dirname "$0")/.." || exit 1
d=$(mktemp -d); bad=0
for c in Civ Settings Keyer RadioThread Trial Renew Sound Reading Reading2 Flow Pins Closing EndToEnd Extras More OwnNet Scans Scans2; do
  # EndToEnd ja Flow mittaavat ääntä oikeassa ajassa: ne odottavat, että raskas laskenta (Sound) on ohi
  (if [ $c = EndToEnd ] || [ $c = Flow ]; then until [ -e "$d/Sound.rc" ] && [ -e "$d/Reading.rc" ] && [ -e "$d/Reading2.rc" ]; do sleep .2; done; fi
   case $c in Reading*) p=10;; *) p=0;; esac      # raskas laskenta ei saa viivyttää ajoituksen testejä
   nice -n $p timeout 150 python3 -m unittest tests.test_all.$c > "$d/$c" 2>&1; echo $? > "$d/$c.rc") &
done
wait
for c in Civ Settings Keyer RadioThread Trial Renew Sound Reading Reading2 Flow Pins Closing EndToEnd Extras More OwnNet Scans Scans2; do
  if [ "$(cat "$d/$c.rc")" = 0 ]; then echo "OK $c: $(grep '^Ran' "$d/$c")"; else bad=1; echo "VIRHE $c"; grep -E '^(FAIL|ERROR|[A-Za-z.]*Error|Assertion|  File "/.*(tests|lbk)/|Ran)' -A1 "$d/$c" | tail -40; fi
done
rm -r "$d"; exit $bad
