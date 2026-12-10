#!/usr/bin/env bash
# build.py'nin ürettiği SVG'lerden tüm PNG/ICO çıktılarını yeniden üretir.
# logo-design skill'inin scriptlerini kullanır; SKILL_SCRIPTS ile başka bir yer verilebilir.
set -euo pipefail
cd "$(dirname "$0")"
S="${SKILL_SCRIPTS:-$HOME/.claude/plugins/cache/logo-design-skill/logo-design/1.4.5/skills/logo-design/scripts}"

python3 build.py >/dev/null
python3 "$S/export_variants.py" logo/fmm-symbol-small.svg --name fmm --title "Feed Me More" \
  --mono "#FF4A1C" --icon-bg "#FF4A1C" --icon-fg "#14110F" --web-icons --out-dir web >/dev/null
python3 "$S/export_variants.py" logo/fmm-symbol.svg --title "Feed Me More" --only black white mono \
  --mono "#FF4A1C" --out-dir logo --png 512 1024 >/dev/null
python3 "$S/export_variants.py" logo/fmm-horizontal.svg --title "Feed Me More" --only black white \
  --out-dir logo --png 1200 >/dev/null
python3 "$S/render_png.py" logo/fmm-avatar.svg logo/fmm-avatar-small.svg logo/fmm-avatar-dark.svg \
  --out-dir telegram --size 640 >/dev/null
python3 "$S/render_png.py" logo/fmm-horizontal.svg logo/fmm-horizontal-on-dark.svg \
  logo/fmm-horizontal-on-vermilion.svg logo/fmm-stacked.svg logo/fmm-stacked-on-dark.svg \
  logo/fmm-stacked-on-vermilion.svg --out-dir logo/png --size 1200 >/dev/null
python3 "$S/render_png.py" stickers/*.svg --out-dir stickers --size 512 >/dev/null
python3 "$S/render_png.py" alerts/*.svg --out-dir ../src/feedmemore/assets --size 512 >/dev/null
python3 "$S/render_png.py" social/github-social-preview.svg -o social/github-social-preview.png \
  --width 1280 --height 640 >/dev/null
rm -rf board && mkdir board
python3 "$S/presentation_board.py" board-spec.json -o board/presentation.html --png-dir board/slides >/dev/null
echo "tamam"
