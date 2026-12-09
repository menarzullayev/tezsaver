"""Sozlamalar reyestri: tur aylantirish va validatsiya.

Asosiy savol: bitta `SettingSpec` o'z qiymatini to'g'ri o'qiydi, yozadi va
noto'g'ri qiymatni rad etadimi?
"""

from __future__ import annotations

import pytest

from app.modules.settings.domain.registry import (
    CATEGORIES,
    LANGUAGE_CHOICES,
    PLATFORM_CHOICES,
    REGISTRY,
    SettingSpec,
    SettingType,
    get_spec,
    specs_by_category,
)
from app.shared.core.errors import SettingNotRegisteredError, SettingValidationError

pytestmark = pytest.mark.unit


class TestRegistryIntegrity:
    """Reyestrning o'zi izchilmi?"""

    def test_registry_is_not_empty(self) -> None:
        assert REGISTRY, "reyestr bo'sh bo'lmasligi kerak"

    def test_every_key_matches_its_spec(self) -> None:
        for key, spec in REGISTRY.items():
            assert key == spec.key

    def test_every_default_passes_its_own_validation(self) -> None:
        """Boshlang'ich qiymat o'z qoidalariga zid bo'lmasligi kerak."""
        for spec in REGISTRY.values():
            spec.validate(spec.default)

    def test_every_default_survives_round_trip(self) -> None:
        """serialize -> parse aylanishi qiymatni o'zgartirmasligi kerak."""
        for spec in REGISTRY.values():
            assert spec.parse(spec.serialize(spec.default)) == spec.default

    def test_every_key_uses_category_prefix(self) -> None:
        """Kalit `toifa.nom` ko'rinishida bo'lsin — admin UI shunga tayanadi."""
        for key in REGISTRY:
            assert "." in key, f"{key} da toifa prefiksi yo'q"

    def test_descriptions_are_present(self) -> None:
        for spec in REGISTRY.values():
            assert spec.description.strip(), f"{spec.key} uchun tavsif yo'q"

    def test_categories_cover_all_specs(self) -> None:
        covered = {spec.key for category in CATEGORIES for spec in specs_by_category(category)}
        assert covered == set(REGISTRY)

    def test_mutable_default_is_copied_not_shared(self) -> None:
        """Standart ro'yxatni o'zgartirish reyestrga ta'sir qilmasligi kerak."""
        spec = get_spec("platforms.enabled")
        first = spec.copy_default()
        first.append("myspace")
        assert "myspace" not in spec.copy_default()
        assert "myspace" not in spec.default


class TestGetSpec:
    def test_returns_spec_for_known_key(self) -> None:
        assert get_spec("limits.free_daily_downloads").type is SettingType.INT

    def test_raises_for_unknown_key(self) -> None:
        with pytest.raises(SettingNotRegisteredError):
            get_spec("bunday.kalit.yoq")


class TestParsing:
    """Har bir tur uchun matndan qiymatga aylantirish."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [("0", 0), ("7", 7), ("10000", 10_000)],
    )
    def test_int(self, raw: str, expected: int) -> None:
        assert get_spec("limits.free_daily_downloads").parse(raw) == expected

    @pytest.mark.parametrize("raw", ["true", "TRUE", "1", "yes", "on"])
    def test_bool_true_forms(self, raw: str) -> None:
        assert get_spec("cache.enabled").parse(raw) is True

    @pytest.mark.parametrize("raw", ["false", "FALSE", "0", "no", "off"])
    def test_bool_false_forms(self, raw: str) -> None:
        assert get_spec("cache.enabled").parse(raw) is False

    def test_bool_rejects_garbage(self) -> None:
        with pytest.raises(SettingValidationError):
            get_spec("cache.enabled").parse("balki")

    def test_float(self) -> None:
        assert get_spec("limits.rate_limit_seconds").parse("2.5") == 2.5

    def test_list_str_comma_separated(self) -> None:
        assert get_spec("platforms.enabled").parse("youtube, tiktok") == ["youtube", "tiktok"]

    def test_list_str_json_form(self) -> None:
        assert get_spec("platforms.enabled").parse('["youtube","vk"]') == ["youtube", "vk"]

    def test_list_str_empty(self) -> None:
        assert get_spec("platforms.enabled").parse("  ") == []

    def test_list_int(self) -> None:
        assert get_spec("service.admin_ids").parse("1, 2,3") == [1, 2, 3]

    def test_list_int_rejects_non_numeric(self) -> None:
        with pytest.raises(SettingValidationError):
            get_spec("service.admin_ids").parse("1,abc")


class TestValidation:
    """Chegaralar va ruxsat etilgan tanlovlar."""

    def test_below_minimum_rejected(self) -> None:
        with pytest.raises(SettingValidationError, match="kichik bo'lmasligi"):
            get_spec("limits.free_daily_downloads").parse("-1")

    def test_above_maximum_rejected(self) -> None:
        with pytest.raises(SettingValidationError, match="katta bo'lmasligi"):
            get_spec("limits.max_file_size_mb").parse("999999")

    def test_choice_enforced_for_scalar(self) -> None:
        with pytest.raises(SettingValidationError):
            get_spec("ui.default_language").parse("de")

    def test_choice_enforced_for_every_list_item(self) -> None:
        with pytest.raises(SettingValidationError):
            get_spec("platforms.enabled").parse("youtube,myspace")

    def test_valid_choice_accepted(self) -> None:
        assert get_spec("ui.default_language").parse("ru") == "ru"

    def test_wrong_python_type_rejected(self) -> None:
        with pytest.raises(SettingValidationError):
            get_spec("limits.free_daily_downloads").validate("emas raqam")

    def test_boundary_values_accepted(self) -> None:
        """Chegaraning o'zi ruxsat etilgan bo'lishi kerak (inklyuziv)."""
        spec = get_spec("limits.max_file_size_mb")
        assert spec.minimum is not None and spec.maximum is not None
        low, high = int(spec.minimum), int(spec.maximum)
        assert spec.parse(str(low)) == low
        assert spec.parse(str(high)) == high


class TestSerialization:
    def test_bool_serializes_to_lowercase_word(self) -> None:
        assert get_spec("cache.enabled").serialize(True) == "true"
        assert get_spec("cache.enabled").serialize(False) == "false"

    def test_list_serializes_to_comma_separated(self) -> None:
        assert get_spec("platforms.enabled").serialize(["youtube", "vk"]) == "youtube,vk"

    def test_serialize_validates_before_writing(self) -> None:
        """Yaroqsiz qiymat bazaga yozilib qolmasligi kerak."""
        with pytest.raises(SettingValidationError):
            get_spec("platforms.enabled").serialize(["myspace"])

    def test_json_spec_round_trip(self) -> None:
        spec = SettingSpec(
            key="test.json",
            type=SettingType.JSON,
            default={"a": 1},
            category="test",
            description="sinov",
        )
        assert spec.parse(spec.serialize({"b": [1, 2]})) == {"b": [1, 2]}

    def test_json_spec_rejects_broken_json(self) -> None:
        spec = SettingSpec(
            key="test.json",
            type=SettingType.JSON,
            default={},
            category="test",
            description="sinov",
        )
        with pytest.raises(SettingValidationError):
            spec.parse("{buzuq")


class TestDomainInvariants:
    """Loyiha qarorlari reyestrda to'g'ri aks etganmi?"""

    def test_all_seven_platforms_are_offered(self) -> None:
        """ADR-020: yettita platforma rasmiy va'da qilingan."""
        assert set(get_spec("platforms.enabled").default) == set(PLATFORM_CHOICES)
        assert len(PLATFORM_CHOICES) == 7

    def test_three_languages_available(self) -> None:
        """ADR-008: uz + ru + en."""
        assert set(get_spec("ui.available_languages").default) == set(LANGUAGE_CHOICES)

    def test_gate_defaults_to_three_slots(self) -> None:
        """ADR-012."""
        assert get_spec("gate.slots").default == 3

    def test_subscription_cache_is_ten_minutes(self) -> None:
        """ADR: obuna tekshiruvi Redis'da 10 daqiqa."""
        assert get_spec("cache.subscription_ttl_seconds").default == 600

    def test_free_tier_is_limited(self) -> None:
        """ADR-018: bepulda kunlik limit va bitta parallel vazifa."""
        assert get_spec("limits.free_daily_downloads").default > 0
        assert get_spec("limits.free_concurrent_jobs").default == 1

    def test_pro_tier_is_unlimited(self) -> None:
        assert get_spec("limits.pro_daily_downloads").default == 0

    def test_ads_are_not_attached_to_media_by_default(self) -> None:
        """A1 anti-naqsh: reklama media bilan bir xabarda bo'lmasin."""
        assert get_spec("ads.attach_to_media").default is False

    def test_external_payment_page_is_two_level_subdomain(self) -> None:
        """Cloudflare Universal SSL faqat bitta wildcard darajasini qoplaydi."""
        host = get_spec("payments.external_page_url").default.split("://", 1)[1]
        assert host.count(".") == 2, f"{host}: uch darajali subdomen sertifikatsiz qoladi"


class TestRegistryUsage:
    """Reyestr va kod bir-biridan uzoqlashib ketmasligi kerak."""

    @staticmethod
    def _app_source() -> str:

        from app.shared.config.settings import BASE_DIR

        return "\n".join(
            path.read_text(encoding="utf-8") for path in (BASE_DIR / "app").rglob("*.py")
        )

    def test_every_setting_is_used_somewhere(self) -> None:
        """O'lik sozlama — chalg'ituvchi: admin uni o'zgartiradi, hech narsa bo'lmaydi."""
        source = self._app_source()
        unused = sorted(key for key in REGISTRY if f'"{key}"' not in source)
        assert not unused, f"kodda ishlatilmaydigan sozlamalar: {unused}"

    def test_no_numeric_defaults_in_public_service_methods(self) -> None:
        """Ommaviy metodlarning raqamli standart argumentlari sozlamadan olinsin.

        AST orqali tekshiriladi — izohlar, docstring'lar va regex kvantifikatorlari
        chalg'itmasligi uchun. `None` standart qiymat ruxsat etiladi: u
        "sozlamadan ol" degan ma'noni bildiradi.
        """
        import ast

        from app.shared.config.settings import BASE_DIR

        # Vaqt va o'lcham birliklari — bularni sozlamaga chiqarish ortiqcha.
        allowed = {0, 1, 2, 1024, 1_048_576, 1000, 60, 3600, 24}
        offenders: list[str] = []

        # Servis kodi: asl `app/services` to'plami (cache_service, start_screen ko'chgan)
        # va modullarning infrastructure qatlami. Utilitalar va db.py bu tekshiruvga kirmaydi.
        service_paths = [
            BASE_DIR / "app" / "shared" / "core" / "cache_service.py",
            BASE_DIR / "app" / "shared" / "presentation" / "start_screen.py",
            *(BASE_DIR / "app" / "modules").rglob("infrastructure/*.py"),
        ]
        assert service_paths, "servis manbalari topilmadi"
        for path in service_paths:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef):
                    continue
                if node.name.startswith("_"):
                    continue
                defaults = [*node.args.defaults, *node.args.kw_defaults]
                for default in defaults:
                    if (
                        isinstance(default, ast.Constant)
                        and isinstance(default.value, int)
                        and not isinstance(default.value, bool)
                        and default.value not in allowed
                    ):
                        offenders.append(
                            f"{path.name}:{node.lineno} {node.name}() = {default.value}"
                        )

        assert not offenders, "raqamli standart qiymat sozlamadan olinishi kerak:\n" + "\n".join(
            offenders
        )
