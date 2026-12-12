#!/bin/bash
# Convert every DWG in a folder to AutoCAD 2018 (AC1032) with ODA File Converter, headless.
# Runs in the device_bash VM on the user's computer (needs dpkg-deb, apt-get download, xvfb-run).
# Usage: dwg2018.sh "<folder with DWGs>"   -> writes <folder>/converted_2018/ (originals untouched)
# Installer lookup: $ODA_DEB, then any ODAFileConverter*lnxX64*.deb under $HOME/mnt (depth 5).
# The private toolkit keeps a copy in vendor/oda/: from the cloud workspace, device_commit_files it into a
# connected folder (e.g. <project>/03. Template/tools/) before the first run. ODA licence: team use only,
# never publish it (vendor/ is excluded by tools/publish_public.py).
SRC="${1%/}"; [ -d "$SRC" ] || { echo "ERROR: no such folder: $SRC"; exit 1; }
if ! ls -d $HOME/oda/usr/bin/ODAFileConverter_*/ >/dev/null 2>&1; then
  DEB="${ODA_DEB:-$(find $HOME/mnt -maxdepth 5 -iname 'ODAFileConverter*lnxX64*.deb' 2>/dev/null | sort | tail -1)}"
  [ -n "$DEB" ] || { echo "NO_DEB: copy vendor/oda/*.deb from the private toolkit into a connected folder"; exit 2; }
  mkdir -p $HOME/oda && dpkg-deb -x "$DEB" $HOME/oda || exit 3
fi
if [ ! -e $HOME/extra/usr/lib/x86_64-linux-gnu/libOpenGL.so.0 ]; then
  mkdir -p $HOME/debs $HOME/extra && (cd $HOME/debs && timeout 90 apt-get download libopengl0 libegl1 libglvnd0 libegl-mesa0 libxkbcommon-x11-0 libxkbcommon0 >/dev/null 2>&1)
  for d in $HOME/debs/*.deb; do dpkg-deb -x "$d" $HOME/extra; done
fi
D=$(ls -d $HOME/oda/usr/bin/ODAFileConverter_*/ | sort | tail -1)
export LD_LIBRARY_PATH=$D:$D/lib:$HOME/extra/usr/lib/x86_64-linux-gnu QT_QPA_PLATFORM=xcb
OUTDIR="$SRC/converted_2018"; mkdir -p "$OUTDIR"
IN=$(mktemp -d); OUT=$(mktemp -d); n=0
shopt -s nullglob nocaseglob
for f in "$SRC"/*.dwg; do
  b=$(basename "$f"); v=$(head -c 6 "$f")
  if [ -e "$OUTDIR/$b" ]; then echo "SKIP (exists)    $b"
  elif [ "${v:0:2}" != "AC" ]; then echo "SKIP (not DWG)   $b"
  elif [ "$v" = "AC1032" ]; then cp -n "$f" "$OUTDIR/"; echo "COPIED (is 2018) $b"
  else cp "$f" "$IN/"; n=$((n+1)); fi
done
if [ $n -gt 0 ]; then
  timeout 170 xvfb-run -a "$D/ODAFileConverter" "$IN" "$OUT" ACAD2018 DWG 0 1 "*.DWG" >/dev/null 2>&1
  for f in "$IN"/*.dwg; do
    b=$(basename "$f"); from=$(head -c 6 "$f")
    if [ "$(head -c 6 "$OUT/$b" 2>/dev/null)" = "AC1032" ]; then cp -n "$OUT/$b" "$OUTDIR/"; echo "CONVERTED $from  $b"
    else echo "FAILED    $from  $b"; [ -e "$OUT/${b%.*}.err" ] && sed 's/^/   /' "$OUT/${b%.*}.err" | head -5; fi
  done
fi
rm -rf "$IN" "$OUT"; echo "Output: $OUTDIR"
