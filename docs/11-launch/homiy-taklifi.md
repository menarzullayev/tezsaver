# Homiyga taklif — slot ijarasi

Bepul tarifning daromad yo'li (ADR-002). Bu hujjat ikki qismdan iborat:
**ichki qism** (siz uchun — narx, chegara, nima va'da qilinmaydi) va
**tashqi matn** (homiyga yuboriladigan).

---

## Ichki qism

### Mexanika — aynan qanday ishlaydi

Bepul foydalanuvchi yuklashdan oldin gate ekranini ko'radi: unda bir vaqtda
**3 ta** homiy kanali (`gate.slots`). Obuna bo'lmasa yuklay olmaydi.

Muhim tafsilot: **obuna har yuklashda qayta tekshiriladi** — bu
o'chirib bo'lmaydigan xatti-harakat, admin sozlamasi emas (natija
`cache.subscription_ttl_seconds` davomida keshlanadi, standart 10 daqiqa).
Ya'ni obuna bo'lib, darhol chiqib ketgan odam keyingi safar yana
to'xtatiladi. Ko'p botlarda tekshiruv bir
marta bo'ladi — u yerda raqam ko'tarilib, bir kunda tushadi.

PRO obunachilar gate'ni ko'rmaydi. Ya'ni homiyga yetadigan auditoriya —
**bepul foydalanuvchilar**.

### Hisobot

`/slot_hisobot <slot_id>` uchta raqam beradi:

- **Obunachilar** — hozir obuna bo'lib turganlar
- **Jami obuna bo'lgan** — slot davomida obuna bo'lganlar
- **Chiqib ketgan** — farqi

Uchinchi raqam ataylab ko'rsatiladi. Chiqib ketganni yashirsak, homiy
birinchi oyda o'zi bilib qoladi va ikkinchi oyni uzaytirmaydi.

### Narx — nimaga asoslanadi

Model **vaqt ijarasi**, CPA emas (ADR-002). Sabab: obunachi uchun to'lov
churn qayta tekshiruvi, balans yechish va nizolarni talab qiladi — bularning
hech biri hozir qurilmagan va qurilishi ham rejada yo'q.

Bot pul yig'maydi. To'lov siz bilan homiy o'rtasida, `narx` maydoni faqat
hisobot uchun yoziladi.

### Hozirgi haqiqat (2026-09-08)

|                    |                           |
| ------------------ | ------------------------- |
| Foydalanuvchilar   | **6**                     |
| Yuklashlar (7 kun) | **40**                    |
| Faol homiylar      | **0** — uchala slot bo'sh |
| Ommaviy e'lon      | qilinmagan                |

**Bu raqamlar bilan "qamrov" sotib bo'lmaydi.** Birinchi homiyga aytiladigan
gap boshqa: bu **pilot**. U past narx (yoki bepul birinchi davr) evaziga
birinchi bo'ladi va biz uning natijasini keyingi homiylarga misol qilib
ko'rsatamiz. Buni yashirmaslik kerak — homiy baribir botni ochib ko'radi va
raqamni ko'radi.

Va ADR-010 bo'yicha **birinchi homiy to'lovi** serverga ko'chish triggeri.
Ya'ni summa emas, faktning o'zi muhim.

### Nima VA'DA QILINMAYDI

- Obunachilar soni — kafolatlanmaydi (vaqt ijarasi, CPA emas)
- Chiqib ketmaslik — kafolatlanmaydi, faqat o'lchanadi va ko'rsatiladi
- PRO obunachilarga yetish — ular gate'ni ko'rmaydi
- Kanal mazmuni uchun javobgarlik — bizda emas (ToS 5-band)

---

## Tashqi matn — homiyga yuboriladigan

> **TezSaver — homiy kanali uchun slot**
>
> TezSaver ijtimoiy tarmoqlardan video va musiqa yuklab beradigan Telegram
> boti. Bepul foydalanuvchi yuklashdan oldin homiy kanallariga obuna
> bo'ladi — sizning kanalingiz shu ekranda turadi.
>
> **Nima olasiz**
> • Gate ekranida 3 ta o'rindan bittasi, kelishilgan muddatga
> • Obuna **har yuklashda qayta tekshiriladi** — bir marta bosib chiqib
> ketgan odam keyingi safar yana to'xtatiladi
> • Muddat davomida hisobot: hozirgi obunachilar, jami obuna bo'lganlar va
> chiqib ketganlar soni
>
> **Nima va'da qilmaymiz**
> • Obunachilar sonini kafolatlamaymiz — bu vaqt ijarasi, obunachi uchun
> to'lov emas
> • Chiqib ketishning oldini olmaymiz — lekin uni yashirmaymiz ham,
> hisobotda alohida raqam bo'lib turadi
>
> **Hozirgi holat — ochiq aytamiz**
> Bot hali ommaviy e'lon qilinmagan, auditoriya kichik. Shuning uchun
> birinchi homiylarga **pilot shartlari** taklif qilamiz: past narx, qisqa
> muddat, to'liq hisobot. Raqamlar o'sgani sayin narx ham o'zgaradi —
> lekin siz kirgan shart muddat oxirigacha saqlanadi.
>
> Batafsil: @menarzullayev

---

## Amaliy tartib (buyruqlar)

Kelishuvdan keyin, `docs/10-operations/operator-qollanma.md` dagi tartib:

```
/homiy_qoshish Nomi | @kontakt
/kanal_qoshish <homiy_id> | <chat_id> | Nomi | havola
/slot_ijara <kanal_id> | <slot> | <kun> | <narx>
```

Kanal `chat_id` si `-100…` ko'rinishida bo'ladi va **bot o'sha kanalda admin
bo'lishi shart** — aks holda obunani tekshira olmaydi va gate ishlamaydi.
Buni kelishuvda alohida aytib qo'ying: ko'p homiy buni oxirgi daqiqada
biladi.
