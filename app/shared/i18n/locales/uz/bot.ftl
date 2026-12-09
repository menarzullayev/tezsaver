# uz: generated from the JSON catalogue (decision 0008, Fluent move)

admin-approve = ✅ Tasdiqlash
admin-bc_btn_back_menu = ⬅️ Menyu
admin-bc_btn_campaigns = 📊 Kampaniyalar
admin-bc_btn_cancel = ❌ Bekor
admin-bc_btn_drafts = 📖 Draftlar
admin-bc_btn_export = 📄 CSV
admin-bc_btn_help = ❓ Yordam
admin-bc_btn_new = 📝 Yangi tarqatish
admin-bc_btn_pause = 💤 Pauza
admin-bc_btn_resume = ➡️ Davom
admin-bc_btn_save_draft = 💾 Draft saqlash
admin-bc_btn_send = 📢 Yuborish ({ $count })
admin-bc_btn_send_announce = 📢 E'lon ({ $count }, limit yo'q)
admin-bc_btn_stats = 📈 Statistika
admin-bc_btn_stop = 🔴 To'xtat
admin-bc_btn_test = 🧪 Test
admin-bc_campaign_card =
    🗒 Kampaniya #{ $id }
    Holat: { $state }
    Yuborildi: { $sent }/{ $total }
    CTR: { $ctr }%
admin-bc_help =
    <b>Tez yo'llar</b>
    {""}
    • Tugmalar orqali — shu menyu
    • <code>/reklama matn</code> — darhol yuborish
    • <code>/reklama --test matn</code> — test
    • <code>/reklama --segment=uz matn</code> — segment
admin-bc_media_preview = 📎 Media xabar
admin-bc_menu_intro =
    📢 <b>Reklama markazi</b>
    {""}
    Auditoriya: <b>{ $count }</b> ta foydalanuvchi.
    Quyidagi tugmalardan foydalaning.
admin-bc_no_content = Avval matn yoki media yuboring.
admin-bc_paused = Pauza
admin-bc_pick_segment = 👥 <b>Auditoriyani tanlang</b>
admin-bc_preview =
    👁 <b>Ko'rib chiqish</b>
    {""}
    Segment: { $segment }
    Auditoriya: <b>{ $audience }</b>
    {""}
    { $text }
admin-bc_resumed = Davom etdi
admin-bc_seg_active7 = ⚡ Faol 7 kun
admin-bc_seg_all = 🌐 Barchasi
admin-bc_seg_pro = ⭐ PRO ham
admin-bc_send_content =
    ✏️ <b>Matn yuboring</b>
    {""}
    Segment: { $segment }
    {""}
    Matn, rasm yoki videoni yuboring — yoki xabarga javob qiling.
admin-bc_send_content_hint = Matn yuboring yoki media xabarga javob qiling.
admin-bc_sending = Yuborilmoqda…
admin-bc_stopped = To'xtatildi
admin-broadcast = 📢 Reklama
admin-broadcast_analytics_detail =
    Yuborildi: { $sent }/{ $total } ({ $rate }%)
    Bosish: { $clicks } · CTR { $ctr }%
admin-broadcast_analytics_header = 📈 Kampaniya statistikasi:
admin-broadcast_api_queued = 🔗 API navbatiga qo'yildi: #{ $id }
admin-broadcast_api_usage = Foydalanish: /reklama_api launch TOKEN ID
admin-broadcast_control_done = ✅ #{ $id } — { $action }
admin-broadcast_control_usage = Foydalanish: /reklama_{ $action } ID
admin-broadcast_disabled = ❌ Reklama sozlamalarda o'chirilgan.
admin-broadcast_done =
    📢 <b>Tarqatish yakunlandi</b>
    {""}
    Yuborildi: <b>{ $sent }</b> / { $total }
    Bloklagan: { $blocked }
    Kunlik limit: { $limited }
    Xatolik: { $failed }
admin-broadcast_draft_saved = 💾 Draft #{ $id }: { $name }
admin-broadcast_draft_usage = Foydalanish: /reklama_draft nom matn
admin-broadcast_drafts_empty = Draft yo'q.
admin-broadcast_drafts_header = 📖 Draftlar:
admin-broadcast_export_done = 📄 Kampaniya #{ $id } CSV
admin-broadcast_export_usage = Foydalanish: /reklama_export ID
admin-broadcast_not_found = ❌ Kampaniya topilmadi.
admin-broadcast_queued = ⏲️ Navbatga qo'yildi #{ $id } (job { $job })
admin-broadcast_schedule_usage = Foydalanish: /reklama_schedule YYYY-MM-DD HH:MM matn
admin-broadcast_scheduled = ⏰ Kampaniya #{ $id } rejalashtirildi: { $when }
admin-broadcast_started = 📢 Tarqatish boshlandi: { $count } ta foydalanuvchi.
admin-broadcast_status_detail =
    {""}#{ $id } · { $state }
    Yuborildi: { $sent }/{ $total }
admin-broadcast_status_header = 📊 Oxirgi kampaniyalar:
admin-broadcast_test_fail = ❌ Test xabar yuborilmadi.
admin-broadcast_test_hint = Test: <code>/reklama --test Matn</code>
admin-broadcast_test_ok = ✅ Test xabar yuborildi.
admin-broadcast_usage =
    Foydalanish:
    <code>/reklama Xabar matni</code>
    {""}
    Premium emoji saqlanadi — picker'dan tanlang.
    Yoki xabarga javob qilib: <code>/reklama</code>
admin-broadcast_wizard_drafts = 📖 Draftlar
admin-broadcast_wizard_intro = 📢 Broadcast wizard — auditoriya: { $count }
admin-broadcast_wizard_stat = 📈 Statistika
admin-broadcast_wizard_test = 🧪 Test yuborish
admin-category_title = <b>{ $category }</b> — { $count } ta sozlama
admin-changed = ✏️ O'zgartirilganlar
admin-changed_empty = Hamma sozlama standart holatda.
admin-changed_title = ✏️ <b>Standartdan farq qiladiganlar</b> — { $count } ta
admin-channel_added = ✅ Kanal qo'shildi: <b>{ $title }</b> (#{ $id })
admin-denied = 🚫 Ruxsat yo'q.
admin-panel = 🛠 <b>Admin panel</b>
admin-payment_approved = ✅ #{ $id } tasdiqlandi.
admin-payment_empty = 📥 Kutilayotgan to'lov yo'q.
admin-payment_item = {""}#{ $id } · { $amount } { $currency } · { $provider }
admin-payment_queue = 💳 <b>Kutilayotgan to'lovlar</b> ({ $count })
admin-payment_rejected = ❌ #{ $id } rad etildi.
admin-payments = 💳 To'lovlar
admin-refund_cancel_failed = Obuna to'xtatilmadi, shuning uchun pul qaytarilmadi: { $reason }
admin-refund_done = 🔄 #{ $id } qaytarildi va PRO bekor qilindi.
admin-refund_failed = Telegram qaytarishni rad etdi: { $reason }
admin-refund_usage = Ishlatilishi: <code>/qaytarish &lt;to'lov_id&gt;</code>
admin-reject = ❌ Rad etish
admin-secret_masked = ••••••
admin-setting_edit = ✏️ Qiymatni o'zgartirish
admin-setting_edit_cancelled = 🔄 Qiymat kiritish bekor qilindi.
admin-setting_prompt =
    <b>{ $key }</b>
    { $description }
    {""}
    Hozirgi: <code>{ $value }</code>
admin-setting_reset = 🔄 <b>{ $key }</b> standart holatga qaytarildi.
admin-setting_reset_button = 🔄 Standartga qaytarish
admin-setting_updated = ✅ <b>{ $key }</b> = <code>{ $value }</code>
admin-settings = ⚙️ Sozlamalar
admin-slot_active = faol
admin-slot_empty = 📥 Faol slot yo'q.
admin-slot_expired = muddati tugagan
admin-slot_item = {""}#{ $id } · slot { $slot } · { $title } · { $days } kun qoldi · { $subs } obunachi
admin-slot_list = 📅 <b>Slotlar</b>
admin-slot_not_found = ❌ #{ $slot_id } slot topilmadi.
admin-slot_rented = ✅ Slot { $slot } ijaraga berildi, { $days } kun.
admin-slot_report =
    📊 <b>Slot #{ $slot }</b> — { $channel }
    {""}
    Holat: { $status }
    Muddat: { $starts } — { $ends }
    Narx: { $fee } { $currency }
    Obunachilar: <b>{ $subscribers }</b>
    Jami obuna bo'lgan: { $ever } · chiqib ketgan: { $churned }
admin-sponsor_added = ✅ Homiy qo'shildi: <b>{ $name }</b> (#{ $id })
admin-sponsor_empty = 📥 Homiy yo'q. Qo'shish: /homiy_qoshish
admin-sponsor_list = 🏪 <b>Homiylar</b> ({ $count })
admin-sponsors = 🏪 Homiylar
admin-stats = 📊 Statistika
admin-step_at_limit = Chegara: { $value }
admin-usage =
    Foydalanish:
    <code>{ $usage }</code>
cmd-dl = Guruhda havolani yuklab olish
cmd-help = Yordam va qo'llab-quvvatlanadigan platformalar
cmd-pro = PRO — homiy kanalsiz va reklamasiz
cmd-sozlamalar = Sifat va til
cmd-start = Boshlash
cmd-taklif = Do'st taklif qilib limitni oshirish
cmd-tarix = Yuklaganlarim
common-back = ⬅️ Orqaga
common-cancel = ❌ Bekor qilish
common-no = ❌ Yo'q
common-yes = ✅ Ha
download-caption = 📥 @{ $bot_username } orqali yuklandi
download-caption_quoted =
    <blockquote expandable>{ $text }</blockquote>{ $meta }
    {""}
    📥 @{ $bot_username } orqali yuklandi
download-caption_sponsor = 🏷 Homiy: <a href="{ $link }">{ $title }</a>
download-caption_titled =
    <b>{ $title }</b>{ $meta }
    {""}
    📥 @{ $bot_username } orqali yuklandi
download-choose_quality =
    <b>{ $title }</b>
    {""}
    Sifatni tanlang:
download-choose_quality_desc =
    <b>{ $title }</b>
    {""}
    <blockquote>{ $description }</blockquote>
    {""}
    Sifatni tanlang:
download-detecting = 🔎 Havola tekshirilmoqda…
download-from_cache = ⚡️ Keshdan
download-lower_quality_button = ⬇️ { $quality } da yuklash
download-playlist_capped = Ro'yxatdan birinchi { $count } ta element olindi.
download-quality_button = { $quality } · { $size }
download-quality_button_unknown = { $quality }
download-queued = ⏲️ Navbatga qo'yildi…
download-remaining = Bugun qoldi: { $remaining }
download-subtitle_file = 📝 Subtitr fayli
download-unlimited = Cheklovsiz
download-uploading = 📤 Yuborilmoqda…
download-working = ⬇️ Yuklanmoqda…
download-working_percent = ⬇️ Yuklanmoqda… { $percent }%
error-auth_required = 🔒 Platforma tizimga kirishni yoki yosh tasdiqini talab qilyapti. Bunday media yuklab bo'lmaydi.
error-bot_busy = ⏲️ Bot hozir band. Bir-ikki daqiqadan so'ng qayta urinib ko'ring.
error-concurrency_limit = ⏲️ Oldingi yuklash tugashini kuting.
error-configuration = ❌ Xizmat sozlanmagan. Administratorga murojaat qiling.
error-daily_limit =
    📊 Bugungi limit tugadi ({ $limit } ta).
    {""}
    Ertaga yangilanadi yoki PRO oling — cheklovsiz bo'ladi.
error-extract_failed = ❌ Yuklab bo'lmadi. Havolani tekshirib, qayta urinib ko'ring.
error-ffmpeg_missing = ❌ Server sozlanmagan (ffmpeg yo'q).
error-geo_blocked = 🌐 Bu media sizning mintaqangizda ko'rsatilmaydi — manba shunday cheklagan.
error-instagram_audio_page = 🎵 Bu Instagram musiqa sahifasi — undan media yuklab bo'lmaydi. Shu musiqali reel havolasini yuboring: videoni yoki faqat audiosini beraman.
error-job_timeout = ⏰ Yuklash juda uzoq davom etdi va to'xtatildi. Qayta urinib ko'ring yoki pastroq sifat tanlang.
error-maintenance = 🛠 Texnik ishlar olib borilmoqda. Birozdan so'ng qayting.
error-media_not_found = ❌ Media topilmadi. Balki o'chirilgan yoki yopiq akkauntda.
error-media_too_large = ❌ Fayl juda katta ({ $size } MB). Chegara: { $limit } MB.
error-media_tool_failed = ❌ Videoni qayta ishlab bo'lmadi.
error-network = 📶 Manba serveriga ulanib bo'lmadi. Bir-ikki daqiqadan so'ng urinib ko'ring.
error-no_disk_space = ⏲️ Serverda vaqtincha joy yetishmayapti. Biroz o'tib urinib ko'ring.
error-payment_failed = ❌ To'lov amalga oshmadi.
error-platform_disabled =
    ⏲️ { $platform } hozircha o'chirib qo'yilgan.
    {""}
    Hozir ishlaydi: { $platforms }
error-platform_rate_limit = ⏲️ Platforma so'rovlarni vaqtincha cheklab qo'ydi. Bir necha daqiqadan so'ng urinib ko'ring.
error-rate_limited = ⏲️ Biroz sekinroq. { $seconds } soniyadan so'ng urinib ko'ring.
error-retry_button = 🔄 Qayta urinish
error-setting_invalid = ❌ Qiymat noto'g'ri: { $detail }
error-setting_unknown = ❌ Bunday sozlama yo'q.
error-slot_out_of_range = ❌ Slot raqami noto'g'ri (1..{ $maximum }).
error-slot_taken = ❌ Bu slot tanlangan vaqtda band.
error-unknown = ❌ Kutilmagan xatolik. Birozdan so'ng qayta urinib ko'ring.
error-unsupported_url = ❌ Bu havolani tanimadim. Qo'llab-quvvatlanadi: { $platforms }
gate-check_button = ✅ Tasdiqlash
gate-not_subscribed = ❌ Hali hammasiga obuna bo'lmadingiz.
gate-passed = ✅ Rahmat! Yuklash davom etmoqda…
gate-pro_button = 💎 PRO — homiy kanalsiz va reklamasiz
gate-subscribe_button = ➕ { $title }
gate-title = ⚠️ Yuklash uchun homiy kanallarga obuna bo'ling:
group-daily_limit = ⏲️ Bu guruhda bugungi yuklash chegarasi tugadi. Menga shaxsiy chatda yozing — u yerda o'z limitingiz ishlaydi.
group-dl_usage =
    Guruhda havolani shunday yuboring:
    {""}
    <code>/dl https://youtu.be/…</code>
    <code>/dl texno__bazzar</code>
help-privacy = 🔒 <a href="{ $url }">Maxfiylik siyosati</a>
help-terms = 📄 <a href="{ $url }">Foydalanish shartlari</a>
help-text =
    <b>Havolani yuboring — tamom.</b>
    Sifatni tanlaysiz, men yuklab beraman.
    {""}
    <b>Bilish foydali</b>
    • 2 GB gacha fayl yuboriladi
    • Sifat: 360p dan 1080p gacha yoki faqat audio
    • Instagram karuseli to'liq keladi — barcha rasm va videolar
    • Instagram profil rasmi: <code>texno__bazzar</code> yoki <code>@username</code>
    • Ulashish: <code>https://t.me/{ $bot }?start=ig-texno__bazzar</code>
    • Playlist yuborsangiz birinchi 10 tasi keladi
    • Bir marta yuklangan fayl keyingi safar darhol keladi
    • Havola gap ichida bo'lsa ham, forward qilingan postda ham ishlaydi
    • Bo'lak kerakmi? Havola yoniga vaqtni yozing: <code>1:30-2:00</code>
    {""}
    <blockquote expandable><b>Ishlamayaptimi?</b>
    • Yopiq akkaunt yoki o'chirilgan post — yuklab bo'lmaydi
    • TikTok O'zbekistonda ishlamasligi mumkin
    • Juda katta fayl bo'lsa pastroq sifatni tanlang</blockquote>
    {""}
    <b>Guruhda:</b> havolani shunchaki tashlang — <code>/dl</code> shart emas
    {""}
    Qo'llab-quvvatlanadi: { $platforms }
history-empty = 📥 Hali hech narsa yuklamagansiz.
history-item = { $index }. { $title } · { $quality } · { $date }
history-next = Keyingi ›
history-page = { $shown } / { $total }
history-prev = ‹ Oldingi
history-redownload = 🔄 Qayta yuklash
history-title = 📁 <b>Yuklashlar tarixi</b>
inline-hint = Havolani shu yerga yozing
inline-no_link = Havola topilmadi — to'liq havolani yozing
inline-not_cached = Bu fayl hali yuklanmagan — botga yuboring
invite-copy = 🗒 Havolani nusxalash
invite-share = 📤 Do'stga yuborish
invite-text =
    🎁 <b>Do'st taklif qiling — limitingiz oshadi</b>
    {""}
    Havolangiz:
    <code>{ $link }</code>
    {""}
    Kim shu havola orqali botni ochsa, sizga kuniga <b>+{ $bonus }</b> yuklash qo'shiladi.
    {""}
    Taklif qilganlaringiz: <b>{ $invited }</b> · qo'shimcha limit: <b>+{ $earned }</b>
lang-name = 🇺🇿 O'zbekcha
language-next = Yana tillar ›
language-prev = ‹ Oldingi tillar
paid-caption = 🔓 { $title }
paid-gate_button = ⭐ { $stars } Stars — darhol olish
paid-quality_button = { $quality } · ⭐ { $stars } Stars
paid-thanks = ✅ To'lov qabul qilindi, rahmat!
paid-unavailable = ❌ Fayl hozir sotuvga qo'yilmadi.
pay-approved = 🎉 To'lovingiz tasdiqlandi!
pay-method_p2p = 💳 Karta orqali o'tkazma
pay-p2p_instructions =
    💳 <b>Karta orqali to'lov</b>
    {""}
    Karta: <code>{ $card }</code>
    Egasi: <b>{ $holder }</b>
    Summa: <b>{ $amount } so'm</b>
    {""}
    To'lovdan so'ng <b>chek suratini shu yerga yuboring</b>. Admin tekshirgach PRO faollashadi.
pay-p2p_not_configured = ❌ Karta orqali to'lov hozircha sozlanmagan.
pay-receipt_expected = 📸 Iltimos, chek suratini yuboring.
pay-receipt_received = ✅ Chek qabul qilindi. Admin tekshiradi va sizga xabar beramiz.
pay-refunded = 🔄 To'lovingiz qaytarildi. Stars hisobingizga tushdi, PRO bekor qilindi.
pay-rejected = ❌ To'lovingiz rad etildi. { $note }
pay-renewed = 🔄 PRO obunangiz uzaytirildi. Amal qiladi: <b>{ $expires }</b>
pay-stars_description = { $days } kun: cheklovsiz yuklash, homiy kanalsiz va reklamasiz.
pay-stars_title = TezSaver PRO
pay-subscription_button = ⭐ Obuna bo'lish
pay-subscription_description = Oyiga { $stars } ⭐ — cheklovsiz yuklash, homiy kanalsiz va reklamasiz.
pay-subscription_offer =
    <b>PRO obuna</b>
    {""}
    Oyiga { $stars } ⭐, har oy o'zi uzayadi.
    Istalgan payt Telegram sozlamalaridan bekor qilasiz.
platform-facebook = post va reels
platform-instagram = karusel to'liq, barcha rasm va video
platform-pinterest = video va rasm
platform-tiktok = suv belgisiz (O'zbekistonda ishlamasligi mumkin)
platform-twitter = video va GIF
platform-vk = video va musiqa
platform-youtube = 1080p gacha yoki faqat audio
platform_note-tiktok = ⚠️ TikTok O'zbekistondagi tarmoq cheklovi tufayli ishlamasligi mumkin — bu bizning kamchiligimiz emas. Ochilishi bilan qaytaramiz.
pro-activated = 🎉 PRO faollashtirildi! Tugash sanasi: { $expires }
pro-active = ✅ PRO faol. Tugash sanasi: { $expires }
pro-benefits =
    • Kunlik limit: { $free_limit } ➡️ <b>{ $pro_limit }</b>
    • Homiy kanallarga obuna shart emas
    • Bir vaqtda { $free_jobs } emas, <b>{ $pro_jobs }</b> ta yuklash
    • Reklama xabarlari yubormaymiz
pro-buy_other = 💳 Click / Payme / Karta
pro-buy_stars = ⭐ Stars bilan to'lash
pro-price = Narxi: { $stars } ⭐ yoki { $uzs } so'm / { $days } kun
pro-price_monthly = Narxi: oyiga { $stars } ⭐ (o'zi uzayadi) yoki { $uzs } so'm / { $days } kun
pro-subscribe_stars = ⭐ Oylik obuna bo'lish
pro-title = 💎 <b>PRO obuna</b>
pro-unlimited = cheksiz
profile-description =
    Ijtimoiy tarmoqlardan video va musiqani yuklab beradi.
    {""}
    ✔️ Suv belgisiz, original sifatda
    ✔️ 2 GB gacha fayl
    ✔️ Sifatni o'zingiz tanlaysiz — 360p dan 1080p gacha yoki faqat audio
    ✔️ Instagram karuseli to'liq: barcha rasm va videolar
    ✔️ Yuklaganlaringiz tarixda qoladi, qayta yuklash bepul
    {""}
    YouTube · Instagram · Facebook · X · VK · Pinterest
    {""}
    Havolani tashlang — tamom.
profile-short_description = Video va musiqa yuklovchi. Suv belgisiz, 2 GB gacha, sifat tanlash bilan. YouTube, Instagram va boshqalar.
settings-ask_quality = Standart sifatni tanlang:
settings-language = Til: { $language }
settings-quality = Sifat: { $quality }
settings-quality_ask = 🔁 Har safar so'ralsin
settings-quality_unset = Har safar so'raladi
settings-saved = ✅ Saqlandi.
settings-title = ⚙️ <b>Sozlamalar</b>
start-account_line = 🪪 ID: <code>{ $tg_id }</code> · { $tier }
start-choose_language = Tilni tanlang:
start-demo_button = 🎞 Namunani ko'rish
start-greeting =
    Salom, { $name }!
    {""}
    Havolani shu yerga tashlang — video yoki musiqani yuklab beraman.
    {""}
    Masalan: <code>{ $demo_url }</code>
    {""}
    { $platforms }
    {""}
    { $extras }
    {""}
    { $status }
start-group_button = 👥 Guruhga qo'shish
start-help_button = ❓ Qanday ishlatish
start-history_button = 🕓 Tarix
start-inline_hint = 🪄 Har qanday chatda <code>@{ $bot }</code> deb yozing — havola qidiriladi
start-invite_button = 🎁 Do'st taklif qilish
start-lang_button = 🌐 Til
start-music_teaser = 🎵 YouTube havolasidan faqat audio (MP3) ham olish mumkin
start-platforms_coming = Tez orada: Telegram, Reddit, Threads
start-pro_pitch = 💎 <b>PRO</b> — reklamasiz, homiy kanalsiz, cheksiz yuklash. /pro
start-settings_button = ⚙️ Sozlamalar
start-social_proof = 📦 Kesh: <b>{ $entries }</b> fayl · <b>{ $hits }</b> marta tez yuborildi
start-status_bonus = {" "}· taklif bonusi <b>+{ $bonus }</b>
start-status_free = Bugun: <b>{ $used }/{ $limit }</b> yuklash
start-status_free_unlimited = Bugun: <b>cheksiz</b> yuklash
start-status_pro = 💎 <b>PRO</b> · { $days } kun qoldi
start-tier_admin = Admin
start-tier_free = Free
start-tier_pro = PRO 💎
user-ads_opt_out_ok = ✅ Reklama xabarlari o'chirildi. Qayta yoqish uchun /start
