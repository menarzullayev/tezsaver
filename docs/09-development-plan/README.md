# 09 — Development Plan

## Yondashuv

**v1.0 — hammasi birdan** (ADR-009). Bosqichma-bosqich chiqarish rad etildi.

> ⚠️ Bu qarorning riski: uzoq muddat, oraliqda foydalanuvchi fikri yo'q,
> narxlash va gate konversiyasi real ma'lumotsiz taxmin qilinadi.

## Ish bloklari

Ketma-ketlik ichki bog'liqlik bo'yicha, chiqarish esa bir marta.

### Blok A — Poydevor
1. `app/` strukturasi: `handlers/`, `services/`, `models/`, `middlewares/`
2. SQLAlchemy modellari (`05-domain-model` bo'yicha) + Alembic migratsiyalari
3. Redis ulanishi: FSM storage + rate-limit + kunlik limit (ADR-018)
4. i18n skeleti (uz/ru/en), til tanlash oqimi

### Blok B — Yuklash yadrosi
5. Havola aniqlash — 7 platforma (ADR-020)
6. `arq` worker + navbat
7. yt-dlp integratsiyasi (sifat ro'yxati, hajm hisoblash)
8. `MediaCache` — yozish va o'qish
9. **Lokal `telegram-bot-api`** (docker) → 2 GB gacha yuborish

### Blok C — Chuqurlik feature'lari
10. Instagram karusel → `media_group`
11. Sifat eslab qolinishi + `/sozlamalar`
12. Yuklashlar tarixi (bot + Mini App)
13. Video trim (ffmpeg, alohida navbat)

### Blok D — Gate va monetizatsiya
14. Gate: **3 ta homiy kanal**, **kontekst saqlash** (`VERIFY:<platform>:<id>`)
15. Obuna tekshiruvi (`getChatMember` + Redis 10 daq kesh) + `SubEvent`
    yozish (**faqat hisobot uchun**)
16. Stars invoice — **PRO obunasi** (bir martalik skip yo'q, ADR-013)
17. Tashqi to'lov sahifasi `tezsaver-pay.bugvector.uz` (Click / Payme / P2P)
18. P2P qo'lda tasdiqlash navbati (chek surati → admin)
19. Reklama broadcast tizimi

### Blok E — Admin
20. Admin panel **bot ichida** (ADR-019): homiy, `Placement` slotlari (3 ta), P2P navbati
21. Homiy hisoboti: slot davomida nechta obunachi kelgani
22. Metrikalar: kesh hit, gate konversiyasi, PRO konversiyasi

### Blok F — Sifat
23. Testlar (hozir 27 ta, `app/` qamrovi 96% — kengaytirish)
24. CI kengaytirish (integratsiya testlari)
25. Kunlik smoke-test (ADR-006 talabi)

> Mini App v1 dan chiqarildi (ADR-004) — v2 da tarix UI va mijoz kabineti
> uchun qaytadi.

## Hozirgi holat

`master` da mavjud: konfiguratsiya (`app/shared/config/settings.py`), testlar,
CI, agent infratuzilmasi. **Handler, model va migratsiya hali yo'q** —
Blok A birinchi ish.
