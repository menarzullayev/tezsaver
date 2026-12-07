#!/usr/bin/env bash
#
# Claude Code SessionStart hook — TezSaver_Bot.
#
# Maqsad: remote (Claude Code on the web) sessiyasi boshlanishida bog'liqliklarni
# o'rnatib, agent darhol `pytest`, `ruff` va `mypy` ni ishlata olishini ta'minlash.
#
# Xususiyatlari:
#   * Idempotent — bir necha marta ishga tushirilsa ham xavfsiz.
#   * Interaktiv emas — hech qanday kiritish so'ralmaydi.
#   * Virtualenv ishlatadi — konteynerdagi tizim `dist-packages` bilan to'qnashuvni
#     oldini oladi (tizimdagi `cryptography` buzilgan bo'lib, `pymysql` importini
#     to'xtatib qo'yadi).
#
set -euo pipefail

# Faqat remote muhitda ishlaydi; lokal mashinada ishlab chiquvchining o'z
# muhitiga aralashmaymiz. Qo'lda sinash uchun: CLAUDE_CODE_REMOTE=true ...
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
cd "$PROJECT_DIR"

VENV_DIR="$PROJECT_DIR/.venv"

# uv.lock bo'yicha o'rnatadi; o'zgarish bo'lmasa bir zumda tugaydi.
command -v uv >/dev/null 2>&1 || python3 -m pip install --quiet uv
uv sync --frozen --quiet
echo "TezSaver: bog'liqliklar dolzarb (.venv)."

# FFmpeg web sessiyalarida o'rnatilmagan. yt-dlp postprocessing'ini uchdan-uchgacha
# sinash kerak bo'lsa, quyidagi qatorni izohdan chiqaring (sessiya ~1 daqiqa
# kechroq boshlanadi):
# command -v ffmpeg >/dev/null 2>&1 || (apt-get update -qq && apt-get install -y -qq ffmpeg) || true

# Sessiya davomida `.venv` avtomatik ishlatilsin.
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  {
    echo "export VIRTUAL_ENV=\"$VENV_DIR\""
    echo "export PATH=\"$VENV_DIR/bin:\$PATH\""
    echo "export PYTHONPATH=\"$PROJECT_DIR\""
  } >>"$CLAUDE_ENV_FILE"
fi
