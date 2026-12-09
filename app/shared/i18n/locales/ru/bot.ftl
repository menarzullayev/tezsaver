# ru: generated from the JSON catalogue (decision 0008, Fluent move)

admin-approve = ✅ Подтвердить
admin-bc_btn_back_menu = ⬅️ Меню
admin-bc_btn_campaigns = 📊 Кампании
admin-bc_btn_cancel = ❌ Отмена
admin-bc_btn_drafts = 📖 Черновики
admin-bc_btn_export = 📄 CSV
admin-bc_btn_help = ❓ Справка
admin-bc_btn_new = 📝 Новая рассылка
admin-bc_btn_pause = 💤 Пауза
admin-bc_btn_resume = ➡️ Продолжить
admin-bc_btn_save_draft = 💾 Сохранить
admin-bc_btn_send = 📢 Отправить ({ $count })
admin-bc_btn_send_announce = 📢 Объявление ({ $count }, без лимита)
admin-bc_btn_stats = 📈 Статистика
admin-bc_btn_stop = 🔴 Стоп
admin-bc_btn_test = 🧪 Тест
admin-bc_campaign_card =
    🗒 Кампания #{ $id }
    Статус: { $state }
    Отправлено: { $sent }/{ $total }
    CTR: { $ctr }%
admin-bc_help =
    <b>Быстрые команды</b>
    {""}
    • Кнопки — это меню
    • <code>/reklama текст</code>
admin-bc_media_preview = 📎 Медиа
admin-bc_menu_intro =
    📢 <b>Центр рассылки</b>
    {""}
    Аудитория: <b>{ $count }</b> пользователей.
admin-bc_no_content = Сначала отправьте текст или медиа.
admin-bc_paused = Пауза
admin-bc_pick_segment = 👥 <b>Выберите аудиторию</b>
admin-bc_preview =
    👁 <b>Предпросмотр</b>
    {""}
    Сегмент: { $segment }
    Аудитория: <b>{ $audience }</b>
    {""}
    { $text }
admin-bc_resumed = Продолжено
admin-bc_seg_active7 = ⚡ Активные 7 дн.
admin-bc_seg_all = 🌐 Все
admin-bc_seg_pro = ⭐ Включая PRO
admin-bc_send_content =
    ✏️ <b>Отправьте текст</b>
    {""}
    Сегмент: { $segment }
admin-bc_send_content_hint = Отправьте текст или ответьте на медиа.
admin-bc_sending = Отправка…
admin-bc_stopped = Остановлено
admin-broadcast = 📢 Рассылка
admin-broadcast_analytics_detail =
    Отправлено: { $sent }/{ $total } ({ $rate }%)
    Клики: { $clicks } · CTR { $ctr }%
admin-broadcast_analytics_header = 📈 Статистика кампаний:
admin-broadcast_api_queued = 🔗 В очереди API: #{ $id }
admin-broadcast_api_usage = Использование: /reklama_api launch TOKEN ID
admin-broadcast_control_done = ✅ #{ $id } — { $action }
admin-broadcast_control_usage = Использование: /reklama_{ $action } ID
admin-broadcast_disabled = ❌ Реклама отключена в настройках.
admin-broadcast_done =
    📢 <b>Рассылка завершена</b>
    {""}
    Отправлено: <b>{ $sent }</b> / { $total }
    Заблокировали: { $blocked }
    Дневной лимит: { $limited }
    Ошибки: { $failed }
admin-broadcast_draft_saved = 💾 Черновик #{ $id }: { $name }
admin-broadcast_draft_usage = Использование: /reklama_draft имя текст
admin-broadcast_drafts_empty = Черновиков нет.
admin-broadcast_drafts_header = 📖 Черновики:
admin-broadcast_export_done = 📄 Кампания #{ $id } CSV
admin-broadcast_export_usage = Использование: /reklama_export ID
admin-broadcast_not_found = ❌ Кампания не найдена.
admin-broadcast_queued = ⏲️ В очереди #{ $id } (job { $job })
admin-broadcast_schedule_usage = Использование: /reklama_schedule YYYY-MM-DD HH:MM текст
admin-broadcast_scheduled = ⏰ Кампания #{ $id } запланирована: { $when }
admin-broadcast_started = 📢 Рассылка начата: { $count } пользователей.
admin-broadcast_status_detail =
    {""}#{ $id } · { $state }
    Отправлено: { $sent }/{ $total }
admin-broadcast_status_header = 📊 Последние кампании:
admin-broadcast_test_fail = ❌ Тест не отправлен.
admin-broadcast_test_hint = Тест: <code>/reklama --test Текст</code>
admin-broadcast_test_ok = ✅ Тест отправлен.
admin-broadcast_usage =
    Использование:
    <code>/reklama Текст сообщения</code>
    {""}
    Premium emoji сохраняется — выберите в picker.
    Или ответом на сообщение: <code>/reklama</code>
admin-broadcast_wizard_drafts = 📖 Черновики
admin-broadcast_wizard_intro = 📢 Мастер рассылки — аудитория: { $count }
admin-broadcast_wizard_stat = 📈 Статистика
admin-broadcast_wizard_test = 🧪 Тест
admin-category_title = <b>{ $category }</b> — { $count } настроек
admin-changed = ✏️ Изменённые
admin-changed_empty = Все настройки в значениях по умолчанию.
admin-changed_title = ✏️ <b>Отличаются от значения по умолчанию</b> — { $count }
admin-channel_added = ✅ Канал добавлен: <b>{ $title }</b> (#{ $id })
admin-denied = 🚫 Нет доступа.
admin-panel = 🛠 <b>Админ-панель</b>
admin-payment_approved = ✅ #{ $id } подтверждён.
admin-payment_empty = 📥 Платежей на проверке нет.
admin-payment_item = {""}#{ $id } · { $amount } { $currency } · { $provider }
admin-payment_queue = 💳 <b>Платежи на проверке</b> ({ $count })
admin-payment_rejected = ❌ #{ $id } отклонён.
admin-payments = 💳 Платежи
admin-refund_cancel_failed = Подписка не отменена, поэтому возврат не выполнен: { $reason }
admin-refund_done = 🔄 #{ $id } возвращён, PRO отменён.
admin-refund_failed = Telegram отклонил возврат: { $reason }
admin-refund_usage = Использование: <code>/qaytarish &lt;id_платежа&gt;</code>
admin-reject = ❌ Отклонить
admin-secret_masked = ••••••
admin-setting_edit = ✏️ Изменить значение
admin-setting_edit_cancelled = 🔄 Ввод значения отменён.
admin-setting_prompt =
    <b>{ $key }</b>
    { $description }
    {""}
    Сейчас: <code>{ $value }</code>
admin-setting_reset = 🔄 <b>{ $key }</b> сброшена к значению по умолчанию.
admin-setting_reset_button = 🔄 Вернуть по умолчанию
admin-setting_updated = ✅ <b>{ $key }</b> = <code>{ $value }</code>
admin-settings = ⚙️ Настройки
admin-slot_active = активен
admin-slot_empty = 📥 Активных слотов нет.
admin-slot_expired = истёк
admin-slot_item = {""}#{ $id } · слот { $slot } · { $title } · { $days } дн. · { $subs } подписчиков
admin-slot_list = 📅 <b>Слоты</b>
admin-slot_not_found = ❌ Слот #{ $slot_id } не найден.
admin-slot_rented = ✅ Слот { $slot } арендован на { $days } дн.
admin-slot_report =
    📊 <b>Слот #{ $slot }</b> — { $channel }
    {""}
    Статус: { $status }
    Срок: { $starts } — { $ends }
    Цена: { $fee } { $currency }
    Подписчиков: <b>{ $subscribers }</b>
    Всего подписалось: { $ever } · отписалось: { $churned }
admin-sponsor_added = ✅ Спонсор добавлен: <b>{ $name }</b> (#{ $id })
admin-sponsor_empty = 📥 Спонсоров нет. Добавить: /homiy_qoshish
admin-sponsor_list = 🏪 <b>Спонсоры</b> ({ $count })
admin-sponsors = 🏪 Спонсоры
admin-stats = 📊 Статистика
admin-step_at_limit = Предел: { $value }
admin-usage =
    Использование:
    <code>{ $usage }</code>
cmd-dl = Скачать по ссылке в группе
cmd-help = Помощь и поддерживаемые платформы
cmd-pro = PRO — без каналов и рекламы
cmd-sozlamalar = Качество и язык
cmd-start = Начать
cmd-taklif = Пригласить друга и увеличить лимит
cmd-tarix = Мои загрузки
common-back = ⬅️ Назад
common-cancel = ❌ Отмена
common-no = ❌ Нет
common-yes = ✅ Да
download-caption = 📥 Скачано через @{ $bot_username }
download-caption_quoted =
    <blockquote expandable>{ $text }</blockquote>{ $meta }
    {""}
    📥 Скачано через @{ $bot_username }
download-caption_sponsor = 🏷 Спонсор: <a href="{ $link }">{ $title }</a>
download-caption_titled =
    <b>{ $title }</b>{ $meta }
    {""}
    📥 Скачано через @{ $bot_username }
download-choose_quality =
    <b>{ $title }</b>
    {""}
    Выберите качество:
download-choose_quality_desc =
    <b>{ $title }</b>
    {""}
    <blockquote>{ $description }</blockquote>
    {""}
    Выберите качество:
download-detecting = 🔎 Проверяю ссылку…
download-from_cache = ⚡️ Из кэша
download-lower_quality_button = ⬇️ Скачать в { $quality }
download-playlist_capped = Из списка взяты первые { $count } элементов.
download-quality_button = { $quality } · { $size }
download-quality_button_unknown = { $quality }
download-queued = ⏲️ В очереди…
download-remaining = Осталось сегодня: { $remaining }
download-subtitle_file = 📝 Файл субтитров
download-unlimited = Без ограничений
download-uploading = 📤 Отправляю…
download-working = ⬇️ Загружаю…
download-working_percent = ⬇️ Загружаю… { $percent }%
error-auth_required = 🔒 Платформа требует входа или подтверждения возраста. Такое медиа скачать нельзя.
error-bot_busy = ⏲️ Бот сейчас загружен. Попробуйте через пару минут.
error-concurrency_limit = ⏲️ Дождитесь окончания текущей загрузки.
error-configuration = ❌ Сервис не настроен. Обратитесь к администратору.
error-daily_limit =
    📊 Дневной лимит исчерпан ({ $limit }).
    {""}
    Обновится завтра, или оформите PRO — без ограничений.
error-extract_failed = ❌ Не удалось скачать. Проверьте ссылку.
error-ffmpeg_missing = ❌ Сервер не настроен (нет ffmpeg).
error-geo_blocked = 🌐 Медиа недоступно в вашем регионе — так ограничил источник.
error-instagram_audio_page = 🎵 Это страница музыки в Instagram — медиа с неё не скачать. Пришлите ссылку на reel с этой музыкой: пришлю видео или только звук.
error-job_timeout = ⏰ Загрузка длилась слишком долго и была остановлена. Попробуйте снова или выберите качество ниже.
error-maintenance = 🛠 Ведутся технические работы. Зайдите позже.
error-media_not_found = ❌ Медиа не найдено. Возможно, удалено или закрыто.
error-media_too_large = ❌ Файл слишком большой ({ $size } МБ). Лимит: { $limit } МБ.
error-media_tool_failed = ❌ Не удалось обработать видео.
error-network = 📶 Не удалось связаться с сервером источника. Попробуйте через пару минут.
error-no_disk_space = ⏲️ На сервере временно не хватает места. Попробуйте чуть позже.
error-payment_failed = ❌ Платёж не прошёл.
error-platform_disabled =
    ⏲️ { $platform } временно отключён.
    {""}
    Сейчас доступны: { $platforms }
error-platform_rate_limit = ⏲️ Платформа временно ограничила запросы. Попробуйте через несколько минут.
error-rate_limited = ⏲️ Слишком быстро. Повторите через { $seconds } с.
error-retry_button = 🔄 Повторить
error-setting_invalid = ❌ Неверное значение: { $detail }
error-setting_unknown = ❌ Такой настройки нет.
error-slot_out_of_range = ❌ Неверный номер слота (1..{ $maximum }).
error-slot_taken = ❌ Этот слот занят в выбранный период.
error-unknown = ❌ Неожиданная ошибка. Попробуйте позже.
error-unsupported_url = ❌ Не распознал ссылку. Поддерживаются: { $platforms }
gate-check_button = ✅ Проверить
gate-not_subscribed = ❌ Вы подписались не на все каналы.
gate-passed = ✅ Спасибо! Продолжаю загрузку…
gate-pro_button = 💎 PRO — без каналов и рекламы
gate-subscribe_button = ➕ { $title }
gate-title = ⚠️ Подпишитесь на каналы спонсоров:
group-daily_limit = ⏲️ В этой группе дневной лимит загрузок исчерпан. Напишите мне в личные сообщения — там действует ваш собственный лимит.
group-dl_usage =
    В группе отправьте так:
    {""}
    <code>/dl https://youtu.be/…</code>
    <code>/dl texno__bazzar</code>
help-privacy = 🔒 <a href="{ $url }">Политика конфиденциальности</a>
help-terms = 📄 <a href="{ $url }">Условия использования</a>
help-text =
    <b>Пришлите ссылку — и всё.</b>
    Выберите качество, я загружу.
    {""}
    <b>Полезно знать</b>
    • Файлы до 2 ГБ
    • Качество: от 360p до 1080p или только звук
    • Карусель Instagram приходит целиком — все фото и видео
    • Аватар Instagram: <code>texno__bazzar</code> или <code>@username</code>
    • Поделиться: <code>https://t.me/{ $bot }?start=ig-texno__bazzar</code>
    • Из плейлиста придут первые 10 элементов
    • Уже загруженный файл в следующий раз приходит мгновенно
    • Ссылка работает и внутри текста, и в пересланном посте
    • Нужен фрагмент? Укажите время рядом со ссылкой: <code>1:30-2:00</code>
    {""}
    <blockquote expandable><b>Не работает?</b>
    • Закрытый аккаунт или удалённый пост — скачать нельзя
    • TikTok в Узбекистане может не работать
    • Если файл слишком большой — выберите качество ниже</blockquote>
    {""}
    <b>В группе:</b> просто отправьте ссылку — <code>/dl</code> не нужен
    {""}
    Поддерживаются: { $platforms }
history-empty = 📥 Вы ещё ничего не скачивали.
history-item = { $index }. { $title } · { $quality } · { $date }
history-next = Вперёд ›
history-page = { $shown } / { $total }
history-prev = ‹ Назад
history-redownload = 🔄 Скачать снова
history-title = 📁 <b>История загрузок</b>
inline-hint = Впишите ссылку сюда
inline-no_link = Ссылка не найдена — впишите полную ссылку
inline-not_cached = Файл ещё не загружен — отправьте его боту
invite-copy = 🗒 Скопировать ссылку
invite-share = 📤 Отправить другу
invite-text =
    🎁 <b>Пригласите друга — лимит вырастет</b>
    {""}
    Ваша ссылка:
    <code>{ $link }</code>
    {""}
    За каждого, кто откроет бота по ней, вы получаете <b>+{ $bonus }</b> загрузок в день.
    {""}
    Приглашено: <b>{ $invited }</b> · дополнительный лимит: <b>+{ $earned }</b>
lang-name = 🇷🇺 Русский
language-next = Ещё языки ›
language-prev = ‹ Предыдущие
paid-caption = 🔓 { $title }
paid-gate_button = ⭐ { $stars } Stars — получить сразу
paid-quality_button = { $quality } · ⭐ { $stars } Stars
paid-thanks = ✅ Оплата получена, спасибо!
paid-unavailable = ❌ Файл сейчас недоступен для покупки.
pay-approved = 🎉 Ваш платёж подтверждён!
pay-method_p2p = 💳 Перевод на карту
pay-p2p_instructions =
    💳 <b>Оплата картой</b>
    {""}
    Карта: <code>{ $card }</code>
    Владелец: <b>{ $holder }</b>
    Сумма: <b>{ $amount } сум</b>
    {""}
    После оплаты <b>отправьте сюда фото чека</b>. Администратор проверит и активирует PRO.
pay-p2p_not_configured = ❌ Оплата картой пока не настроена.
pay-receipt_expected = 📸 Пожалуйста, отправьте фото чека.
pay-receipt_received = ✅ Чек получен. Администратор проверит и мы сообщим.
pay-refunded = 🔄 Платёж возвращён. Stars зачислены обратно, PRO отменён.
pay-rejected = ❌ Ваш платёж отклонён. { $note }
pay-renewed = 🔄 Подписка PRO продлена. Действует до: <b>{ $expires }</b>
pay-stars_description = { $days } дней: без лимитов, без каналов и рекламы.
pay-stars_title = TezSaver PRO
pay-subscription_button = ⭐ Подписаться
pay-subscription_description = { $stars } ⭐ в месяц — без лимитов, без каналов и рекламы.
pay-subscription_offer =
    <b>PRO подписка</b>
    {""}
    { $stars } ⭐ в месяц, продлевается автоматически.
    Отменить можно в любой момент в настройках Telegram.
platform-facebook = посты и reels
platform-instagram = карусель целиком, все фото и видео
platform-pinterest = видео и картинки
platform-tiktok = без водяного знака (в Узбекистане может не работать)
platform-twitter = видео и GIF
platform-vk = видео и музыка
platform-youtube = до 1080p или только аудио
platform_note-tiktok = ⚠️ TikTok может не работать из-за сетевых ограничений в Узбекистане — это не ограничение бота. Вернём, как только снимут.
pro-activated = 🎉 PRO активирован! Действует до { $expires }
pro-active = ✅ PRO активен до { $expires }
pro-benefits =
    • Дневной лимит: { $free_limit } ➡️ <b>{ $pro_limit }</b>
    • Подписка на спонсорские каналы не нужна
    • Одновременно не { $free_jobs }, а <b>{ $pro_jobs }</b> загрузки
    • Рекламные рассылки не приходят
pro-buy_other = 💳 Click / Payme / Карта
pro-buy_stars = ⭐ Оплатить Stars
pro-price = Цена: { $stars } ⭐ или { $uzs } сум / { $days } дней
pro-price_monthly = Цена: { $stars } ⭐ в месяц (продлевается) или { $uzs } сум / { $days } дней
pro-subscribe_stars = ⭐ Оформить подписку
pro-title = 💎 <b>Подписка PRO</b>
pro-unlimited = без ограничений
profile-description =
    Скачивает видео и музыку из соцсетей.
    {""}
    ✔️ Без водяных знаков, в оригинальном качестве
    ✔️ Файлы до 2 ГБ
    ✔️ Качество выбираете сами — от 360p до 1080p или только звук
    ✔️ Карусель Instagram целиком: все фото и видео
    ✔️ История сохраняется, повторная загрузка бесплатна
    {""}
    YouTube · Instagram · Facebook · X · VK · Pinterest
    {""}
    Пришлите ссылку — и всё.
profile-short_description = Загрузчик видео и музыки. Без водяных знаков, до 2 ГБ, с выбором качества. YouTube, Instagram и другие.
settings-ask_quality = Выберите качество по умолчанию:
settings-language = Язык: { $language }
settings-quality = Качество: { $quality }
settings-quality_ask = 🔁 Спрашивать каждый раз
settings-quality_unset = Спрашивать каждый раз
settings-saved = ✅ Сохранено.
settings-title = ⚙️ <b>Настройки</b>
start-account_line = 🪪 ID: <code>{ $tg_id }</code> · { $tier }
start-choose_language = Выберите язык:
start-demo_button = 🎞 Посмотреть пример
start-greeting =
    Здравствуйте, { $name }!
    {""}
    Пришлите ссылку — скачаю видео или музыку.
    {""}
    Например: <code>{ $demo_url }</code>
    {""}
    { $platforms }
    {""}
    { $extras }
    {""}
    { $status }
start-group_button = 👥 Добавить в группу
start-help_button = ❓ Как пользоваться
start-history_button = 🕓 История
start-inline_hint = 🪄 В любом чате напишите <code>@{ $bot }</code> — найду по ссылке
start-invite_button = 🎁 Пригласить друга
start-lang_button = 🌐 Язык
start-music_teaser = 🎵 С YouTube можно скачать только аудио (MP3)
start-platforms_coming = Скоро: Telegram, Reddit, Threads
start-pro_pitch = 💎 <b>PRO</b> — без рекламы, без каналов, без лимита. /pro
start-settings_button = ⚙️ Настройки
start-social_proof = 📦 Кеш: <b>{ $entries }</b> файлов · <b>{ $hits }</b> быстрых отправок
start-status_bonus = {" "}· бонус за друзей <b>+{ $bonus }</b>
start-status_free = Сегодня: <b>{ $used }/{ $limit }</b> загрузок
start-status_free_unlimited = Сегодня: <b>без ограничений</b>
start-status_pro = 💎 <b>PRO</b> · осталось { $days } дн.
start-tier_admin = Admin
start-tier_free = Free
start-tier_pro = PRO 💎
user-ads_opt_out_ok = ✅ Реклама отключена. /start чтобы вернуться
