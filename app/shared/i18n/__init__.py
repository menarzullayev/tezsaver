"""Ko'p tillilik.

`Translator` bu yerdan ataylab eksport qilinmaydi. U `SettingsService` ga
tayanadi, o'sha esa `app.modules.settings.domain.registry` ni import qiladi — reyestr esa
qo'llab-quvvatlanadigan tillar ro'yxatini katalogdan oladi. Paket `__init__`
tarjimonni tortsa, `import app.modules.settings.domain.registry` halqaga tushadi.

Katalogning o'zi ilovadan hech nima import qilmaydi, shuning uchun u xavfsiz.
Tarjimon kerak bo'lsa to'g'ridan-to'g'ri: `from app.shared.i18n.translator import
Translator` — kod bazasidagi 32 ta import allaqachon shunday qilingan.
"""

from app.shared.i18n.catalog import CATALOG, FALLBACK_LANGUAGE

__all__ = ["CATALOG", "FALLBACK_LANGUAGE"]
