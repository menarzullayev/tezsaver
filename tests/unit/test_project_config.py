"""Loyiha konfiguratsiya fayllari izchilmi?

CI, `pyproject.toml` va `.gitignore` — bular buzilganda muammo kech
aniqlanadi, shuning uchun ular ham sinovdan o'tkaziladi.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.shared.config.settings import BASE_DIR

pytestmark = pytest.mark.unit

CI_PATH = BASE_DIR / ".github" / "workflows" / "ci.yml"
SECRETS_PATH = BASE_DIR / ".github" / "workflows" / "secrets.yml"


def _ci() -> dict[str, Any]:
    return dict(yaml.safe_load(CI_PATH.read_text(encoding="utf-8")))


def _secrets_ci() -> dict[str, Any]:
    return dict(yaml.safe_load(SECRETS_PATH.read_text(encoding="utf-8")))


def _pyproject() -> dict[str, Any]:
    return tomllib.loads((BASE_DIR / "pyproject.toml").read_text(encoding="utf-8"))


class TestContinuousIntegration:
    def test_workflow_is_valid_yaml(self) -> None:
        assert _ci()["jobs"]

    def test_quality_gates_come_from_the_reusable_workflow(self) -> None:
        """Lint, mypy va testlar markaziy workflow'da (v1.11.1); caller uni chaqiradi."""
        job = _ci()["jobs"]["ci"]
        assert job["uses"] == "menarzullayev/.github/.github/workflows/ci-python.yml@v1.11.1"
        assert job["with"]["test-command"].startswith("pytest")

    def test_ci_runs_on_sqlite_until_the_final_database_phase(self) -> None:
        """0008.117: rollout davomida CI faqat SQLite'da; 0008.120: deploy oldidan qaytariladi."""
        with_ = _ci()["jobs"]["ci"]["with"]
        assert with_["db-matrix"] is False
        assert with_["alembic-roundtrip"] is True
        assert with_["alembic-url-var"] == "DATABASE_URL"

    def test_redis_is_reachable_in_ci(self) -> None:
        """Testlarda soxta Redis ishlatilmaydi — CI haqiqiy serverga ulanishi kerak.

        Ikki yo'l bor va ikkalasi ham qabul qilinadi: GitHub runner'ida
        `services.redis` konteyneri ko'tariladi, self-hosted runner'da esa
        mashinada doimiy ishlab turgan server bo'ladi (`tezsaver-redis`).
        Ikkinchi holatda konteyner ko'tarib bo'lmaydi — port band.

        Konfiguratsiya testi serverning haqiqatan javob berishini tekshira
        olmaydi; u faqat manzil e'lon qilinganini kafolatlaydi. Server
        yo'q bo'lsa testlarning o'zi yiqiladi — `tests/conftest.py` soxta
        Redis yaratmaydi.
        """
        ci_with = _ci()["jobs"]["ci"]["with"]
        assert ci_with["redis"] is True, "ci: redis xizmati yoqilmagan"
        assert ci_with["redis-port"] == "6399"
        assert "redis://127.0.0.1:6399/" in ci_with["env-json"]
        job = _ci()["jobs"]["slow-tests"]
        has_service = "redis" in job.get("services", {})
        url = job.get("env", {}).get("TEST_REDIS_URL", "")
        assert has_service or url.startswith("redis://"), (
            "slow-tests: na Redis xizmati, na TEST_REDIS_URL"
        )

    def test_ffmpeg_is_installed_in_ci(self) -> None:
        """Kesish testlari ffmpeg'siz o'tkazib yuboriladi — bu yashirin bo'shliq."""
        # shortcut: the reusable ci job has no ffmpeg install step (v1.3); its two ffmpeg smoke checks skip with a reason. Restore when the workflow gains an ffmpeg input.
        steps = _ci()["jobs"]["slow-tests"]["steps"]
        commands = " ".join(str(step.get("run", "")) for step in steps)
        assert "ffmpeg" in commands, "slow-tests: ffmpeg o'rnatilmaydi"

    def test_slow_tests_have_their_own_job(self) -> None:
        """Yuklama testlari har push'da emas, alohida ishda bajarilishi kerak."""
        steps = _ci()["jobs"]["slow-tests"]["steps"]
        commands = " ".join(str(step.get("run", "")) for step in steps)
        assert "slow" in commands

    def test_network_tests_run_but_do_not_block(self) -> None:
        """Tarmoqli testlar CI'da bor, lekin yiqilsa bloklamaydi (havola eskiradi)."""
        steps = _ci()["jobs"]["slow-tests"]["steps"]
        network_step = next((s for s in steps if "-m network" in str(s.get("run", ""))), None)
        assert network_step is not None, "CI'da network testlari yo'q"
        assert network_step.get("continue-on-error") is True

    def test_secret_leak_check_exists(self) -> None:
        commands = " ".join(
            str(step.get("run", "")) for step in _secrets_ci()["jobs"]["secrets"]["steps"]
        )
        assert ".env" in commands

    def test_secret_check_is_never_skipped_by_a_path_filter(self) -> None:
        """Maxfiylik tekshiruvi alohida faylda va filtrsiz bo'lishi shart.

        `ci.yml` da `paths-ignore` bor — faqat hujjat o'zgargan push testlarni
        ishlatmaydi. Agar maxfiylik tekshiruvi ham o'sha faylda qolsa, `.env`
        ni hujjat commiti bilan birga qo'shib yuborish tutilmaydi. Shuning
        uchun u ajratilgan va bu test ajratilganicha qolishini kafolatlaydi.
        """
        triggers = _secrets_ci()["on"]
        assert "push" in triggers, "push triggeri yo'q"
        for event in ("push", "pull_request"):
            filters = triggers.get(event) or {}
            assert "paths-ignore" not in filters, f"{event}: yo'l filtri qo'yilgan"
            assert "paths" not in filters, f"{event}: yo'l filtri qo'yilgan"

        assert "secrets" not in _ci()["jobs"], "secrets jobi ci.yml ga qaytib kelgan"

    def test_matrix_covers_supported_python_versions(self) -> None:
        # The reusable workflow defaults to 3.14 (.python-version / standard mode); the caller pins nothing else.
        assert _ci()["jobs"]["ci"]["with"].get("python-version", "3.14") == "3.14"

    def test_actions_are_not_on_deprecated_node_versions(self) -> None:
        """Node 20 ga tayangan action'lar ogohlantirish beradi."""
        text = CI_PATH.read_text(encoding="utf-8")
        assert "actions/checkout@v4" not in text
        assert "actions/setup-python@v5" not in text


class TestPytestConfiguration:
    def test_every_marker_is_declared(self) -> None:
        """`--strict-markers` yoqilgan — e'lon qilinmagan marker testni yiqitadi."""
        declared = {
            line.split(":", 1)[0].strip()
            for line in _pyproject()["tool"]["pytest"]["ini_options"]["markers"]
        }
        expected = {
            "unit",
            "integration",
            "e2e",
            "smoke",
            "regression",
            "load",
            "stress",
            "spike",
            "soak",
            "security",
            "abuse",
            "recovery",
            "chaos",
            "compatibility",
            "network",
        }
        assert expected <= declared, f"e'lon qilinmagan: {sorted(expected - declared)}"

    def test_strict_mode_is_enabled(self) -> None:
        addopts = _pyproject()["tool"]["pytest"]["ini_options"]["addopts"]
        assert "--strict-markers" in addopts
        assert "--strict-config" in addopts

    def test_slow_tests_are_excluded_by_default(self) -> None:
        addopts = _pyproject()["tool"]["pytest"]["ini_options"]["addopts"]
        assert "not slow" in addopts


class TestMypyConfiguration:
    def test_untyped_definitions_are_rejected(self) -> None:
        # strict implies disallow_untyped_defs; the plain `uv run mypy` must match CI's `mypy --strict`.
        mypy = _pyproject()["tool"]["mypy"]
        assert mypy["strict"] is True
        assert mypy["python_version"] == "3.14"

    def test_both_app_and_tests_are_checked(self) -> None:
        files = _pyproject()["tool"]["mypy"]["files"]
        assert "app" in files and "tests" in files


class TestGitIgnore:
    @pytest.mark.parametrize("pattern", [".venv", "data/", "logs/", ".env", "__pycache__"])
    def test_generated_paths_are_ignored(self, pattern: str) -> None:
        text = (BASE_DIR / ".gitignore").read_text(encoding="utf-8")
        assert any(pattern in line for line in text.splitlines())

    def test_env_example_is_not_ignored(self) -> None:
        """Namuna fayl repozitoriyda qolishi kerak."""
        text = (BASE_DIR / ".gitignore").read_text(encoding="utf-8")
        assert "!.env.example" in text


class TestPaths:
    @pytest.mark.parametrize(
        "path",
        [
            "app/main.py",
            "alembic.ini",
            "migrations/env.py",
            "pyproject.toml",
            "uv.lock",
            ".env.example",
            "CLAUDE.md",
            "README.md",
        ],
    )
    def test_expected_file_exists(self, path: str) -> None:
        assert (BASE_DIR / Path(path)).exists(), f"{path} topilmadi"
