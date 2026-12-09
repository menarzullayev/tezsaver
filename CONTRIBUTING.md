# Hissa qo'shish

1. Issue yoki muhokama bilan boshlang (katta o'zgarishlar uchun).
2. Branch: `feat/`, `fix/`, `chore/`, `docs/` prefiksi bilan; commit'lar Conventional Commits
   uslubida (`feat(...)`, `fix(...)`).
3. Tekshiruv (lokal): `uv sync --all-groups`, `uv run ruff check .`, `uv run ruff format --check .`,
   `uv run mypy`, `uv run pytest -q`. Lint qarzi (`type: ignore`, `noqa`) ko'paymasligi kerak.
4. Matn qo'shish: `app/shared/i18n/locales/<til>/bot.ftl` — to'rt tilda bir xil kalit
   (`AGENTS.md`).
5. PR: testlar avval yiqiladigan qilib yozilgan bo'lsa, yaxshi; PR body'da tekshiruv natijasi.
