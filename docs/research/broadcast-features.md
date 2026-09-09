# Broadcast tizimini professionallashtirish — 20 ta feature

**Maqsad:** TezSaver `/reklama` tizimini Graspil, Entergram, MyChatBot, CleverTap
kabi professional platformalar darajasiga ko'tarish uchun feature ro'yxati.

---

## JIRA Board — Broadcast Pro Sprint

**Sprint:** 2026-09-07 · **Maqsad:** 20/20 feature + testlar  
**Oxirgi yangilanish:** 2026-09-07 12:59

### Backlog → In Progress → Done

| ID    | Feature                        | Status  | Assignee | Test                         |
| ----- | ------------------------------ | ------- | -------- | ---------------------------- |
| BC-1  | Auditoriya segmentatsiyasi     | ✅ Done | agent    | `test_language_filter`       |
| BC-2  | Test yuborish + preview        | ✅ Done | agent    | `--test` + e2e               |
| BC-3  | Rejalashtirilgan yuborish      | ✅ Done | agent    | `/reklama_schedule` + cron   |
| BC-4  | Fon navbat pause/resume/cancel | ✅ Done | agent    | `broadcast_task` + Redis     |
| BC-5  | Rich media (`copyMessage`)     | ✅ Done | agent    | reply rejimi                 |
| BC-6  | Inline tugmalar + CTR          | ✅ Done | agent    | `--button=` + `ad:` callback |
| BC-7  | Shaxsiylashtirish tokens       | ✅ Done | agent    | `test_name_token_in_message` |
| BC-8  | Yetkazish jurnali + CSV        | ✅ Done | agent    | `test_draft_save_and_csv`    |
| BC-9  | Analytics dashboard            | ✅ Done | agent    | `/reklama_stat` + wizard     |
| BC-10 | A/B test                       | ✅ Done | agent    | `--ab_a` / `--ab_b`          |
| BC-11 | Trigger / drip                 | 🔄 Qisman | agent  | baholovchi bor, admin ekrani yo'q |
| BC-12 | Opt-out (`/stop_ads`)          | ✅ Done | agent    | `test_stop_ads`              |
| BC-13 | Frequency cap kun/hafta        | ✅ Done | agent    | `test_weekly_cap_skips`      |
| BC-14 | Sokin soatlar + timezone       | ✅ Done | agent    | `ads.quiet_hours_*`          |
| BC-15 | Draft / shablonlar             | ✅ Done | agent    | `/reklama_draft`             |
| BC-16 | Takroriy kampaniya             | ✅ Done | agent    | `--recurring=` + cron        |
| BC-17 | `allow_paid_broadcast`         | ✅ Done | agent    | registry setting             |
| BC-18 | Admin panel wizard             | ✅ Done | agent    | `adm:broadcast` wizard       |
| BC-19 | API trigger                    | ✅ Done | agent    | `/reklama_api` + Redis queue |
| BC-20 | UTM attribution                | ✅ Done | agent    | `/start utm_*`               |

**Legend:** ⬜ Backlog · 🔄 In Progress · ✅ Done · ❌ Blocked

### Sprint log

| Vaqt  | Hodisa                                                |
| ----- | ----------------------------------------------------- |
| 12:46 | `/goal` boshlandi — 20 feature to'liq implement       |
| 12:50 | JIRA board qo'shildi; kod bazasi o'rganildi           |
| 12:55 | Migration `a8b3c4d5e6f7` — 5 jadval + user ustunlar   |
| 12:56 | `app/services/broadcast/` — segment, engine, campaign |
| 12:57 | 10 ta yangi buyruq + wizard + `/stop_ads`             |
| 12:58 | Worker: `broadcast_task` + 5 daqiqalik cron           |
| 12:59 | **36/36 test PASS** · `tezsaver.service` restart      |

### Yangi buyruqlar

| Buyruq                                    | Vazifa                 |
| ----------------------------------------- | ---------------------- |
| `/reklama --test matn`                    | O'zingizga test        |
| `/reklama --segment=uz matn`              | Segmentli tarqatish    |
| `/reklama --button=PRO\|url matn`         | Tugmali reklama        |
| `/reklama --recurring=daily matn`         | Takroriy kampaniya     |
| `/reklama_status [id]`                    | Kampaniya holati       |
| `/reklama_pause\|resume\|stop id`         | Boshqaruv              |
| `/reklama_export id`                      | CSV export             |
| `/reklama_stat [id]`                      | Analytics              |
| `/reklama_schedule YYYY-MM-DD HH:MM matn` | Rejalashtirish         |
| `/reklama_draft nom matn`                 | Draft saqlash          |
| `/reklama_api launch TOKEN id`            | Tashqi API trigger     |
| `/stop_ads`                               | Reklamadan voz kechish |

---

**Asos:** internetdagi Telegram CRM/broadcast vositalari + omnichannel marketing
platformalari (2025–2026) + [Telegram Bot API](https://core.telegram.org/bots/api)
cheklovlari.

**Hozirgi holat (2026-09-07, Broadcast Pro):**

| Bor                               | Yangi (BC-1…20)                      |
| --------------------------------- | ------------------------------------ |
| `/reklama` matn + media tarqatish | Segmentlar, reja, draft, wizard      |
| PRO exclude + opt-out             | Media (`copyMessage`), tugmalar, CTR |
| Kunlik + haftalik limit           | A/B test, drip/trigger, API queue    |
| Tezlik chegarasi + pause/cancel   | CSV export, analytics, UTM           |
| Premium emoji entity saqlash      | Test yuborish, sokin soatlar         |
| `broadcast_deliveries` jurnali    | `allow_paid_broadcast` setting       |

---

## Qisqa jadval — 20 feature

| #   | Feature                                        | Qiyinlik | TezSaver qiymati |
| --- | ---------------------------------------------- | -------- | ---------------- |
| 1   | Auditoriya segmentatsiyasi                     | M        | ⭐⭐⭐⭐⭐       |
| 2   | Oldindan ko'rish + test yuborish               | S        | ⭐⭐⭐⭐         |
| 3   | Rejalashtirilgan yuborish (schedule)           | M        | ⭐⭐⭐⭐         |
| 4   | Fon navbat (queue) — pause/resume/cancel       | M        | ⭐⭐⭐⭐⭐       |
| 5   | Rich media (rasm, video, albom, `copyMessage`) | M        | ⭐⭐⭐⭐         |
| 6   | Inline tugmalar + URL tracking                 | M        | ⭐⭐⭐⭐⭐       |
| 7   | Shaxsiylashtirish (`{name}`, limit, PRO)       | S        | ⭐⭐⭐⭐         |
| 8   | To'liq yetkazish jurnali + CSV export          | M        | ⭐⭐⭐⭐         |
| 9   | Kampaniya analytics (CTR, blok, ROI)           | M        | ⭐⭐⭐⭐⭐       |
| 10  | A/B test (2 variant, avto-g'olib)              | L        | ⭐⭐⭐           |
| 11  | Trigger / drip zanjirlari                      | L        | ⭐⭐⭐⭐         |
| 12  | Opt-out («reklama olmasin»)                    | S        | ⭐⭐⭐⭐⭐       |
| 13  | Frequency cap (kun/hafta)                      | S        | ⭐⭐⭐⭐         |
| 14  | Sokin soatlar + timezone                       | M        | ⭐⭐⭐           |
| 15  | Draft / shablonlar kutubxonasi                 | S        | ⭐⭐⭐           |
| 16  | Takroriy kampaniya (kunlik/haftalik)           | M        | ⭐⭐⭐           |
| 17  | `allow_paid_broadcast` (1000 msg/s, Stars)     | S        | ⭐⭐             |
| 18  | Admin panel UI (wizard)                        | M        | ⭐⭐⭐⭐         |
| 19  | Webhook/API orqali tashqi trigger              | M        | ⭐⭐⭐           |
| 20  | UTM / manba attribution                        | M        | ⭐⭐⭐⭐         |

_Qiyinlik: S = 1–3 kun, M = 1–2 hafta, L = 2+ hafta_

---

## 1. Auditoriya segmentatsiyasi

**Nima:** Barcha foydalanuvchiga emas, **filtrlangan** guruhga yuborish.

**Industriya namunasi:** Graspil — faollik, til, xarid, UTM, Mini App
harakatlari bo'yicha AND/OR segmentlar; yuborishdan oldin auditoriya hajmini
ko'rsatish ([Graspil Broadcasts](https://graspil.com/features/broadcasts)).

**TezSaver uchun segment g'oyalari:**

- Til: `uz` / `ru` / `en`
- Faollik: oxirgi 7/30 kun ichida yuklaganlar
- Platforma: faqat Instagram ishlatuvchilar (tarixdan)
- Referral: taklif qilgan / qilmagan
- PRO holati (allaqachon bor — exclude)
- Bloklamagan + opt-out qilmagan

**Hozir:** faqat «barcha free userlar».

**Implement:** SQL filter + admin panelda segment tanlash yoki `/reklama --segment=uz`.

---

## 2. Oldindan ko'rish + test yuborish

**Nima:** Yuborishdan oldin admin o'ziga 1 nusxa; Premium emoji, tugmalar,
formatting ko'rinishini tasdiqlash.

**Industriya:** CleverTap — «preview on real device before launch»
([CleverTap Push](https://clevertap.com/omnichannel-engagement/push-notification-platform/)).

**Hozir:** to'g'ridan-to'g'ri mass yuborish; xato faqat tarqatishdan keyin
aniqlanadi (bugun limit tufayli 0/3 holati ham shunday yashirin qolgan).

**Implement:** `/reklama --test` yoki «Avval o'zimga yubor» tugmasi; keyin
«Barchaga yubor» tasdiqlash.

---

## 3. Rejalashtirilgan yuborish (schedule)

**Nima:** «Hozir emas — ertaga 10:00 da» yoki aniq sana/vaqt.

**Industriya:** Graspil, TGBotSender — timezone-aware schedule
([TGBotSender](https://tgbotsender.com/)).

**TezSaver:** arq worker + `broadcast_jobs` jadvali; admin vaqt mintaqasini
Tanlash (Asia/Tashkent default).

**Eslatma:** Telegram `schedule_date` faqat 365 kun ichida.

---

## 4. Fon navbat — pause / resume / cancel

**Nima:** `/reklama` handler kutmaydi; Redis/arq navbatda ishlaydi; admin
to'xtatish, davom ettirish, bekor qilish.

**Industriya:** Entergram — server-side job, brauzer yopilsa ham davom etadi
([Entergram Broadcast](https://www.entergram.com/telegram-crm/telegram-broadcast-tool));
TGBotSender — pause/resume/cancel.

**Hozir:** `asyncio.create_task` — restart = yo'qolgan job; progress faqat
yakuniy hisobot.

**Implement:** `BroadcastJob` modeli, Redis progress, `/reklama_status`,
`/reklama_stop`.

---

## 5. Rich media tarqatish

**Nima:** Matn emas — rasm, video, albom, forward/copy.

**Industriya:** Entergram — 10 ta attachment, 50 MB
([Entergram](https://www.entergram.com/telegram-crm/telegram-broadcast-tool));
Bot API — `sendPhoto`, `sendVideo`, `sendMediaGroup`, `copyMessage`.

**TezSaver konteksti:** «Yangi platforma qo'shildi» banner, qisqa demo video.

**Implement:** `/reklama` reply rejimi — javob qilingan xabarni `copyMessage`
orqali tarqatish (entity + media saqlanadi).

---

## 6. Inline tugmalar + bosish statistikasi

**Nima:** «PRO olish», «Kanalga qo'shilish», «Havola» tugmalari; har bir
kampaniya uchun bosish soni.

**Industriya:** Graspil — button clicks, link visits per broadcast
([Graspil](https://graspil.com/features/broadcasts)).

**TezSaver:** mavjud `InlineKeyboardBuilder`; yangi `callback_data`:
`ad:{campaign_id}:{action}` + DB log.

**Qiymat:** qaysi reklama PRO sotdi — ROI o'lchash uchun shart.

---

## 7. Shaxsiylashtirish (personalization tokens)

**Nima:** Har bir foydalanuvchiga `{name}`, `{remaining}`, `{language}` kabi
o'zgaruvchilar.

**Industriya:** DailyStory, MyChatBot — «mass broadcast that doesn't feel like
spam» ([MyChatBot](https://mychatbot.app/telegram-bot)).

**TezSaver:** allaqachon `/start` da `{name}`, `{status}` bor — xuddi shu
pattern broadcast matniga.

**Implement:** yuborishdan oldin per-user `str.format` yoki oddiy template
engine.

---

## 8. To'liq yetkazish jurnali + CSV export

**Nima:** Har bir qabul qiluvchi: yuborildi / limit / blok / xato + vaqt.

**Industriya:** TGBotSender — CSV, XLSX, PDF export
([TGBotSender](https://tgbotsender.com/)).

**Hozir:** faqat agregat (`3/3, limit 3`); qaysi user limitga urgani noma'lum.

**Implement:** `broadcast_deliveries` jadvali; `/reklama_export {job_id}`.

---

## 9. Kampaniya analytics dashboard

**Nima:** Yetkazish %, blok %, tugma CTR, PRO konversiya, vaqt bo'yicha trend.

**Industriya:** Graspil, CleverTap — delivery → engagement → revenue zanjiri
([Graspil Analytics](https://graspil.com/)).

**TezSaver:** admin panelda «Oxirgi 5 kampaniya» + `/reklama_stat`.

**Bog'lanish:** #6 tugma tracking + mavjud payment jadvali = oddiy ROI.

---

## 10. A/B test (variant + avto-g'olib)

**Nima:** 2 matn/tugma varianti; 10% ga A, 10% ga B; qolganiga g'olib.

**Industriya:** Linkzly, WhoKnew — 95% confidence da avto-switch
([Linkzly Push](https://linkzly.com/push)).

**TezSaver:** kichik auditoriyada foydali; 1000+ user bo'lganda mantiqli.

**Qiyinlik:** L — statistik hisob + ikki bosqichli yuborish.

---

## 11. Trigger / drip zanjirlari

**Nima:** Hodisa → xabar ketma-ketligi: «3 kun faol emas» → eslatma → PRO
taklif.

**Industriya:** Pushwoosh Journey Builder, MyChatBot warm-up/win-back
([Pushwoosh](https://www.pushwoosh.com/products/customer-journey/)).

**TezSaver trigger g'oyalari:**

- Ro'yxatdan 24 soat, hali yuklamagan
- Limit tugadi, PRO emas
- 7 kun kirmagan (oxirgi `last_seen`)
- PRO tugashidan 3 kun oldin

**Implement:** mavjud arq + `list_rules` pattern (audio stackdagi rules ga
o'xshash).

---

## 12. Opt-out («reklama olmasin»)

**Nima:** Foydalanuvchi botni bloklamasdan reklamadan voz kechadi; qonuniy va
UX jihatdan muhim.

**Industriya:** barcha professional ESP/marketing platformalarida standart.

**Hozir:** faqat implicit (PRO = reklama yo'q); explicit opt-out yo'q.

**Implement:** `users.ads_opt_out` + `/stop_ads` + har reklama pastida
«Reklamani o'chirish» tugmasi; admin segmentda exclude.

---

## 13. Frequency cap (kun / hafta)

**Nima:** Bir foydalanuvchiga kuniga 1, haftasiga 3 reklama — sozlama orqali.

**Industriya:** CleverTap frequency capping; Entergram scaling delay.

**Hozir:** faqat kunlik Redis counter (`ads.max_per_user_per_day`); admin
o'zi test qilganda tez to'lib qoladi (bugun ko'rilgan muammo).

**Yaxshilash:** admin/test yuborishlar limitga kirmasin; haftalik cap alohida.

---

## 14. Sokin soatlar + timezone

**Nima:** Qabul qiluvchi mahalliy vaqtida 09:00–21:00 oralig'ida yuborish.

**Industriya:** Linkzly — «reach users at their 10 AM, not yours»
([Linkzly](https://linkzly.com/push)).

**TezSaver:** hozircha faqat UZ bozori — `Asia/Tashkent` yetarli; keyin user
timezone (Telegram `language_code` emas, alohida saqlash).

---

## 15. Draft va shablonlar kutubxonasi

**Nima:** Yuborilmagan kampaniyalar; «Haftalik aksiya», «Yangi platforma»
shablonlari.

**Industriya:** Graspil visual editor + saved templates.

**Implement:** `broadcast_drafts` jadvali; admin panel «Saqlash / Keyinroq».

---

## 16. Takroriy kampaniya (recurring)

**Nima:** Har dushanba 10:00, har oy 1-kuni — avtomatik.

**Industriya:** Graspil — daily/weekly/monthly recurring
([Graspil](https://graspil.com/features/broadcasts)).

**Implement:** #3 schedule + cron/arq periodic task.

---

## 17. `allow_paid_broadcast` (Telegram Stars)

**Nima:** 30 msg/s dan oshganda Telegram 0.1 ⭐/xabar oladi, 1000 msg/s gacha.

**Manba:** [Bot API](https://core.telegram.org/bots/api),
[BlockSentient 2026](https://blocksentient.com/research/telegram-bot-api-costs-2026/).

**TezSaver:** 10k user bo'lganda mantiqiy; hozir 3 user — kerak emas.

**Eslatma:** faqat global limitni ko'taradi; chat boshiga 1 msg/s qoladi.

---

## 18. Admin panel UI (broadcast wizard)

**Nima:** `/reklama` o'rniga yoki unga qo'shimcha — bosqichma-bosqich: auditoriya →
matn → tugmalar → test → schedule → yuborish.

**Industriya:** Graspil, TGBotSender guided flow.

**Hozir:** faqat matn buyruqi + qisqa hisobot.

**Implement:** mavjud `/admin` inline menyu kengaytmasi.

---

## 19. Webhook / API trigger

**Nima:** Tashqi tizim (CRM, reklama beruvchi) POST qiladi → segmentga yuboriladi.

**Industriya:** Entergram REST API + MCP
([Entergram](https://www.entergram.com/telegram-crm/telegram-broadcast-tool)).

**TezSaver:** homiy/sponsor tizimi bilan bog'lash — slot aktiv bo'lganda avtomatik
xabar.

---

## 20. UTM va manba attribution

**Nima:** `/start ref_` yoki `?utm=campaign5` orqali kelganlarga alohida
broadcast; kampaniya ROI.

**Industriya:** Graspil UTM + end-to-end analytics
([Graspil](https://graspil.com/)).

**TezSaver:** referral allaqachon bor; broadcast bilan bog'lash — «faqat Instagram
reklamasidan kelganlarga» aksiya.

---

## Tavsiya etilgan implement tartibi

Agar hammasini emas, **birinchi to'lqin** (kichik auditoriya, tez ROI):

1. **#12 Opt-out** — ishonch va spam shikoyatini kamaytiradi
2. **#4 Queue + pause/cancel** — production barqarorligi
3. **#2 Test yuborish** — bugungi limit chalkashligini oldini oladi
4. **#13 Frequency cap fix** — admin test limitga kirmasin
5. **#6 Inline tugmalar + tracking** — PRO sotuv o'lchash
6. **#1 Segmentatsiya (til + faollik)** — spam emas, relevans

**Ikkinchi to'lqin** (o'sish):

7. #5 Rich media (copyMessage reply)
8. #7 Personalization
9. #8 Delivery log + CSV
10. #9 Analytics dashboard
11. #3 Schedule

**Uchinchi to'lqin** (scale):

12. #11 Drip/trigger
13. #10 A/B test
14. #17 Paid broadcast
15. #19 API trigger

---

## Manbalar

| Manba                     | URL                                                                      |
| ------------------------- | ------------------------------------------------------------------------ |
| Graspil Broadcasts        | https://graspil.com/features/broadcasts                                  |
| Entergram Broadcast       | https://www.entergram.com/telegram-crm/telegram-broadcast-tool           |
| TGBotSender               | https://tgbotsender.com/                                                 |
| MyChatBot Telegram        | https://mychatbot.app/telegram-bot                                       |
| CleverTap Push            | https://clevertap.com/omnichannel-engagement/push-notification-platform/ |
| Pushwoosh Journey         | https://www.pushwoosh.com/products/customer-journey/                     |
| Linkzly Push              | https://linkzly.com/push                                                 |
| Telegram Bot API          | https://core.telegram.org/bots/api                                       |
| Telegram broadcast limits | https://core.telegram.org/bots/faq#broadcasting-to-users                 |
| Bot API costs 2026        | https://blocksentient.com/research/telegram-bot-api-costs-2026/          |

---

_Yaratilgan: 2026-09-07. Keyingi qadam: yoqqan feature raqamlarini tanlang →
implement reja (ADR + sprint) yoziladi._
