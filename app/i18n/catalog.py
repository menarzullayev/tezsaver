"""Tarjima katalogi (uz / ru / en).

Matnlar `.po` fayllari o'rniga Python lug'atida saqlanadi: kompilyatsiya
bosqichi kerak emas, tip tekshiruvi ishlaydi va testlar barcha tillarda
barcha kalitlar borligini kafolatlaydi.

Standart til va mavjud tillar ro'yxati sozlamalardan olinadi
(`ui.default_language`, `ui.available_languages`).
"""

from __future__ import annotations

from typing import Final

#: Til kodi -> (kalit -> matn).
CATALOG: Final[dict[str, dict[str, str]]] = {
    "uz": {
        "admin.broadcast_usage": "Foydalanish:\n<code>/reklama Xabar matni</code>",
        "admin.broadcast_started": "📣 Tarqatish boshlandi: {count} ta foydalanuvchi.",
        "admin.broadcast_done": "📣 <b>Tarqatish yakunlandi</b>\n\nYuborildi: <b>{sent}</b> / {total}\nBloklagan: {blocked}\nKunlik limit: {limited}\nXatolik: {failed}",
        "admin.broadcast_disabled": "❌ Reklama sozlamalarda o'chirilgan.",
        "admin.broadcast": "📣 Reklama",
        "error.slot_taken": "❌ Bu slot tanlangan vaqtda band.",
        "error.slot_out_of_range": "❌ Slot raqami noto'g'ri (1..{maximum}).",
        "admin.sponsor_list": "🏢 <b>Homiylar</b> ({count})",
        "admin.sponsor_empty": "📭 Homiy yo'q. Qo'shish: /homiy_qoshish",
        "admin.slot_list": "📅 <b>Slotlar</b>",
        "admin.slot_item": "#{id} · slot {slot} · {title} · {days} kun qoldi · {subs} obunachi",
        "admin.slot_empty": "📭 Faol slot yo'q.",
        "admin.sponsor_added": "✅ Homiy qo'shildi: <b>{name}</b> (#{id})",
        "admin.channel_added": "✅ Kanal qo'shildi: <b>{title}</b> (#{id})",
        "admin.slot_rented": "✅ Slot {slot} ijaraga berildi, {days} kun.",
        "admin.slot_report": "📊 <b>Slot #{slot}</b> — {channel}\n\nHolat: {status}\nMuddat: {starts} — {ends}\nNarx: {fee} {currency}\nObunachilar: <b>{subscribers}</b>\nJami obuna bo'lgan: {ever} · chiqib ketgan: {churned}",
        "admin.slot_active": "faol",
        "admin.slot_expired": "muddati tugagan",
        "admin.slot_not_found": "❌ #{slot_id} slot topilmadi.",
        "admin.usage": "Foydalanish:\n<code>{usage}</code>",
        "pay.stars_title": "TezSaver PRO",
        "pay.stars_description": "{days} kun: cheklovsiz yuklash, gate va reklamasiz.",
        "pay.method_p2p": "💳 Karta orqali o'tkazma",
        "pay.p2p_instructions": "💳 <b>Karta orqali to'lov</b>\n\nKarta: <code>{card}</code>\nEgasi: <b>{holder}</b>\nSumma: <b>{amount} so'm</b>\n\nTo'lovdan so'ng <b>chek suratini shu yerga yuboring</b>. Admin tekshirgach PRO faollashadi.",
        "pay.p2p_not_configured": "❌ Karta orqali to'lov hozircha sozlanmagan.",
        "pay.receipt_received": "✅ Chek qabul qilindi. Admin tekshiradi va sizga xabar beramiz.",
        "pay.receipt_expected": "📸 Iltimos, chek suratini yuboring.",
        "pay.approved": "🎉 To'lovingiz tasdiqlandi!",
        "pay.rejected": "❌ To'lovingiz rad etildi. {note}",
        "admin.payment_queue": "💳 <b>Kutilayotgan to'lovlar</b> ({count})",
        "admin.payment_item": "#{id} · {amount} {currency} · {provider}",
        "admin.payment_empty": "📭 Kutilayotgan to'lov yo'q.",
        "admin.payment_approved": "✅ #{id} tasdiqlandi.",
        "admin.payment_rejected": "❌ #{id} rad etildi.",
        "admin.approve": "✅ Tasdiqlash",
        "admin.reject": "❌ Rad etish",
        # --- Umumiy ---
        "lang.name": "🇺🇿 O'zbekcha",
        "start.greeting": (
            "Salom, {name}!\n\n"
            "Menga havola yuboring — video yoki musiqani yuklab beraman.\n\n"
            "Qo'llab-quvvatlanadi: {platforms}"
        ),
        "start.choose_language": "Tilni tanlang:",
        "cmd.start": "Boshlash",
        "cmd.help": "Yordam va qo'llab-quvvatlanadigan platformalar",
        "cmd.tarix": "Yuklaganlarim",
        "cmd.sozlamalar": "Sifat va til",
        "cmd.pro": "PRO — gate va reklamasiz",
        "profile.description": (
            "Ijtimoiy tarmoqlardan video va musiqani yuklab beradi.\n\n✓ Suv belgisiz, original sifatda\n✓ 2 GB gacha fayl\n✓ Sifatni o'zingiz tanlaysiz — 360p dan 1080p gacha yoki faqat audio\n✓ Instagram karuseli to'liq: barcha rasm va videolar\n✓ Yuklaganlaringiz tarixda qoladi, qayta yuklash bepul\n\nYouTube · Instagram · Facebook · X · VK · Pinterest\n\nHavolani tashlang — tamom."
        ),
        "profile.short_description": (
            "Video va musiqa yuklovchi. Suv belgisiz, 2 GB gacha, sifat tanlash bilan. YouTube, Instagram va boshqalar."
        ),
        "help.text": (
            "<b>Qanday ishlataman?</b>\n\n"
            "Havolani shunchaki yuboring. Sifatni tanlaysiz — men yuklab beraman.\n\n"
            "<b>Buyruqlar</b>\n"
            "/start — boshlash\n"
            "/tarix — yuklashlar tarixi\n"
            "/sozlamalar — sifat va til\n"
            "/pro — cheklovsiz foydalanish\n"
            "/help — shu yordam"
        ),
        # --- Yuklash ---
        "download.detecting": "🔎 Havola tekshirilmoqda…",
        "download.queued": "⏳ Navbatga qo'yildi…",
        "download.working": "⬇️ Yuklanmoqda…",
        "download.working_percent": "⬇️ Yuklanmoqda… {percent}%",
        "download.uploading": "📤 Yuborilmoqda…",
        "download.from_cache": "⚡️ Keshdan",
        "download.caption": "📥 @{bot_username} orqali yuklandi",
        "download.caption_titled": "<b>{title}</b>\n\n📥 @{bot_username} orqali yuklandi",
        "download.choose_quality": "<b>{title}</b>\n\nSifatni tanlang:",
        "download.quality_button": "{quality} · {size}",
        "download.quality_button_unknown": "{quality}",
        "download.remaining": "Bugun qoldi: {remaining}",
        "download.unlimited": "Cheklovsiz",
        # --- Gate ---
        "gate.title": "⚠️ Yuklash uchun homiy kanallarga obuna bo'ling:",
        "gate.subscribe_button": "➕ {title}",
        "gate.check_button": "✅ Tasdiqlash",
        "gate.pro_button": "💎 PRO — gate va reklamasiz",
        "paid.gate_button": "⭐ {stars} Stars — darhol olish",
        "paid.quality_button": "{quality} · ⭐ {stars} Stars",
        "paid.caption": "🔓 {title}",
        "paid.thanks": "✅ To'lov qabul qilindi, rahmat!",
        "paid.unavailable": "❌ Fayl hozir sotuvga qo'yilmadi.",
        "gate.not_subscribed": "❌ Hali hammasiga obuna bo'lmadingiz.",
        "gate.passed": "✅ Rahmat! Yuklash davom etmoqda…",
        # --- Xatoliklar ---
        "error.unknown": "❌ Kutilmagan xatolik. Birozdan so'ng qayta urinib ko'ring.",
        "error.configuration": "❌ Xizmat sozlanmagan. Administratorga murojaat qiling.",
        "error.unsupported_url": "❌ Bu havolani tanimadim. Qo'llab-quvvatlanadi: {platforms}",
        "error.media_not_found": "❌ Media topilmadi. Balki o'chirilgan yoki yopiq akkauntda.",
        "error.media_too_large": "❌ Fayl juda katta ({size} MB). Chegara: {limit} MB.",
        "error.extract_failed": "❌ Yuklab bo'lmadi. Havolani tekshirib, qayta urinib ko'ring.",
        "error.rate_limited": "⏳ Biroz sekinroq. {seconds} soniyadan so'ng urinib ko'ring.",
        "error.daily_limit": (
            "📊 Bugungi limit tugadi ({limit} ta).\n\n"
            "Ertaga yangilanadi yoki PRO oling — cheklovsiz bo'ladi."
        ),
        "error.concurrency_limit": "⏳ Oldingi yuklash tugashini kuting.",
        "error.bot_busy": "⏳ Bot hozir band. Bir-ikki daqiqadan so'ng qayta urinib ko'ring.",
        "error.no_disk_space": "⏳ Serverda vaqtincha joy yetishmayapti. Biroz o'tib urinib ko'ring.",
        "error.subscription_required": "⚠️ Avval homiy kanallarga obuna bo'ling.",
        "error.payment_failed": "❌ To'lov amalga oshmadi.",
        "error.maintenance": "🛠 Texnik ishlar olib borilmoqda. Birozdan so'ng qayting.",
        "platform_note.tiktok": "⚠️ TikTok O'zbekistonda tarmoq darajasida bloklangan — bu bizning kamchiligimiz emas. Blok ochilishi bilan qaytaramiz.",
        "error.platform_disabled": (
            "⏸ {platform} hozircha o'chirib qo'yilgan.\n\nHozir ishlaydi: {platforms}"
        ),
        "error.media_tool_failed": "❌ Videoni qayta ishlab bo'lmadi.",
        "error.ffmpeg_missing": "❌ Server sozlanmagan (ffmpeg yo'q).",
        "error.setting_unknown": "❌ Bunday sozlama yo'q.",
        "error.setting_invalid": "❌ Qiymat noto'g'ri: {detail}",
        # --- Tarix ---
        "history.empty": "📭 Hali hech narsa yuklamagansiz.",
        "history.title": "📁 <b>Yuklashlar tarixi</b>",
        "history.item": "{index}. {title} · {quality}",
        "history.redownload": "♻️ Qayta yuklash",
        # --- Sozlamalar ---
        "settings.title": "⚙️ <b>Sozlamalar</b>",
        "settings.quality": "Sifat: {quality}",
        "settings.quality_unset": "Har safar so'raladi",
        "settings.language": "Til: {language}",
        "settings.saved": "✅ Saqlandi.",
        "settings.ask_quality": "Standart sifatni tanlang:",
        # --- PRO ---
        "pro.title": "💎 <b>PRO obuna</b>",
        "pro.benefits": (
            "• Cheklovsiz yuklash\n"
            "• Homiy kanallarsiz\n"
            "• Reklamasiz\n"
            "• Bir vaqtda bir nechta yuklash"
        ),
        "pro.price": "Narxi: {stars} ⭐ yoki {uzs} so'm / {days} kun",
        "pro.buy_stars": "⭐ Stars bilan to'lash",
        "pro.buy_other": "💳 Click / Payme / Karta",
        "pro.active": "✅ PRO faol. Tugash sanasi: {expires}",
        "pro.activated": "🎉 PRO faollashtirildi! Tugash sanasi: {expires}",
        # --- Admin ---
        "admin.denied": "⛔️ Ruxsat yo'q.",
        "admin.panel": "🛠 <b>Admin panel</b>",
        "admin.settings": "⚙️ Sozlamalar",
        "admin.stats": "📊 Statistika",
        "admin.sponsors": "🏢 Homiylar",
        "admin.payments": "💳 To'lovlar",
        "admin.setting_prompt": "<b>{key}</b>\n{description}\n\nHozirgi: <code>{value}</code>",
        "admin.setting_updated": "✅ <b>{key}</b> = <code>{value}</code>",
        "admin.setting_reset": "↩️ <b>{key}</b> standart holatga qaytarildi.",
        "admin.secret_masked": "••••••",
        "common.back": "⬅️ Orqaga",
        "common.cancel": "❌ Bekor qilish",
        "common.yes": "✅ Ha",
        "common.no": "❌ Yo'q",
    },
    "ru": {
        "admin.broadcast_usage": "Использование:\n<code>/reklama Текст сообщения</code>",
        "admin.broadcast_started": "📣 Рассылка начата: {count} пользователей.",
        "admin.broadcast_done": "📣 <b>Рассылка завершена</b>\n\nОтправлено: <b>{sent}</b> / {total}\nЗаблокировали: {blocked}\nДневной лимит: {limited}\nОшибки: {failed}",
        "admin.broadcast_disabled": "❌ Реклама отключена в настройках.",
        "admin.broadcast": "📣 Рассылка",
        "error.slot_taken": "❌ Этот слот занят в выбранный период.",
        "error.slot_out_of_range": "❌ Неверный номер слота (1..{maximum}).",
        "admin.sponsor_list": "🏢 <b>Спонсоры</b> ({count})",
        "admin.sponsor_empty": "📭 Спонсоров нет. Добавить: /homiy_qoshish",
        "admin.slot_list": "📅 <b>Слоты</b>",
        "admin.slot_item": "#{id} · слот {slot} · {title} · {days} дн. · {subs} подписчиков",
        "admin.slot_empty": "📭 Активных слотов нет.",
        "admin.sponsor_added": "✅ Спонсор добавлен: <b>{name}</b> (#{id})",
        "admin.channel_added": "✅ Канал добавлен: <b>{title}</b> (#{id})",
        "admin.slot_rented": "✅ Слот {slot} арендован на {days} дн.",
        "admin.slot_report": "📊 <b>Слот #{slot}</b> — {channel}\n\nСтатус: {status}\nСрок: {starts} — {ends}\nЦена: {fee} {currency}\nПодписчиков: <b>{subscribers}</b>\nВсего подписалось: {ever} · отписалось: {churned}",
        "admin.slot_active": "активен",
        "admin.slot_expired": "истёк",
        "admin.slot_not_found": "❌ Слот #{slot_id} не найден.",
        "admin.usage": "Использование:\n<code>{usage}</code>",
        "pay.stars_title": "TezSaver PRO",
        "pay.stars_description": "{days} дней: без лимитов, без каналов и рекламы.",
        "pay.method_p2p": "💳 Перевод на карту",
        "pay.p2p_instructions": "💳 <b>Оплата картой</b>\n\nКарта: <code>{card}</code>\nВладелец: <b>{holder}</b>\nСумма: <b>{amount} сум</b>\n\nПосле оплаты <b>отправьте сюда фото чека</b>. Администратор проверит и активирует PRO.",
        "pay.p2p_not_configured": "❌ Оплата картой пока не настроена.",
        "pay.receipt_received": "✅ Чек получен. Администратор проверит и мы сообщим.",
        "pay.receipt_expected": "📸 Пожалуйста, отправьте фото чека.",
        "pay.approved": "🎉 Ваш платёж подтверждён!",
        "pay.rejected": "❌ Ваш платёж отклонён. {note}",
        "admin.payment_queue": "💳 <b>Платежи на проверке</b> ({count})",
        "admin.payment_item": "#{id} · {amount} {currency} · {provider}",
        "admin.payment_empty": "📭 Платежей на проверке нет.",
        "admin.payment_approved": "✅ #{id} подтверждён.",
        "admin.payment_rejected": "❌ #{id} отклонён.",
        "admin.approve": "✅ Подтвердить",
        "admin.reject": "❌ Отклонить",
        "lang.name": "🇷🇺 Русский",
        "start.greeting": (
            "Привет, {name}!\n\n"
            "Отправьте ссылку — я скачаю видео или музыку.\n\n"
            "Поддерживаются: {platforms}"
        ),
        "start.choose_language": "Выберите язык:",
        "cmd.start": "Начать",
        "cmd.help": "Помощь и поддерживаемые платформы",
        "cmd.tarix": "Мои загрузки",
        "cmd.sozlamalar": "Качество и язык",
        "cmd.pro": "PRO — без подписок и рекламы",
        "profile.description": (
            "Скачивает видео и музыку из соцсетей.\n\n✓ Без водяных знаков, в оригинальном качестве\n✓ Файлы до 2 ГБ\n✓ Качество выбираете сами — от 360p до 1080p или только звук\n✓ Карусель Instagram целиком: все фото и видео\n✓ История сохраняется, повторная загрузка бесплатна\n\nYouTube · Instagram · Facebook · X · VK · Pinterest\n\nПришлите ссылку — и всё."
        ),
        "profile.short_description": (
            "Загрузчик видео и музыки. Без водяных знаков, до 2 ГБ, с выбором качества. YouTube, Instagram и другие."
        ),
        "help.text": (
            "<b>Как пользоваться?</b>\n\n"
            "Просто отправьте ссылку. Выберите качество — я скачаю.\n\n"
            "<b>Команды</b>\n"
            "/start — начать\n"
            "/tarix — история загрузок\n"
            "/sozlamalar — качество и язык\n"
            "/pro — без ограничений\n"
            "/help — эта справка"
        ),
        "download.detecting": "🔎 Проверяю ссылку…",
        "download.queued": "⏳ В очереди…",
        "download.working": "⬇️ Загружаю…",
        "download.working_percent": "⬇️ Загружаю… {percent}%",
        "download.uploading": "📤 Отправляю…",
        "download.from_cache": "⚡️ Из кэша",
        "download.caption": "📥 Скачано через @{bot_username}",
        "download.caption_titled": "<b>{title}</b>\n\n📥 Скачано через @{bot_username}",
        "download.choose_quality": "<b>{title}</b>\n\nВыберите качество:",
        "download.quality_button": "{quality} · {size}",
        "download.quality_button_unknown": "{quality}",
        "download.remaining": "Осталось сегодня: {remaining}",
        "download.unlimited": "Без ограничений",
        "gate.title": "⚠️ Подпишитесь на каналы спонсоров:",
        "gate.subscribe_button": "➕ {title}",
        "gate.check_button": "✅ Проверить",
        "gate.pro_button": "💎 PRO — без подписок и рекламы",
        "paid.gate_button": "⭐ {stars} Stars — получить сразу",
        "paid.quality_button": "{quality} · ⭐ {stars} Stars",
        "paid.caption": "🔓 {title}",
        "paid.thanks": "✅ Оплата получена, спасибо!",
        "paid.unavailable": "❌ Файл сейчас недоступен для покупки.",
        "gate.not_subscribed": "❌ Вы подписались не на все каналы.",
        "gate.passed": "✅ Спасибо! Продолжаю загрузку…",
        "error.unknown": "❌ Неожиданная ошибка. Попробуйте позже.",
        "error.configuration": "❌ Сервис не настроен. Обратитесь к администратору.",
        "error.unsupported_url": "❌ Не распознал ссылку. Поддерживаются: {platforms}",
        "error.media_not_found": "❌ Медиа не найдено. Возможно, удалено или закрыто.",
        "error.media_too_large": "❌ Файл слишком большой ({size} МБ). Лимит: {limit} МБ.",
        "error.extract_failed": "❌ Не удалось скачать. Проверьте ссылку.",
        "error.rate_limited": "⏳ Слишком быстро. Повторите через {seconds} с.",
        "error.daily_limit": (
            "📊 Дневной лимит исчерпан ({limit}).\n\n"
            "Обновится завтра, или оформите PRO — без ограничений."
        ),
        "error.concurrency_limit": "⏳ Дождитесь окончания текущей загрузки.",
        "error.bot_busy": "⏳ Бот сейчас загружен. Попробуйте через пару минут.",
        "error.no_disk_space": "⏳ На сервере временно не хватает места. Попробуйте чуть позже.",
        "error.subscription_required": "⚠️ Сначала подпишитесь на каналы спонсоров.",
        "error.payment_failed": "❌ Платёж не прошёл.",
        "error.maintenance": "🛠 Ведутся технические работы. Зайдите позже.",
        "platform_note.tiktok": "⚠️ TikTok заблокирован на сетевом уровне в Узбекистане — это не ограничение бота. Вернём, как только блокировку снимут.",
        "error.platform_disabled": (
            "⏸ {platform} временно отключён.\n\nСейчас доступны: {platforms}"
        ),
        "error.media_tool_failed": "❌ Не удалось обработать видео.",
        "error.ffmpeg_missing": "❌ Сервер не настроен (нет ffmpeg).",
        "error.setting_unknown": "❌ Такой настройки нет.",
        "error.setting_invalid": "❌ Неверное значение: {detail}",
        "history.empty": "📭 Вы ещё ничего не скачивали.",
        "history.title": "📁 <b>История загрузок</b>",
        "history.item": "{index}. {title} · {quality}",
        "history.redownload": "♻️ Скачать снова",
        "settings.title": "⚙️ <b>Настройки</b>",
        "settings.quality": "Качество: {quality}",
        "settings.quality_unset": "Спрашивать каждый раз",
        "settings.language": "Язык: {language}",
        "settings.saved": "✅ Сохранено.",
        "settings.ask_quality": "Выберите качество по умолчанию:",
        "pro.title": "💎 <b>Подписка PRO</b>",
        "pro.benefits": (
            "• Без лимитов\n"
            "• Без каналов спонсоров\n"
            "• Без рекламы\n"
            "• Несколько загрузок одновременно"
        ),
        "pro.price": "Цена: {stars} ⭐ или {uzs} сум / {days} дней",
        "pro.buy_stars": "⭐ Оплатить Stars",
        "pro.buy_other": "💳 Click / Payme / Карта",
        "pro.active": "✅ PRO активен до {expires}",
        "pro.activated": "🎉 PRO активирован! Действует до {expires}",
        "admin.denied": "⛔️ Нет доступа.",
        "admin.panel": "🛠 <b>Админ-панель</b>",
        "admin.settings": "⚙️ Настройки",
        "admin.stats": "📊 Статистика",
        "admin.sponsors": "🏢 Спонсоры",
        "admin.payments": "💳 Платежи",
        "admin.setting_prompt": "<b>{key}</b>\n{description}\n\nСейчас: <code>{value}</code>",
        "admin.setting_updated": "✅ <b>{key}</b> = <code>{value}</code>",
        "admin.setting_reset": "↩️ <b>{key}</b> сброшена к значению по умолчанию.",
        "admin.secret_masked": "••••••",
        "common.back": "⬅️ Назад",
        "common.cancel": "❌ Отмена",
        "common.yes": "✅ Да",
        "common.no": "❌ Нет",
    },
    "en": {
        "admin.broadcast_usage": "Usage:\n<code>/reklama Message text</code>",
        "admin.broadcast_started": "📣 Broadcast started: {count} users.",
        "admin.broadcast_done": "📣 <b>Broadcast finished</b>\n\nSent: <b>{sent}</b> / {total}\nBlocked: {blocked}\nDaily cap: {limited}\nErrors: {failed}",
        "admin.broadcast_disabled": "❌ Ads are disabled in settings.",
        "admin.broadcast": "📣 Broadcast",
        "error.slot_taken": "❌ That slot is taken for the chosen period.",
        "error.slot_out_of_range": "❌ Invalid slot number (1..{maximum}).",
        "admin.sponsor_list": "🏢 <b>Sponsors</b> ({count})",
        "admin.sponsor_empty": "📭 No sponsors yet. Add one: /homiy_qoshish",
        "admin.slot_list": "📅 <b>Slots</b>",
        "admin.slot_item": "#{id} · slot {slot} · {title} · {days} days left · {subs} subscribers",
        "admin.slot_empty": "📭 No active slots.",
        "admin.sponsor_added": "✅ Sponsor added: <b>{name}</b> (#{id})",
        "admin.channel_added": "✅ Channel added: <b>{title}</b> (#{id})",
        "admin.slot_rented": "✅ Slot {slot} rented for {days} days.",
        "admin.slot_report": "📊 <b>Slot #{slot}</b> — {channel}\n\nStatus: {status}\nPeriod: {starts} — {ends}\nFee: {fee} {currency}\nSubscribers: <b>{subscribers}</b>\nEver subscribed: {ever} · left: {churned}",
        "admin.slot_active": "active",
        "admin.slot_expired": "expired",
        "admin.slot_not_found": "❌ Slot #{slot_id} not found.",
        "admin.usage": "Usage:\n<code>{usage}</code>",
        "pay.stars_title": "TezSaver PRO",
        "pay.stars_description": "{days} days: unlimited downloads, no gate, no ads.",
        "pay.method_p2p": "💳 Card transfer",
        "pay.p2p_instructions": "💳 <b>Card payment</b>\n\nCard: <code>{card}</code>\nHolder: <b>{holder}</b>\nAmount: <b>{amount} UZS</b>\n\nAfter paying, <b>send the receipt photo here</b>. An administrator will check it and activate PRO.",
        "pay.p2p_not_configured": "❌ Card payment is not configured yet.",
        "pay.receipt_received": "✅ Receipt received. An administrator will review it.",
        "pay.receipt_expected": "📸 Please send a photo of the receipt.",
        "pay.approved": "🎉 Your payment has been confirmed!",
        "pay.rejected": "❌ Your payment was rejected. {note}",
        "admin.payment_queue": "💳 <b>Payments awaiting review</b> ({count})",
        "admin.payment_item": "#{id} · {amount} {currency} · {provider}",
        "admin.payment_empty": "📭 No payments awaiting review.",
        "admin.payment_approved": "✅ #{id} approved.",
        "admin.payment_rejected": "❌ #{id} rejected.",
        "admin.approve": "✅ Approve",
        "admin.reject": "❌ Reject",
        "lang.name": "🇬🇧 English",
        "start.greeting": (
            "Hi, {name}!\n\n"
            "Send me a link and I will download the video or music.\n\n"
            "Supported: {platforms}"
        ),
        "start.choose_language": "Choose your language:",
        "cmd.start": "Start",
        "cmd.help": "Help and supported platforms",
        "cmd.tarix": "My downloads",
        "cmd.sozlamalar": "Quality and language",
        "cmd.pro": "PRO — no gate, no ads",
        "profile.description": (
            "Downloads video and music from social networks.\n\n✓ No watermarks, original quality\n✓ Files up to 2 GB\n✓ You pick the quality — 360p to 1080p, or audio only\n✓ Full Instagram carousels: every photo and video\n✓ History is kept, re-downloads are free\n\nYouTube · Instagram · Facebook · X · VK · Pinterest\n\nSend a link — that's it."
        ),
        "profile.short_description": (
            "Video and music downloader. No watermarks, up to 2 GB, with quality choice. YouTube, Instagram and more."
        ),
        "help.text": (
            "<b>How to use</b>\n\n"
            "Just send a link. Pick a quality and I will download it.\n\n"
            "<b>Commands</b>\n"
            "/start — begin\n"
            "/tarix — download history\n"
            "/sozlamalar — quality and language\n"
            "/pro — unlimited access\n"
            "/help — this help"
        ),
        "download.detecting": "🔎 Checking the link…",
        "download.queued": "⏳ Queued…",
        "download.working": "⬇️ Downloading…",
        "download.working_percent": "⬇️ Downloading… {percent}%",
        "download.uploading": "📤 Sending…",
        "download.from_cache": "⚡️ From cache",
        "download.caption": "📥 Downloaded via @{bot_username}",
        "download.caption_titled": "<b>{title}</b>\n\n📥 Downloaded via @{bot_username}",
        "download.choose_quality": "<b>{title}</b>\n\nChoose a quality:",
        "download.quality_button": "{quality} · {size}",
        "download.quality_button_unknown": "{quality}",
        "download.remaining": "Left today: {remaining}",
        "download.unlimited": "Unlimited",
        "gate.title": "⚠️ Subscribe to our sponsor channels to download:",
        "gate.subscribe_button": "➕ {title}",
        "gate.check_button": "✅ Check",
        "gate.pro_button": "💎 PRO — no gate, no ads",
        "paid.gate_button": "⭐ {stars} Stars — get it now",
        "paid.quality_button": "{quality} · ⭐ {stars} Stars",
        "paid.caption": "🔓 {title}",
        "paid.thanks": "✅ Payment received, thank you!",
        "paid.unavailable": "❌ The file is not on sale right now.",
        "gate.not_subscribed": "❌ You have not joined every channel yet.",
        "gate.passed": "✅ Thanks! Continuing…",
        "error.unknown": "❌ Unexpected error. Please try again later.",
        "error.configuration": "❌ Service is not configured. Contact the administrator.",
        "error.unsupported_url": "❌ I do not recognise this link. Supported: {platforms}",
        "error.media_not_found": "❌ Media not found. It may be deleted or private.",
        "error.media_too_large": "❌ File is too large ({size} MB). Limit: {limit} MB.",
        "error.extract_failed": "❌ Download failed. Check the link and try again.",
        "error.rate_limited": "⏳ Too fast. Try again in {seconds}s.",
        "error.daily_limit": (
            "📊 Daily limit reached ({limit}).\n\n"
            "It resets tomorrow, or get PRO for unlimited downloads."
        ),
        "error.concurrency_limit": "⏳ Wait for your current download to finish.",
        "error.bot_busy": "⏳ The bot is busy right now. Try again in a minute or two.",
        "error.no_disk_space": "⏳ The server is temporarily out of space. Please try again shortly.",
        "error.subscription_required": "⚠️ Please subscribe to the sponsor channels first.",
        "error.payment_failed": "❌ Payment failed.",
        "error.maintenance": "🛠 Maintenance in progress. Please come back later.",
        "platform_note.tiktok": "⚠️ TikTok is blocked at the network level in Uzbekistan — not a limitation of this bot. It returns as soon as the block lifts.",
        "error.platform_disabled": (
            "⏸ {platform} is currently disabled.\n\nAvailable now: {platforms}"
        ),
        "error.media_tool_failed": "❌ Could not process the video.",
        "error.ffmpeg_missing": "❌ Server is not configured (ffmpeg missing).",
        "error.setting_unknown": "❌ No such setting.",
        "error.setting_invalid": "❌ Invalid value: {detail}",
        "history.empty": "📭 You have not downloaded anything yet.",
        "history.title": "📁 <b>Download history</b>",
        "history.item": "{index}. {title} · {quality}",
        "history.redownload": "♻️ Download again",
        "settings.title": "⚙️ <b>Settings</b>",
        "settings.quality": "Quality: {quality}",
        "settings.quality_unset": "Ask every time",
        "settings.language": "Language: {language}",
        "settings.saved": "✅ Saved.",
        "settings.ask_quality": "Choose your default quality:",
        "pro.title": "💎 <b>PRO subscription</b>",
        "pro.benefits": (
            "• Unlimited downloads\n• No sponsor channels\n• No ads\n• Several downloads at once"
        ),
        "pro.price": "Price: {stars} ⭐ or {uzs} UZS / {days} days",
        "pro.buy_stars": "⭐ Pay with Stars",
        "pro.buy_other": "💳 Click / Payme / Card",
        "pro.active": "✅ PRO active until {expires}",
        "pro.activated": "🎉 PRO activated! Valid until {expires}",
        "admin.denied": "⛔️ Access denied.",
        "admin.panel": "🛠 <b>Admin panel</b>",
        "admin.settings": "⚙️ Settings",
        "admin.stats": "📊 Statistics",
        "admin.sponsors": "🏢 Sponsors",
        "admin.payments": "💳 Payments",
        "admin.setting_prompt": "<b>{key}</b>\n{description}\n\nCurrent: <code>{value}</code>",
        "admin.setting_updated": "✅ <b>{key}</b> = <code>{value}</code>",
        "admin.setting_reset": "↩️ <b>{key}</b> reset to its default.",
        "admin.secret_masked": "••••••",
        "common.back": "⬅️ Back",
        "common.cancel": "❌ Cancel",
        "common.yes": "✅ Yes",
        "common.no": "❌ No",
    },
}

#: Tarjima topilmaganda ishlatiladigan til.
FALLBACK_LANGUAGE: Final[str] = "uz"
