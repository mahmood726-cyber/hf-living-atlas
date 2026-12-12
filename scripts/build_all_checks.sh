#!/bin/sh
# Four self-contained pages, each small enough to email.  sh scripts/build_all_checks.sh OUT_DIR PDF_DIR
set -e
OUT=$1; PDFS=$2; D=local/extraction
build() { n=$1; shift; files=""; for t in "$@"; do files="$files $D/$t.json"; done
  python scripts/build_check.py $files --list local/fulltext/list.json --pdfs local/fulltext "$PDFS" --part "$n-of-4" --out "$OUT/HF14-check-$n-of-4.html"; }
mkdir -p "$OUT"
build 1 CONFIRM-HF FAIR-HF AFFIRM-AHF HEART-FID
build 2 IRONMAN FAIR-HF2 EFFECT-HF FAIR-HFpEF
build 3 FERRIC-HF IRON-CRT PRACTICE-ASIA-HF FERRIC-HF-II IRON-HF SFGC-pilot
build 4 Toblli-2007 Toblli-2015 Mollace-2022 Sung-2025 Drozd-2024 FCM-HF-oxygen
