#!/usr/bin/env bash
# Chromium для печати в WSL без sudo. Пакеты распаковываем только в каталог показа.
set -euo pipefail
state="$HOME/.local/share/genfacade-demo"
python="$state/venv/bin/python"
"$python" -m pip install -q playwright
export PLAYWRIGHT_BROWSERS_PATH="$state/browsers"
"$python" -m playwright install --only-shell chromium
shell=$(find "$state/browsers" -type f \( -name headless_shell -o -name chrome-headless-shell \) | sort -V | tail -1)
test -x "$shell"
mkdir -p "$state/pdf/bin" "$state/pdf/packages"
(
  cd "$state/pdf/packages"
  packages=(fonts-dejavu-core libnss3 libatk-bridge2.0-0t64 libasound2t64 libcups2t64
    libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libxkbcommon0 libpango-1.0-0 libcairo2)
  apt-get -s --no-install-recommends install "${packages[@]}" > plan
  awk '/^Inst / {print $2}' plan | xargs -r apt-get download
  for pkg in *.deb; do
    if [[ -f "$pkg" ]]; then dpkg-deb -x "$pkg" ..; fi
  done
)
ln -sfn "$shell" "$state/pdf/chrome"
cat > "$state/pdf/bin/chromium" <<'SH'
#!/bin/bash
dir="$HOME/.local/share/genfacade-demo/pdf"
export LD_LIBRARY_PATH="$dir/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
exec "$dir/chrome" "$@"
SH
chmod 700 "$state/pdf/bin/chromium"
if [[ -d "$state/pdf/usr/share/fonts" ]]; then
  mkdir -p "$HOME/.local/share/fonts"
  ln -sfn "$state/pdf/usr/share/fonts" "$HOME/.local/share/fonts/studio"
fi
export PATH="$state/pdf/bin:$PATH"
"$python" - <<'PY'
from genfacade.render.pdf import svg_to_pdf
print("PDF bytes", len(svg_to_pdf('<svg xmlns="http://www.w3.org/2000/svg"><text x="1" y="12">Фасад</text></svg>')))
PY
