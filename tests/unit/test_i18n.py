"""Tarjima katalogi va tarjimon."""

from __future__ import annotations

import html
import re
import string
from typing import ClassVar

import pytest
import structlog

from app.modules.download.presentation.handlers import _quoted_caption, _titled_caption
from app.modules.settings.domain.registry import get_spec
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.i18n.catalog import CATALOG, FALLBACK_LANGUAGE
from app.shared.i18n.custom_emoji import decorate
from app.shared.i18n.translator import BoundTranslator, Translator

pytestmark = pytest.mark.unit


class TestCatalogIntegrity:
    """Katalogning o'zi izchilmi?"""

    def test_every_language_has_a_distinct_button_label(self) -> None:
        """`lang.name` — til tanlash tugmasidagi yagona matn.

        Yangi til qo'shishning odatiy yo'li — mavjud blokni nusxalash.
        Shunda `lang.name` ni almashtirishni unutish oson: ro'yxatda ikkita
        bir xil tugma paydo bo'ladi va qaysi biri ekanini bilib bo'lmaydi.
        """
        names = {code: entries["lang.name"].strip() for code, entries in CATALOG.items()}
        empty = [code for code, name in names.items() if not name]
        assert not empty, f"nomsiz til: {empty}"
        assert len(set(names.values())) == len(names), f"takrorlangan nom: {names}"

    def test_no_word_mixes_cyrillic_and_latin(self) -> None:
        """So'z ichida ikkala alifbo — har doim yozuv xatosi.

        Tojikcha blok qo'shilganda "Karusel" so'zining yarmi kirill, yarmi
        lotin bo'lib qoldi: klaviatura almashmay qolgan. Ko'z bilan topib
        bo'lmaydi — kirill va lotin `a`, `c`, `o`, `p` bir xil ko'rinadi.
        So'zlar orasidagi lotin (`Instagram`, `Stars`) tegilmaydi: faqat
        so'z ICHIDAGI aralashuv qidiriladi.
        """
        mixed = re.compile(r"[\u0400-\u04ff]+[a-zA-Z]+|[a-zA-Z]+[\u0400-\u04ff]+")
        found = [
            f"{language}/{key}: {match.group(0)}"
            for language, entries in CATALOG.items()
            for key, value in entries.items()
            for match in mixed.finditer(value)
        ]
        assert not found, f"alifbolar aralashgan: {found}"

    #: Zaxira til bilan aynan bir xil bo'lishi HAQLI kalitlar.
    #:
    #: Har biriga sabab yozilgan. Ro'yxatda yo'q har qanday nusxa —
    #: tarjima qilinmagan matn, ya'ni test yiqiladi. Yangi til qo'shishda
    #: eng oson xato aynan shu: blok nusxalanadi, bir nechta qator
    #: tarjimasiz qoladi va hech qanday belgi bermaydi.
    UNTRANSLATED_BY_DESIGN: ClassVar[dict[str, str]] = {
        "pay.stars_title": "brend nomi",
        "start.tier_pro": "brend nomi",
        "start.tier_free": "qisqa atama, ruscha interfeyslarda ham odatiy",
        "start.tier_admin": "qisqa atama",
        "admin.panel": "inglizchada ayni matn",
        "admin.bc_btn_test": "inglizchada ayni matn",
        "admin.bc_btn_export": "fayl formati nomi",
        "admin.broadcast_draft_saved": "inglizchada ayni matn",
        "paid.quality_button": "faqat parametr va belgi",
    }

    def test_nothing_is_left_untranslated(self) -> None:
        """Kalit borligi tarjima qilinganini bildirmaydi.

        Qolgan testlar kalitlar to'liqligini kafolatlaydi, matn boshqacha
        ekanini emas. Ya'ni o'zbekcha matnni to'rt blokka nusxalasa ham
        hammasi yashil bo'lardi.

        Faqat ma'noli matn tekshiriladi: `{quality} · {size}` kabi qatorda
        tarjima qiladigan narsaning o'zi yo'q.
        """
        meaningful = re.compile(r"[^\W\d_]{3,}")
        base = CATALOG[FALLBACK_LANGUAGE]
        copied: list[str] = []
        for language, entries in CATALOG.items():
            if language == FALLBACK_LANGUAGE:
                continue
            for key, value in entries.items():
                if key in self.UNTRANSLATED_BY_DESIGN or value != base[key]:
                    continue
                if meaningful.search(re.sub(r"<[^>]+>|\{[^}]+\}", "", value)):
                    copied.append(f"{language}/{key}: {value!r}")
        assert not copied, (
            "zaxira til bilan bir xil — tarjima qilinmagan yoki "
            f"UNTRANSLATED_BY_DESIGN ga sabab bilan qo'shilishi kerak: {copied}"
        )

    def test_fallback_language_exists(self) -> None:
        assert FALLBACK_LANGUAGE in CATALOG

    def test_all_languages_have_the_same_keys(self) -> None:
        """Bir tilda bor kalit boshqasida yo'q bo'lishi — eng keng tarqalgan xato."""
        reference = set(CATALOG[FALLBACK_LANGUAGE])
        for language, entries in CATALOG.items():
            missing = reference - set(entries)
            extra = set(entries) - reference
            assert not missing, f"{language}: yetishmayotgan kalitlar {sorted(missing)}"
            assert not extra, f"{language}: ortiqcha kalitlar {sorted(extra)}"

    def test_placeholders_match_across_languages(self) -> None:
        """`{name}` kabi parametrlar barcha tillarda bir xil bo'lishi shart."""
        for key, template in CATALOG[FALLBACK_LANGUAGE].items():
            expected = _placeholders(template)
            for language, entries in CATALOG.items():
                actual = _placeholders(entries[key])
                assert actual == expected, (
                    f"{language}/{key}: parametrlar mos emas {actual} != {expected}"
                )

    def test_no_empty_translations(self) -> None:
        for language, entries in CATALOG.items():
            for key, value in entries.items():
                assert value.strip(), f"{language}/{key} bo'sh"

    def test_html_tags_are_balanced(self) -> None:
        """Telegram HTML rejimida yopilmagan teg xabarni butunlay yiqitadi."""
        for language, entries in CATALOG.items():
            for key, value in entries.items():
                for tag in ("b", "i", "code", "pre", "u", "s"):
                    opens = len(re.findall(rf"<{tag}>", value))
                    closes = len(re.findall(rf"</{tag}>", value))
                    assert opens == closes, f"{language}/{key}: <{tag}> yopilmagan"

    def test_error_keys_exist_for_every_exception(self) -> None:
        """Har bir xatolik sinfining `message_key` si katalogda bo'lishi shart."""
        import inspect

        from app.shared.core import errors

        for _, obj in inspect.getmembers(errors, inspect.isclass):
            if issubclass(obj, errors.TezSaverError) and obj is not errors.TezSaverError:
                assert obj.message_key in CATALOG[FALLBACK_LANGUAGE], (
                    f"{obj.__name__}.message_key '{obj.message_key}' katalogda yo'q"
                )


class TestResolution:
    async def test_prefers_saved_user_language(self, settings_service: SettingsService) -> None:
        translator = Translator(settings_service)
        assert await translator.resolve(user_language="ru", client_language="en") == "ru"

    async def test_follows_the_telegram_language_when_nothing_was_chosen(
        self, settings_service: SettingsService
    ) -> None:
        """Tanlov yo'q joyda klient tili eng yaxshi ma'lumot.

        `/start` tilni so'raydi, lekin til so'ralmaydigan yo'llar ham bor:
        guruh, inline rejim, to'g'ridan-to'g'ri tashlangan havola. U yerda
        tanlov bilan raqobat yo'q — ruscha klientga o'zbekcha javob berish
        shunchaki yomonroq.
        """
        translator = Translator(settings_service)
        assert await translator.resolve(user_language=None, client_language="en") == "en"

    async def test_falls_back_to_default_when_following_is_disabled(
        self, settings_service: SettingsService
    ) -> None:
        """Admin o'chirsa bot bitta ovozda gapiradi."""
        translator = Translator(settings_service)
        await settings_service.set("ui.follow_client_language", False)
        assert await translator.resolve(user_language=None, client_language="en") == "uz"

    async def test_strips_region_from_client_language(
        self, settings_service: SettingsService
    ) -> None:
        translator = Translator(settings_service)
        await settings_service.set("ui.follow_client_language", True)
        assert await translator.resolve(client_language="ru-RU") == "ru"

    async def test_saved_choice_always_wins(self, settings_service: SettingsService) -> None:
        """Foydalanuvchi o'zi tanlagan til hech qanday sozlamaga bo'ysunmaydi."""
        translator = Translator(settings_service)
        assert await translator.resolve(user_language="ru", client_language="en") == "ru"

    async def test_falls_back_to_configured_default(
        self, settings_service: SettingsService
    ) -> None:
        translator = Translator(settings_service)
        await settings_service.set("ui.default_language", "en")
        assert await translator.resolve(user_language=None, client_language="de") == "en"

    async def test_unavailable_language_is_ignored(self, settings_service: SettingsService) -> None:
        """Admin tilni ro'yxatdan olsa, u darhol tanlanmay qolishi kerak."""
        translator = Translator(settings_service)
        await settings_service.set("ui.available_languages", ["uz"])
        assert await translator.resolve(user_language="ru") == "uz"

    async def test_available_reflects_settings(self, settings_service: SettingsService) -> None:
        translator = Translator(settings_service)
        await settings_service.set("ui.available_languages", ["uz", "en"])
        assert await translator.available() == ["uz", "en"]


class TestLookup:
    def test_returns_text_for_known_key(self, settings_service: SettingsService) -> None:
        translator = Translator(settings_service)
        assert translator.get("common.yes", "uz") == CATALOG["uz"]["common.yes"]

    def test_substitutes_parameters(self, settings_service: SettingsService) -> None:
        translator = Translator(settings_service)
        text = translator.get(
            "start.greeting",
            "uz",
            name="Ali",
            account_line="",
            demo_url="https://youtu.be/x",
            platforms="YouTube",
            platforms_coming="",
            extras="",
            status="",
        )
        assert "Ali" in text
        assert "{name}" not in text

    def test_unknown_language_uses_fallback(self, settings_service: SettingsService) -> None:
        translator = Translator(settings_service)
        assert translator.get("common.yes", "de") == CATALOG[FALLBACK_LANGUAGE]["common.yes"]

    def test_unknown_key_returns_the_key(self, settings_service: SettingsService) -> None:
        translator = Translator(settings_service)
        assert translator.get("yoq.kalit", "uz") == "yoq.kalit"

    def test_missing_parameter_does_not_raise(self, settings_service: SettingsService) -> None:
        """Parametr berilmasa ham xabar ketishi kerak — bo'sh qolmasin."""
        translator = Translator(settings_service)
        result = translator.get("start.greeting", "uz", name="Ali")
        assert result

    def test_unfilled_placeholder_is_logged(self, settings_service: SettingsService) -> None:
        """Handler parametr bermasa shablon jimgina o'z holicha ketardi.

        `/help` aynan shu yo'ldan `{platforms}` so'zini foydalanuvchiga
        ko'rsatgan edi — endi hech bo'lmasa logda ko'rinadi.
        """
        translator = Translator(settings_service)
        with structlog.testing.capture_logs() as captured:
            result = translator.get("start.greeting", "uz")
        records = [str(entry) for entry in captured if entry["log_level"] == "warning"]

        assert "{platforms}" in result, "matn baribir ketishi kerak"
        assert any("platforms" in line for line in records)

    async def test_bound_translator_is_callable(self, settings_service: SettingsService) -> None:
        translator = Translator(settings_service)
        t = await translator.for_user(user_language="en")
        assert t.language == "en"
        assert t("common.yes") == CATALOG["en"]["common.yes"]


class TestRegistryAlignment:
    def test_registry_languages_match_catalog(self) -> None:
        spec = get_spec("ui.available_languages")
        assert spec.choices is not None
        assert set(spec.choices) == set(CATALOG)

    def test_default_language_is_translatable(self) -> None:
        assert get_spec("ui.default_language").default in CATALOG


def _placeholders(template: str) -> set[str]:
    """Shablondagi `{nom}` parametrlari to'plami."""
    return {
        name
        for _, name, _, _ in string.Formatter().parse(template)
        if name is not None and name != ""
    }


class TestTitledCaption:
    """Yuborilgan fayl caption'i: sarlavha + brend qatori.

    Ilgari caption faqat brend qatoridan iborat edi — foydalanuvchi nima
    yuklaganini matndan ko'rmasdi. Sarlavha manbadan keladi, ya'ni ishonchsiz
    matn: HTML sifatida yuborilgani uchun ekranlanishi shart.
    """

    BRAND = "📥 @TezSaver_Bot orqali yuklandi"

    def _caption(self, translator: Translator, title: str) -> str:
        bound = BoundTranslator(translator, "uz")
        return _titled_caption(bound, title, "TezSaver_Bot", self.BRAND)

    def test_puts_the_title_first(self, settings_service: SettingsService) -> None:
        caption = self._caption(Translator(settings_service), "Million jamoasi")
        assert caption.startswith("<b>Million jamoasi</b>")
        assert self.BRAND in caption

    def test_escapes_html_from_the_source(self, settings_service: SettingsService) -> None:
        """Manba nomidagi `<b>` teg emas, oddiy matn bo'lib ko'rinishi kerak."""
        caption = self._caption(Translator(settings_service), "<b>qalin</b> & <script>")
        assert "&lt;b&gt;qalin&lt;/b&gt; &amp; &lt;script&gt;" in caption
        assert "<script>" not in caption

    def test_falls_back_to_the_brand_line(self, settings_service: SettingsService) -> None:
        translator = Translator(settings_service)
        assert self._caption(translator, "") == self.BRAND
        assert self._caption(translator, "   ") == self.BRAND

    def test_truncates_to_the_telegram_limit(self, settings_service: SettingsService) -> None:
        caption = self._caption(Translator(settings_service), "A" * 4000)
        assert len(caption) <= 1024
        assert caption.endswith(self.BRAND)
        assert "…" in caption


class TestSponsorLineInCaption:
    """`ads.attach_to_media` yoqilganda caption'ga homiy qatori qo'shiladi."""

    BRAND = "📥 @TezSaver_Bot orqali yuklandi"
    SPONSOR = '🤝 Homiy: <a href="https://t.me/+abc">Kanal</a>'

    def _caption(self, translator: Translator, title: str, *, sponsor: str = "") -> str:
        bound = BoundTranslator(translator, "uz")
        return _titled_caption(bound, title, "TezSaver_Bot", self.BRAND, tail=sponsor)

    def test_sponsor_goes_after_the_brand_line(self, settings_service: SettingsService) -> None:
        caption = self._caption(Translator(settings_service), "Kino", sponsor=self.SPONSOR)
        assert caption.endswith(self.SPONSOR)
        assert self.BRAND in caption
        assert "<b>Kino</b>" in caption

    def test_sponsor_survives_when_there_is_no_title(
        self, settings_service: SettingsService
    ) -> None:
        caption = self._caption(Translator(settings_service), "", sponsor=self.SPONSOR)
        assert caption == f"{self.BRAND}\n\n{self.SPONSOR}"

    def test_title_is_cut_not_the_sponsor(self, settings_service: SettingsService) -> None:
        """Homiy to'lagan, sarlavha esa bepul — chegaraga sarlavha bo'sh keladi."""
        caption = self._caption(Translator(settings_service), "A" * 4000, sponsor=self.SPONSOR)
        assert len(caption) <= 1024
        assert caption.endswith(self.SPONSOR), "homiy qatori kesilib qolgan"
        assert "…" in caption

    def test_absent_sponsor_changes_nothing(self, settings_service: SettingsService) -> None:
        translator = Translator(settings_service)
        assert self._caption(translator, "Kino") == self._caption(translator, "Kino", sponsor="")


def _shown(caption: str) -> int:
    """Telegram sanaydigan uzunlik: teglarsiz, HTML belgilari ochilgan holda."""
    return len(html.unescape(re.sub(r"<[^>]+>", "", caption)))


class TestQuotedCaption:
    """Instagram posti: to'liq matn yig'iladigan iqtibos ichida (2026-09-11 qarori).

    Post matni caption'ni 1024 belgigacha to'ldiradi, shuning uchun chegara
    Telegram sanaganidek o'lchanadi — tdlib `utf8_length`: teglarsiz, kod
    nuqtalarida. Bir belgi ortiqcha bo'lsa butun yuborish yiqiladi.
    """

    BRAND = "📥 @TezSaver_Bot orqali yuklandi"
    META = "❤️ 25 · 💬 7 · @collabwithcreator.in \u00d7 @apeitnow.official"
    TAIL = '🏷 Homiy: <a href="https://t.me/+abc">Kanal</a>\n\n⚠️ Birinchi 20 tasi olindi'

    def _caption(
        self,
        settings_service: SettingsService,
        text: str,
        *,
        meta: str | None = META,
        tail: str = "",
    ) -> str:
        bound = BoundTranslator(Translator(settings_service), "uz")
        return _quoted_caption(bound, text, "TezSaver_Bot", self.BRAND, meta=meta, tail=tail)

    def test_full_text_goes_into_an_expandable_quote(
        self, settings_service: SettingsService
    ) -> None:
        text = "A new collaboration. A bigger impact. 🚀\n\nWe're excited to welcome Apelabs"
        caption = self._caption(settings_service, text)
        assert caption == (
            f"<blockquote expandable>{html.escape(text, quote=False)}</blockquote>"
            f"\n{self.META}\n\n{self.BRAND}"
        )

    def test_a_long_post_fills_the_limit_exactly(self, settings_service: SettingsService) -> None:
        """Teglar sanalmaydi, `&amp;` bitta belgi — joy behuda yo'qolmaydi."""
        caption = self._caption(settings_service, "Salom & xayr <b> " * 200, tail=self.TAIL)
        assert 1020 <= _shown(caption) <= 1024, _shown(caption)
        assert "…</blockquote>" in caption
        assert caption.endswith(self.TAIL)

    def test_emoji_decoration_cannot_push_it_over(self, settings_service: SettingsService) -> None:
        """`→` bezalganda `➡️` (ikki belgi) bo'lardi — iqtibos bezalmaydi."""
        caption = self._caption(settings_service, "💡 → ✓ " * 400, tail=self.TAIL)
        decorated = decorate(caption)
        assert _shown(decorated) <= 1024, _shown(decorated)
        quote = caption.split("</blockquote>")[0]
        assert decorated.startswith(quote), "muallif matni o'zgarib qoldi"

    def test_links_in_the_post_are_not_clickable(self, settings_service: SettingsService) -> None:
        caption = self._caption(settings_service, "Buyurtma: https://evil.example/pay")
        assert "<code>https://evil.example/pay</code>" in caption
        assert "<a " not in caption

    def test_html_from_the_post_is_escaped(self, settings_service: SettingsService) -> None:
        caption = self._caption(settings_service, "<script>alert(1)</script> & co")
        assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; co" in caption
        assert "<script>" not in caption

    def test_a_post_without_text_has_no_empty_quote(
        self, settings_service: SettingsService
    ) -> None:
        for text in ("", "   \n  "):
            caption = self._caption(settings_service, text)
            assert "blockquote" not in caption
            assert self.META in caption
            assert caption.endswith(self.BRAND)
