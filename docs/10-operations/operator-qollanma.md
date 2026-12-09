# Operator qo'llanmasi

Botni kundalik boshqarish. Bu bilim hozir bitta odamning boshida — shu yerda
yozilmagan narsa uch oydan keyin qayta o'rganiladi.

Barcha buyruqlar **admin** foydalanuvchilar uchun (`BOOTSTRAP_ADMIN_IDS` yoki
`service.admin_ids`). Admin bo'lmagan odam ularni yuborsa javob kelmaydi.

---

## Tez ma'lumot

| Kerak              | Buyruq                   |
| ------------------ | ------------------------ |
| Panel              | `/admin`                 |
| Homiylar ro'yxati  | `/homiylar`              |
| To'lovni qaytarish | `/qaytarish <to'lov_id>` |
| Reklama yuborish   | `/reklama Matn`          |

Sozlamalar (76 ta) **panel orqali** o'zgartiriladi, kodga tegilmaydi:
`/admin` → Sozlamalar → toifa → kalit → yangi qiymat. O'zgarish darhol
kuchga kiradi, botni qayta ishga tushirish shart emas.

---

## 1. Homiy qo'shish va slot sotish

Bu — bepul tarifning daromad yo'li (ADR-002). Tartib muhim: homiy → kanal →
slot.

```
/homiy_qoshish Nomi | @kontakt
```

Homiyni ro'yxatga qo'shadi va `homiy_id` qaytaradi.

```
/kanal_qoshish <homiy_id> | <chat_id> | Nomi | havola
```

Homiyga kanal biriktiradi. `chat_id` — kanalning raqamli id'si (`-100…`).
**Bot kanalda admin bo'lishi shart**, aks holda obunani tekshira olmaydi.

```
/slot_ijara <kanal_id> | <slot> | <kun> | <narx>
```

Kanalni gate'ning `<slot>` raqamli o'rniga `<kun>` kunga qo'yadi. Narx —
hisobot uchun, bot pul yig'maydi: to'lov siz bilan homiy o'rtasida.

```
/homiylar                      — ro'yxat va joriy holat
/slot_hisobot <slot_id>        — bitta slot bo'yicha hisobot
/kanal_rejimi <kanal_id> | avto|qo'lda
```

`avto` — bot join-request'larni o'zi tasdiqlaydi. `qo'lda` — kanal egasi
o'zi tasdiqlaydi (obuna tekshiruvi baribir ishlaydi, faqat sekinroq).

**Gate nechta kanal ko'rsatishi** `gate.*` sozlamalarida. Homiy 0 ta bo'lsa
gate bo'sh ishlaydi — foydalanuvchi hech nimaga obuna bo'lmaydi va to'g'ridan
yuklaydi. Bu buzuqlik emas, shunchaki sotilmagan inventar.

---

## 2. To'lovlar

**Stars.** Avtomatik: foydalanuvchi to'laydi, PRO darhol ochiladi.
Aralashuv kerak emas.

**P2P (bank o'tkazmasi).** Foydalanuvchi chek suratini yuboradi, u navbatga
tushadi. Ko'rish va tasdiqlash: `/admin` → To'lovlar. Tasdiqlansa PRO
ochiladi, rad etilsa foydalanuvchiga sabab bilan xabar boradi.

**Qaytarish.**

```
/qaytarish <to'lov_id>
```

Stars hisobga qaytadi va PRO bekor qilinadi. To'lov id'sini `/admin` →
To'lovlar dan olasiz. Telegram qaytarishni rad etsa sabab ko'rsatiladi —
odatda muddat o'tgan bo'ladi.

---

## 3. Reklama tarqatish

```
/reklama Xabar matni          — hammaga
/reklama --test Matn          — faqat o'zingizga, avval SHU BILAN sinang
```

Xabarga javob qilib `/reklama` yuborsa ham bo'ladi — formatlash va premium
emoji saqlanadi.

Boshqaruv: `/reklama_status`, `/reklama_stat ID`, `/reklama_pause ID`,
`/reklama_resume ID`, `/reklama_stop ID`, `/reklama_export ID`,
`/reklama_schedule YYYY-MM-DD HH:MM matn`, `/reklama_draft nom matn`.

Tezlik `ads.*` sozlamalarida cheklangan — Telegram FloodWait bermasligi
uchun. Tarqatish davomida bot boshqa ishini bajaraveradi.

`ads.enabled = false` bo'lsa `/reklama` ishlamaydi va sababini aytadi.

---

## 4. Salomatlik

```bash
systemctl status tezsaver          # ishlayaptimi
journalctl -u tezsaver -f          # jonli jurnal
journalctl -u tezsaver -o cat | grep -E '"level": ?"(warning|error|critical)"'  # faqat muammolar
```

Loglar stdout'ga JSON bo'lib yoziladi (`LOG_FORMAT=json`), shuning uchun systemd ularni
`info` deb belgilaydi: `journalctl -p warning` bizning `warning`/`error` qatorlarimizni
**ushlamaydi**. Yuqoridagi buyruq darajani matndan o'qiydi. Jurnal hajmi `journald` ning
`SystemMaxUse` sozlamasi bilan chegaralanadi (kunlar soni emas). Eski `LOG_FILE_PATH`
`.env` da qolgan bo'lsa, u e'tiborsiz qoldiriladi; `logs/` dagi eski fayllarni egasi o'chiradi.

Bot yiqilsa `Restart=always` uni qayta ko'taradi **va** `OnFailure=` orqali
sizga Telegram xabari keladi (vaqt, sabab, oxirgi 8 qator jurnal). Ya'ni
jurnalni doimiy kuzatib o'tirish shart emas — xabar kelmasa, hammasi joyida.

Statistika: `/admin` → Statistika (foydalanuvchilar, yuklashlar, daromad,
konversiya).

---

## 5. Zaxira

Har kuni 04:30 da avtomatik. Tekshirish:

```bash
systemctl list-timers tezsaver-backup.timer
ls -la /home/nsn/backups/tezsaver/
```

Tiklash va tafsilotlar: [`deploy/README.md`](../../deploy/README.md).

---

## 6. Nimadir buzilganda

| Belgi                            | Sabab                                         | Nima qilish                                                        |
| -------------------------------- | --------------------------------------------- | ------------------------------------------------------------------ |
| Bot javob bermaydi               | Xizmat yiqilgan                               | Telegram xabari kelgan bo'lishi kerak; `systemctl status tezsaver` |
| "Disk yetarli emas"              | Bo'sh joy `limits.min_free_disk_mb` dan kam   | `df -h /`; Docker cache: `docker builder prune -f`                 |
| Bitta platforma ishlamay qoldi   | Manba sayt o'zgargan (ADR-006: fallback yo'q) | `pytest -m network`; yt-dlp yangilash                              |
| Hamma yuklash 50 MB da to'xtaydi | Lokal Bot API o'chgan                         | `docker ps \| grep tezsaver-botapi`                                |
| Katta fayl kelmaydi              | 2000 MB — Telegram shifti                     | Pastroq sifat taklif qilinadi, bu normal                           |
| Gate hech kimni to'xtatmaydi     | Faol homiy yo'q                               | `/homiylar`                                                        |
| FloodWait                        | Juda tez yuborish                             | O'zi kutadi; takrorlansa `ads.*` tezligini pasaytiring             |

**Ta'mirlash rejimi:** `/admin` → Sozlamalar → service →
`service.maintenance_mode` → `true`. Bot yangi yuklashlarni qabul qilmaydi va
sababini aytadi. Migratsiya yoki ko'chishdan oldin shu yoqiladi.

---

## 7. Nimaga tegmaslik kerak

- **`.env`** — token va baza paroli shu yerda. O'zgartirish uchun bot qayta
  ishga tushirilishi shart; sozlamalarning ko'pi baribir panelda.
- **`ui.send_effect_id`** — bo'shatilsa yuborish uslubi butunlay o'zgaradi
  (`editMessageMedia` yo'li yoqiladi). Ongli qaror bilan effekt tanlangan.
- **`limits.max_file_size_mb`** — 2000 dan oshirish foyda bermaydi, Telegram
  shifti (ADR-004).


## Sozlamani o'zgartirish

Faqat `/admin` → Sozlamalar orqali. Qiymatlar bot jarayoni ichida
keshlanadi: bazaga qo'ldan yozilgan o'zgarish bot qayta ishga
tushmaguncha ta'sir qilmaydi. `service.use_worker` yoqilgan bo'lsa worker
ham alohida jarayon — u ham panel orqali kiritilgan o'zgarishni darhol
ko'rmaydi, qayta ishga tushirish kerak.

## Huquqiy sahifalarni yangilash

Maxfiylik siyosati va foydalanish shartlari Telegraph'da, ikkalasi ham
`TezSaver` akkauntida:

* [Maxfiylik siyosati](https://telegra.ph/TezSaver-Bot--Maxfiylik-siyosati-09-07)
* [Foydalanish shartlari](https://telegra.ph/TezSaver-Bot--Foydalanish-shartlari-09-08)

Manba matn repozitoriyda: [`docs/privacy-policy.md`](../privacy-policy.md) va
[`docs/terms-of-service.md`](../terms-of-service.md) — to'rt tilda, bitta
sahifada.

Sahifalarni **faqat** `access_token` bilan tahrirlash mumkin; u
`~/.config/tezsaver/telegraph.json` (rejim 600) da. Token yo'qolsa sahifa
abadiy o'zgarmas qoladi va yangi havolani `legal.privacy_url`,
`legal.terms_url`, BotFather va shartlar matnining 9-bandida almashtirish
kerak bo'ladi.

Markdown'dan Telegraph tugunlariga aylantirish: `h1`/`h2` qo'llanmaydi,
`h3`/`h4` ga tushiriladi; ichki langarlar (`<a name=…>`) tashlanadi.
