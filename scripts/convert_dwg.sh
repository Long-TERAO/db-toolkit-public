#!/usr/bin/env bash
# Convert DWG -> DXF and repair it. Usage: bash convert_dwg.sh input.dwg output.dxf [tools_dir]
# AC1021 (AutoCAD 2007) DWGs lose model-space text/outlines; some AC1024 (2010) lose the whole model space:
# fix_dxf.py reports it (exit 2) - then use another DWG of the same plan or ask for AutoCAD 2018 / DXF.
set -e
T=${3:-/tmp/dbtools}; D=$(cd "$(dirname "$0")" && pwd)
V=$(head -c6 "$1")
echo "DWG version: $V"
if [ "$V" = "AC1021" ] || [ "$V" = "AC1018" ] || [ "$V" = "AC1015" ]; then
  echo "WARNING: $V converts unreliably. Ask the user to re-save the drawing as AutoCAD 2018 DWG (AC1032) or DXF."
fi
timeout 600 "$T/libredwg-0.13.3/programs/dwg2dxf" -y -o "$2" "$1" 2>&1 | grep -vi warning | tail -3 || true
ls -la "$2"
python3 "$D/fix_dxf.py" "$2"
