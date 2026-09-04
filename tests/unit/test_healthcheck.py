"""Kunlik salomatlik tekshiruvining sof mantiqi.

Tarmoqqa chiqmaydi: versiya solishtirish va xabar matni sinaladi. Haqiqiy
tekshiruvlar (`pytest -m network`, PyPI, systemd) skriptning o'zida, tarmoqli
toifada bajariladi.
"""

from __future__ import annotations

import pytest

from scripts.healthcheck import Health, build_report, is_newer

pytestmark = pytest.mark.unit


class TestVersionComparison:
    def test_newer_release_is_detected(self) -> None:
        assert is_newer("2026.9.1", "2026.8.19")

    def test_same_version_is_not_newer(self) -> None:
        assert not is_newer("2026.8.19", "2026.8.19")

    def test_older_release_is_not_newer(self) -> None:
        assert not is_newer("2026.7.4", "2026.8.19")

    def test_double_digit_month_beats_single(self) -> None:
        """Asosiy nuqta: leksik solishtirishda `2026.10.1` kichik chiqardi."""
        assert is_newer("2026.10.1", "2026.8.19")

    def test_leading_zero_is_equivalent(self) -> None:
        """yt-dlp o'zini `2026.08.19`, PyPI `2026.8.19` deb ataydi."""
        assert not is_newer("2026.8.19", "2026.08.19")
        assert not is_newer("2026.08.19", "2026.8.19")

    def test_new_year_beats_old(self) -> None:
        assert is_newer("2027.1.1", "2026.12.31")

    def test_suffix_does_not_crash(self) -> None:
        """`2021.1.24.post1` kabi qo'shimchalar yiqitmasligi kerak."""
        assert is_newer("2026.9.1", "2026.8.19.post1")


class TestReport:
    def test_healthy_report_has_no_problem_marker(self) -> None:
        text = build_report(Health())
        assert "✅" in text
        assert "⚠️" not in text

    def test_problems_are_listed(self) -> None:
        health = Health(problems=["yt-dlp eskirgan", "testlar yiqildi"])
        text = build_report(health)
        assert "⚠️" in text
        assert "yt-dlp eskirgan" in text
        assert "testlar yiqildi" in text

    def test_notes_appear_even_when_healthy(self) -> None:
        text = build_report(Health(notes=["yt-dlp dolzarb (2026.8.19)"]))
        assert "✅" in text
        assert "2026.8.19" in text

    def test_report_is_plain_text(self) -> None:
        """HTML sifatida yuborilmaydi — teg bo'lmasligi kerak."""
        health = Health(problems=["<b>xato</b> & boshqa"], notes=["izoh"])
        text = build_report(health)
        assert "parse_mode" not in text
        assert text.count("\n") > 0

    def test_empty_health_is_healthy(self) -> None:
        assert Health().healthy

    def test_any_problem_makes_it_unhealthy(self) -> None:
        assert not Health(problems=["bitta"]).healthy

    def test_notes_alone_stay_healthy(self) -> None:
        assert Health(notes=["shunchaki izoh"]).healthy
