"""A/B taqsimoti va g'olibni tanlash.

Reklama daromadning ikkinchi ustuni. Bu mantiq noto'g'ri bo'lsa
kampaniyaning YOMONROQ varianti butun auditoriyaga ketadi va buni hech
narsa ko'rsatmaydi — natija baribir "yuborildi" bo'ladi.

`BroadcastEngine` ning bu qismlari sof funksiya, ya'ni bazasiz
sinaladi.
"""

from __future__ import annotations

from typing import cast

import pytest

from app.modules.broadcast.infrastructure.model import BroadcastCampaign, ContentType
from app.modules.broadcast.infrastructure.pipeline.engine import BroadcastEngine

pytestmark = pytest.mark.unit


def _campaign(**kwargs: object) -> BroadcastCampaign:
    defaults: dict[str, object] = {
        "created_by_tg_id": 1,
        "content_type": ContentType.TEXT,
        "content_text": "asos",
        "segment_json": "{}",
    }
    return BroadcastCampaign(**(defaults | kwargs))


class TestVariantChoice:
    def test_without_ab_the_base_text_goes_out(self) -> None:
        text, variant = BroadcastEngine._resolve_content(
            cast(BroadcastEngine, None),  # `self` ishlatilmaydi
            _campaign(variant_a_text="A", variant_b_text="B"),
            index=0,
            sample_size=10,
            ab_phase=False,
            ab_counts={"a": 0, "b": 0},
        )
        assert text == "asos"
        assert variant is None

    def test_inside_the_sample_a_variant_is_picked_and_counted(self) -> None:
        counts = {"a": 0, "b": 0}
        for index in range(20):
            text, variant = BroadcastEngine._resolve_content(
                cast(BroadcastEngine, None),
                _campaign(variant_a_text="A", variant_b_text="B"),
                index=index,
                sample_size=20,
                ab_phase=True,
                ab_counts=counts,
            )
            assert variant in ("a", "b")
            assert text in ("A", "B")
        assert counts["a"] + counts["b"] == 20, counts

    def test_outside_the_sample_everyone_gets_the_winner(self) -> None:
        """G'olib aniqlangach qolganlarga faqat o'sha ketadi."""
        text, variant = BroadcastEngine._resolve_content(
            cast(BroadcastEngine, None),
            _campaign(variant_a_text="A", variant_b_text="B", ab_winner="b"),
            index=999,
            sample_size=10,
            ab_phase=True,
            ab_counts={"a": 5, "b": 5},
        )
        assert (text, variant) == ("B", "b")

    def test_an_empty_variant_falls_back_to_the_base_text(self) -> None:
        """Admin faqat bitta variant yozgan bo'lsa bo'sh xabar ketmasligi kerak."""
        text, _ = BroadcastEngine._resolve_content(
            cast(BroadcastEngine, None),
            _campaign(variant_a_text=None, variant_b_text="B", ab_winner="a"),
            index=0,
            sample_size=10,
            ab_phase=True,
            ab_counts={"a": 0, "b": 0},
        )
        assert text == "asos"


class TestWinnerChoice:
    @pytest.mark.parametrize(
        ("clicks", "expected"),
        [({"a": 10, "b": 3}, "a"), ({"a": 3, "b": 10}, "b")],
    )
    def test_more_clicks_wins(self, clicks: dict[str, int], expected: str) -> None:
        assert BroadcastEngine._pick_ab_winner({"a": 50, "b": 50}, clicks) == expected

    def test_a_tie_on_clicks_goes_to_the_larger_sample(self) -> None:
        """Teng bosishda kattaroq namuna ishonchliroq."""
        assert BroadcastEngine._pick_ab_winner({"a": 10, "b": 90}, {"a": 5, "b": 5}) == "b"

    def test_a_full_tie_picks_a(self) -> None:
        """Hech qanday farq bo'lmasa ham qaror qabul qilinishi SHART.

        Aks holda g'olib `None` bo'lib qolardi va qolgan auditoriya
        umuman xabar olmasdi.
        """
        assert BroadcastEngine._pick_ab_winner({"a": 50, "b": 50}, {"a": 0, "b": 0}) == "a"

    def test_zero_clicks_still_yields_a_winner(self) -> None:
        assert BroadcastEngine._pick_ab_winner({"a": 0, "b": 0}, {"a": 0, "b": 0}) in ("a", "b")
