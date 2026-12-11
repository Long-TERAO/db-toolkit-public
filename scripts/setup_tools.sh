#!/usr/bin/env bash
# One-time setup in the cloud workspace: Python libs, LibreDWG (DWG->DXF), EnergyPlus 9.4 (IDF test runs).
# Usage: bash setup_tools.sh [tools_dir]   (default /tmp/dbtools)
set -e
T=${1:-/tmp/dbtools}; mkdir -p "$T"; cd "$T"
pip install "shapely>=2.1" ezdxf openpyxl matplotlib rasterio opencv-python-headless scipy --break-system-packages -q 2>/dev/null || pip install "shapely>=2.1" ezdxf openpyxl matplotlib rasterio opencv-python-headless scipy -q
if [ ! -x "$T/libredwg-0.13.3/programs/dwg2dxf" ]; then
  # ftp.gnu.org is usually blocked by the proxy: use the GitHub release
  curl -sSL -o libredwg.tar.xz https://github.com/LibreDWG/libredwg/releases/download/0.13.3/libredwg-0.13.3.tar.xz
  tar xf libredwg.tar.xz && cd libredwg-0.13.3
  ./configure --disable-bindings --disable-docs --disable-write >/dev/null && make -j"$(nproc)" >/dev/null
  cd "$T"
fi
if ! ls -d "$T"/EnergyPlus-9.4.0*/ >/dev/null 2>&1; then
  curl -sSL -o ep.tgz https://github.com/NatLabRockies/EnergyPlus/releases/download/v9.4.0/EnergyPlus-9.4.0-998c4b761e-Linux-Ubuntu20.04-x86_64.tar.gz
  tar xzf ep.tgz && rm ep.tgz
fi
echo "DWG2DXF=$T/libredwg-0.13.3/programs/dwg2dxf"
echo "ENERGYPLUS=$(ls -d "$T"/EnergyPlus-9.4.0*/)energyplus"
