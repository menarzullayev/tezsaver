"""`vulture` uchun ruxsat ro'yxati — chaqirilmaganday ko'rinadigan, lekin
haqiqatan kerak bo'lgan nomlar.

Ikki toifadan iborat:

* **Freymvork ilgaklari** — pydantic validatorlari, SQLAlchemy ustunlari,
  dunder metodlar. Ularni kod emas, kutubxona chaqiradi.
* **Faqat testlar ishlatadigan API** — `vulture` `app/` ni skanerlaydi,
  shuning uchun test-only metodlar ham "o'lik" ko'rinadi. Ular sinaladi,
  ya'ni yetib bo'ladigan kod.

Bu fayl generatsiya qilingan (`vulture app/ --make-whitelist`), lekin
QO'LDA ham tahrirlanadi: yangi nom qo'shishdan oldin u haqiqatan kerakmi
degan savolga javob bering. 2026-09-10 da shu tekshiruv ikkita chinakam
o'lik narsani ochdi — eskirgan `audience_for_campaign` va hech qachon
ulanmagan `SubscriptionRequiredError`.
"""

requires_restart  # unused variable (app/modules/settings/domain/registry.py:53)
model_config  # unused variable (app/shared/config/settings.py:46)
DB_SYNC_URL  # unused variable (app/shared/config/settings.py:86)
_._require_real_token  # unused method (app/shared/config/settings.py:130)
_._parse_admin_ids  # unused method (app/shared/config/settings.py:146)
_._prepare_directories  # unused method (app/shared/config/settings.py:184)
_._disable_unsafe_flags_in_production  # unused method (app/shared/config/settings.py:191)
__getattr__  # unused function (app/shared/config/settings.py:336)
RICK_ROLL_MEDIA_ID  # unused variable (app/constants.py:7)
__call__  # unused function (app/shared/i18n/translator.py:108)
updated_at  # unused variable (app/shared/core/orm.py:46)
PAUSED  # unused variable (app/modules/broadcast/infrastructure/model.py:18)
BLOCKED  # unused variable (app/modules/broadcast/infrastructure/model.py:34)
AB_VARIANT  # unused variable (app/modules/broadcast/infrastructure/model.py:36)
NO_DOWNLOAD_HOURS  # unused variable (app/modules/broadcast/infrastructure/model.py:48)
LIMIT_REACHED  # unused variable (app/modules/broadcast/infrastructure/model.py:49)
started_at  # unused variable (app/modules/broadcast/infrastructure/model.py:97)
finished_at  # unused variable (app/modules/broadcast/infrastructure/model.py:98)
campaign_template_id  # unused variable (app/modules/broadcast/infrastructure/model.py:158)
last_run_at  # unused variable (app/modules/broadcast/infrastructure/model.py:162)
duration_ms  # unused variable (app/modules/download/infrastructure/model.py:66)
finished_at  # unused variable (app/modules/download/infrastructure/model.py:67)
CLICK  # unused variable (app/modules/payments/infrastructure/model.py:16)
PAYME  # unused variable (app/modules/payments/infrastructure/model.py:17)
SPONSOR_PLACEMENT  # unused variable (app/modules/payments/infrastructure/model.py:31)
reviewed_by  # unused variable (app/modules/payments/infrastructure/model.py:78)
reviewed_at  # unused variable (app/modules/payments/infrastructure/model.py:79)
placements  # unused variable (app/modules/sponsors/infrastructure/model.py:74)
first_seen_at  # unused variable (app/modules/sponsors/infrastructure/model.py:117)
subscriptions  # unused variable (app/modules/users/infrastructure/model.py:58)
_.upsert_trigger  # unused method (app/modules/broadcast/infrastructure/pipeline/campaign.py:237)
skipped_pro  # unused variable (app/modules/broadcast/infrastructure/pipeline/engine.py:49)
_.delivery_rate  # unused property (app/modules/broadcast/infrastructure/pipeline/engine.py:59)
_.started_at  # unused attribute (app/modules/broadcast/infrastructure/pipeline/engine.py:127)
_.finished_at  # unused attribute (app/modules/broadcast/infrastructure/pipeline/engine.py:432)
_.last_run_at  # unused attribute (app/modules/broadcast/infrastructure/pipeline/triggers.py:83)
_.lookup  # unused method (app/modules/download/infrastructure/cache_service.py:76)
_.invalidate  # unused method (app/modules/download/infrastructure/cache_service.py:288)
_.purge_expired  # unused method (app/modules/download/infrastructure/cache_service.py:320)
_.is_ready  # unused property (app/modules/download/infrastructure/download_service.py:64)
_.finished_at  # unused attribute (app/modules/download/infrastructure/download_service.py:643)
_.duration_ms  # unused attribute (app/modules/download/infrastructure/download_service.py:644)
format_id  # unused variable (app/modules/download/infrastructure/extractor.py:65)
_.filesize_mb  # unused property (app/modules/download/infrastructure/extractor.py:72)
is_live  # unused variable (app/modules/download/infrastructure/extractor.py:88)
_.is_playlist  # unused property (app/modules/download/infrastructure/extractor.py:94)
available_impersonate_targets  # unused function (app/modules/download/infrastructure/extractor.py:740)
reason  # unused variable (app/modules/sponsors/infrastructure/gate_service.py:77)
concurrent_used  # unused variable (app/modules/limits/infrastructure/service.py:44)
exc_type  # unused variable (app/modules/limits/infrastructure/service.py:270)
tb  # unused variable (app/modules/limits/infrastructure/service.py:272)
probe_duration  # unused function (app/modules/download/infrastructure/media_tools.py:77)
_.reviewed_by  # unused attribute (app/modules/payments/infrastructure/payment_service.py:260)
_.reviewed_at  # unused attribute (app/modules/payments/infrastructure/payment_service.py:261)
_.reviewed_by  # unused attribute (app/modules/payments/infrastructure/payment_service.py:295)
_.reviewed_at  # unused attribute (app/modules/payments/infrastructure/payment_service.py:296)
_.reviewed_by  # unused attribute (app/modules/payments/infrastructure/payment_service.py:318)
_.reviewed_at  # unused attribute (app/modules/payments/infrastructure/payment_service.py:319)
_.by_external_id  # unused method (app/modules/payments/infrastructure/payment_service.py:379)
_.purge_old_receipts  # unused method (app/modules/payments/infrastructure/payment_service.py:386)
_.all_effective  # unused method (app/modules/settings/infrastructure/service.py:84)
_.reset_all  # unused method (app/modules/settings/infrastructure/service.py:140)
_.registry  # unused method (app/modules/settings/infrastructure/service.py:228)
strip_tracking  # unused function (app/modules/download/infrastructure/url_parser.py:278)
_.expire_stale  # unused method (app/modules/users/infrastructure/service.py:184)
instance  # unused variable (app/worker.py:170)
owner  # unused variable (app/worker.py:170)
WorkerSettings  # unused class (app/worker.py:174)
functions  # unused variable (app/worker.py:177)
cron_jobs  # unused variable (app/worker.py:178)
redis_settings  # unused variable (app/worker.py:179)
on_startup  # unused variable (app/worker.py:180)
on_shutdown  # unused variable (app/worker.py:181)
max_jobs  # unused variable (app/worker.py:185)
job_timeout  # unused variable (app/worker.py:188)
keep_result  # unused variable (app/worker.py:189)
