# 01 — Vision

## Asosiy garov (core bet)

**Funksional chuqurlik.** TezSaver raqobatchilardan tezlik yoki "tozalik"
bilan emas, **hech kimda yo'q funksiyalar** bilan ajralib turadi.

17 ta raqobatchi bot end-to-end sinovdan o'tkazildi
(`docs/research/bot-testlari.md`). Yuklash, kesh va sifat tanlash — bular
allaqachon paritet. Quyidagilar esa **birortasida ham yo'q**:

| Bo'shliq | Holat |
|---|---|
| Yuklashlar tarixi va bir bosishda qayta yuklash | hech kimda yo'q |
| Instagram karusel — barcha elementlar | hammasi faqat 1-chisini oladi |
| Sifat tanlovini eslab qolish | har safar qayta so'raladi |
| Video kesish (trim) | faqat `@SaveYoutubeBot` da |
| Playlist / ko'p havola | hech kimda yo'q |
| Subtitr yuklash | hech kimda yo'q |
| Sof lotin o'zbek interfeys | ko'pi kirill yoki rus |

## Bir jumlada

> TezSaver — media yuklovchi bot bo'lib, faqat yuklab bermaydi, balki
> yuklaganingizni eslab qoladi, to'liq qaytaradi va ustida ishlash imkonini
> beradi.

## Ketma-ketlik (ADR-011)

Chuqurlik — pozitsiya, lekin **v1 ning asosiy metrikasi gate oqimi**.
Daromad homiylardan keladi va ular hajm uchun to'laydi. Shuning uchun
chuqurlik feature'lari quriladi, lekin prioritet va o'lchov gate halqasida.

## Muvaffaqiyat mezonlari

* Kesh hit nisbati > 60% (birinchi oy oxiriga)
* Yuklashlar tarixidan qayta yuklash — jami yuklashlarning > 15%
* Homiy kanal konversiyasi (gate ko'rgan → obuna bo'lgan) > 40%
* PRO-skip konversiyasi (gate ko'rgan → to'lagan) > 2%
