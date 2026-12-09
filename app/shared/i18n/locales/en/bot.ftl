# en: generated from the JSON catalogue (decision 0008, Fluent move)

admin-approve = ✅ Approve
admin-bc_btn_back_menu = ⬅️ Menu
admin-bc_btn_campaigns = 📊 Campaigns
admin-bc_btn_cancel = ❌ Cancel
admin-bc_btn_drafts = 📖 Drafts
admin-bc_btn_export = 📄 CSV
admin-bc_btn_help = ❓ Help
admin-bc_btn_new = 📝 New broadcast
admin-bc_btn_pause = 💤 Pause
admin-bc_btn_resume = ➡️ Resume
admin-bc_btn_save_draft = 💾 Save draft
admin-bc_btn_send = 📢 Send ({ $count })
admin-bc_btn_send_announce = 📢 Announce ({ $count }, no cap)
admin-bc_btn_stats = 📈 Analytics
admin-bc_btn_stop = 🔴 Stop
admin-bc_btn_test = 🧪 Test
admin-bc_campaign_card =
    🗒 Campaign #{ $id }
    Status: { $state }
    Sent: { $sent }/{ $total }
    CTR: { $ctr }%
admin-bc_help =
    <b>Quick commands</b>
    {""}
    • Buttons — this menu
    • <code>/reklama text</code>
admin-bc_media_preview = 📎 Media message
admin-bc_menu_intro =
    📢 <b>Broadcast hub</b>
    {""}
    Audience: <b>{ $count }</b> users.
admin-bc_no_content = Send text or media first.
admin-bc_paused = Paused
admin-bc_pick_segment = 👥 <b>Pick audience</b>
admin-bc_preview =
    👁 <b>Preview</b>
    {""}
    Segment: { $segment }
    Audience: <b>{ $audience }</b>
    {""}
    { $text }
admin-bc_resumed = Resumed
admin-bc_seg_active7 = ⚡ Active 7d
admin-bc_seg_all = 🌐 Everyone
admin-bc_seg_pro = ⭐ Include PRO
admin-bc_send_content =
    ✏️ <b>Send your message</b>
    {""}
    Segment: { $segment }
admin-bc_send_content_hint = Send text or reply to media.
admin-bc_sending = Sending…
admin-bc_stopped = Stopped
admin-broadcast = 📢 Broadcast
admin-broadcast_analytics_detail =
    Sent: { $sent }/{ $total } ({ $rate }%)
    Clicks: { $clicks } · CTR { $ctr }%
admin-broadcast_analytics_header = 📈 Campaign analytics:
admin-broadcast_api_queued = 🔗 Queued via API: #{ $id }
admin-broadcast_api_usage = Usage: /reklama_api launch TOKEN ID
admin-broadcast_control_done = ✅ #{ $id } — { $action }
admin-broadcast_control_usage = Usage: /reklama_{ $action } ID
admin-broadcast_disabled = ❌ Ads are disabled in settings.
admin-broadcast_done =
    📢 <b>Broadcast finished</b>
    {""}
    Sent: <b>{ $sent }</b> / { $total }
    Blocked: { $blocked }
    Daily cap: { $limited }
    Errors: { $failed }
admin-broadcast_draft_saved = 💾 Draft #{ $id }: { $name }
admin-broadcast_draft_usage = Usage: /reklama_draft name text
admin-broadcast_drafts_empty = No drafts.
admin-broadcast_drafts_header = 📖 Drafts:
admin-broadcast_export_done = 📄 Campaign #{ $id } CSV
admin-broadcast_export_usage = Usage: /reklama_export ID
admin-broadcast_not_found = ❌ Campaign not found.
admin-broadcast_queued = ⏲️ Queued #{ $id } (job { $job })
admin-broadcast_schedule_usage = Usage: /reklama_schedule YYYY-MM-DD HH:MM text
admin-broadcast_scheduled = ⏰ Campaign #{ $id } scheduled: { $when }
admin-broadcast_started = 📢 Broadcast started: { $count } users.
admin-broadcast_status_detail =
    {""}#{ $id } · { $state }
    Sent: { $sent }/{ $total }
admin-broadcast_status_header = 📊 Recent campaigns:
admin-broadcast_test_fail = ❌ Test message failed.
admin-broadcast_test_hint = Test: <code>/reklama --test Text</code>
admin-broadcast_test_ok = ✅ Test message sent.
admin-broadcast_usage =
    Usage:
    <code>/reklama Message text</code>
    {""}
    Premium emoji is preserved — pick from the emoji panel.
    Or reply to a message with: <code>/reklama</code>
admin-broadcast_wizard_drafts = 📖 Drafts
admin-broadcast_wizard_intro = 📢 Broadcast wizard — audience: { $count }
admin-broadcast_wizard_stat = 📈 Analytics
admin-broadcast_wizard_test = 🧪 Send test
admin-category_title = <b>{ $category }</b> — { $count } settings
admin-changed = ✏️ Changed
admin-changed_empty = Every setting is at its default.
admin-changed_title = ✏️ <b>Different from default</b> — { $count }
admin-channel_added = ✅ Channel added: <b>{ $title }</b> (#{ $id })
admin-denied = 🚫 Access denied.
admin-panel = 🛠 <b>Admin panel</b>
admin-payment_approved = ✅ #{ $id } approved.
admin-payment_empty = 📥 No payments awaiting review.
admin-payment_item = {""}#{ $id } · { $amount } { $currency } · { $provider }
admin-payment_queue = 💳 <b>Payments awaiting review</b> ({ $count })
admin-payment_rejected = ❌ #{ $id } rejected.
admin-payments = 💳 Payments
admin-refund_cancel_failed = The subscription was not cancelled, so no refund was made: { $reason }
admin-refund_done = 🔄 #{ $id } refunded, PRO cancelled.
admin-refund_failed = Telegram refused the refund: { $reason }
admin-refund_usage = Usage: <code>/qaytarish &lt;payment_id&gt;</code>
admin-reject = ❌ Reject
admin-secret_masked = ••••••
admin-setting_edit = ✏️ Change value
admin-setting_edit_cancelled = 🔄 Value entry cancelled.
admin-setting_prompt =
    <b>{ $key }</b>
    { $description }
    {""}
    Current: <code>{ $value }</code>
admin-setting_reset = 🔄 <b>{ $key }</b> reset to its default.
admin-setting_reset_button = 🔄 Reset to default
admin-setting_updated = ✅ <b>{ $key }</b> = <code>{ $value }</code>
admin-settings = ⚙️ Settings
admin-slot_active = active
admin-slot_empty = 📥 No active slots.
admin-slot_expired = expired
admin-slot_item = {""}#{ $id } · slot { $slot } · { $title } · { $days } days left · { $subs } subscribers
admin-slot_list = 📅 <b>Slots</b>
admin-slot_not_found = ❌ Slot #{ $slot_id } not found.
admin-slot_rented = ✅ Slot { $slot } rented for { $days } days.
admin-slot_report =
    📊 <b>Slot #{ $slot }</b> — { $channel }
    {""}
    Status: { $status }
    Period: { $starts } — { $ends }
    Fee: { $fee } { $currency }
    Subscribers: <b>{ $subscribers }</b>
    Ever subscribed: { $ever } · left: { $churned }
admin-sponsor_added = ✅ Sponsor added: <b>{ $name }</b> (#{ $id })
admin-sponsor_empty = 📥 No sponsors yet. Add one: /homiy_qoshish
admin-sponsor_list = 🏪 <b>Sponsors</b> ({ $count })
admin-sponsors = 🏪 Sponsors
admin-stats = 📊 Statistics
admin-step_at_limit = Limit: { $value }
admin-usage =
    Usage:
    <code>{ $usage }</code>
cmd-dl = Download a link in groups
cmd-help = Help and supported platforms
cmd-pro = PRO — no channel subs, no ads
cmd-sozlamalar = Quality and language
cmd-start = Start
cmd-taklif = Invite a friend and raise your limit
cmd-tarix = My downloads
common-back = ⬅️ Back
common-cancel = ❌ Cancel
common-no = ❌ No
common-yes = ✅ Yes
download-caption = 📥 Downloaded via @{ $bot_username }
download-caption_quoted =
    <blockquote expandable>{ $text }</blockquote>{ $meta }
    {""}
    📥 Downloaded via @{ $bot_username }
download-caption_sponsor = 🏷 Sponsored by <a href="{ $link }">{ $title }</a>
download-caption_titled =
    <b>{ $title }</b>{ $meta }
    {""}
    📥 Downloaded via @{ $bot_username }
download-choose_quality =
    <b>{ $title }</b>
    {""}
    Choose a quality:
download-choose_quality_desc =
    <b>{ $title }</b>
    {""}
    <blockquote>{ $description }</blockquote>
    {""}
    Choose a quality:
download-detecting = 🔎 Checking the link…
download-from_cache = ⚡️ From cache
download-lower_quality_button = ⬇️ Download in { $quality }
download-playlist_capped = Took the first { $count } items from the list.
download-quality_button = { $quality } · { $size }
download-quality_button_unknown = { $quality }
download-queued = ⏲️ Queued…
download-remaining = Left today: { $remaining }
download-subtitle_file = 📝 Subtitle file
download-unlimited = Unlimited
download-uploading = 📤 Sending…
download-working = ⬇️ Downloading…
download-working_percent = ⬇️ Downloading… { $percent }%
error-auth_required = 🔒 The platform wants a sign-in or age confirmation. This one cannot be downloaded.
error-bot_busy = ⏲️ The bot is busy right now. Try again in a minute or two.
error-concurrency_limit = ⏲️ Wait for your current download to finish.
error-configuration = ❌ Service is not configured. Contact the administrator.
error-daily_limit =
    📊 Daily limit reached ({ $limit }).
    {""}
    It resets tomorrow, or get PRO for unlimited downloads.
error-extract_failed = ❌ Download failed. Check the link and try again.
error-ffmpeg_missing = ❌ Server is not configured (ffmpeg missing).
error-geo_blocked = 🌐 This media is not available in your region — the source restricts it.
error-instagram_audio_page = 🎵 This is an Instagram music page — there is no media on it to download. Send a reel that uses this sound and I will get the video or just its audio.
error-job_timeout = ⏰ The download took too long and was stopped. Try again or pick a lower quality.
error-maintenance = 🛠 Maintenance in progress. Please come back later.
error-media_not_found = ❌ Media not found. It may be deleted or private.
error-media_too_large = ❌ File is too large ({ $size } MB). Limit: { $limit } MB.
error-media_tool_failed = ❌ Could not process the video.
error-network = 📶 Could not reach the source server. Try again in a minute or two.
error-no_disk_space = ⏲️ The server is temporarily out of space. Please try again shortly.
error-payment_failed = ❌ Payment failed.
error-platform_disabled =
    ⏲️ { $platform } is currently disabled.
    {""}
    Available now: { $platforms }
error-platform_rate_limit = ⏲️ The platform is rate-limiting requests. Try again in a few minutes.
error-rate_limited = ⏲️ Too fast. Try again in { $seconds }s.
error-retry_button = 🔄 Try again
error-setting_invalid = ❌ Invalid value: { $detail }
error-setting_unknown = ❌ No such setting.
error-slot_out_of_range = ❌ Invalid slot number (1..{ $maximum }).
error-slot_taken = ❌ That slot is taken for the chosen period.
error-unknown = ❌ Unexpected error. Please try again later.
error-unsupported_url = ❌ I do not recognise this link. Supported: { $platforms }
gate-check_button = ✅ Check
gate-not_subscribed = ❌ You have not joined every channel yet.
gate-passed = ✅ Thanks! Continuing…
gate-pro_button = 💎 PRO — no channel subs, no ads
gate-subscribe_button = ➕ { $title }
gate-title = ⚠️ Subscribe to our sponsor channels to download:
group-daily_limit = ⏲️ This group has reached today's download limit. Message me privately — your own limit applies there.
group-dl_usage =
    In a group, send:
    {""}
    <code>/dl https://youtu.be/…</code>
    <code>/dl texno__bazzar</code>
help-privacy = 🔒 <a href="{ $url }">Privacy policy</a>
help-terms = 📄 <a href="{ $url }">Terms of service</a>
help-text =
    <b>Send a link — that's it.</b>
    You pick the quality, I do the rest.
    {""}
    <b>Worth knowing</b>
    • Files up to 2 GB
    • Quality: 360p to 1080p, or audio only
    • Instagram carousels arrive whole — every photo and video
    • Instagram profile photo: <code>texno__bazzar</code> or <code>@username</code>
    • Share: <code>https://t.me/{ $bot }?start=ig-texno__bazzar</code>
    • A playlist gives you its first 10 items
    • Anything downloaded once comes back instantly next time
    • Links work inside a sentence and in forwarded posts
    • Need a clip? Put the time next to the link: <code>1:30-2:00</code>
    {""}
    <blockquote expandable><b>Not working?</b>
    • Private accounts and deleted posts cannot be fetched
    • TikTok may not work in Uzbekistan
    • If a file is too large, pick a lower quality</blockquote>
    {""}
    <b>In groups:</b> just drop the link — no <code>/dl</code> needed
    {""}
    Supported: { $platforms }
history-empty = 📥 You have not downloaded anything yet.
history-item = { $index }. { $title } · { $quality } · { $date }
history-next = Next ›
history-page = { $shown } / { $total }
history-prev = ‹ Previous
history-redownload = 🔄 Download again
history-title = 📁 <b>Download history</b>
inline-hint = Type a link here
inline-no_link = No link found — paste the full link
inline-not_cached = Not downloaded yet — send it to the bot
invite-copy = 🗒 Copy link
invite-share = 📤 Send to a friend
invite-text =
    🎁 <b>Invite a friend — your limit grows</b>
    {""}
    Your link:
    <code>{ $link }</code>
    {""}
    For each person who opens the bot through it you get <b>+{ $bonus }</b> downloads a day.
    {""}
    Invited: <b>{ $invited }</b> · extra limit: <b>+{ $earned }</b>
lang-name = 🇬🇧 English
language-next = More languages ›
language-prev = ‹ Previous
paid-caption = 🔓 { $title }
paid-gate_button = ⭐ { $stars } Stars — get it now
paid-quality_button = { $quality } · ⭐ { $stars } Stars
paid-thanks = ✅ Payment received, thank you!
paid-unavailable = ❌ The file is not on sale right now.
pay-approved = 🎉 Your payment has been confirmed!
pay-method_p2p = 💳 Card transfer
pay-p2p_instructions =
    💳 <b>Card payment</b>
    {""}
    Card: <code>{ $card }</code>
    Holder: <b>{ $holder }</b>
    Amount: <b>{ $amount } UZS</b>
    {""}
    After paying, <b>send the receipt photo here</b>. An administrator will check it and activate PRO.
pay-p2p_not_configured = ❌ Card payment is not configured yet.
pay-receipt_expected = 📸 Please send a photo of the receipt.
pay-receipt_received = ✅ Receipt received. An administrator will review it.
pay-refunded = 🔄 Your payment was refunded. The Stars are back on your balance and PRO is cancelled.
pay-rejected = ❌ Your payment was rejected. { $note }
pay-renewed = 🔄 Your PRO subscription was renewed. Valid until: <b>{ $expires }</b>
pay-stars_description = { $days } days: unlimited downloads, no channel subs, no ads.
pay-stars_title = TezSaver PRO
pay-subscription_button = ⭐ Subscribe
pay-subscription_description = { $stars } ⭐ a month — unlimited downloads, no channel subs, no ads.
pay-subscription_offer =
    <b>PRO subscription</b>
    {""}
    { $stars } ⭐ a month, renews on its own.
    Cancel any time from your Telegram settings.
platform-facebook = posts and reels
platform-instagram = full carousels, every photo and video
platform-pinterest = video and images
platform-tiktok = no watermark (may not work in Uzbekistan)
platform-twitter = video and GIFs
platform-vk = video and music
platform-youtube = up to 1080p, or audio only
platform_note-tiktok = ⚠️ TikTok may not work because of network restrictions in Uzbekistan — not a limitation of this bot. It returns as soon as they lift.
pro-activated = 🎉 PRO activated! Valid until { $expires }
pro-active = ✅ PRO active until { $expires }
pro-benefits =
    • Daily limit: { $free_limit } ➡️ <b>{ $pro_limit }</b>
    • No sponsor channels to subscribe to
    • { $pro_jobs } downloads at once instead of { $free_jobs }
    • No broadcast messages
pro-buy_other = 💳 Click / Payme / Card
pro-buy_stars = ⭐ Pay with Stars
pro-price = Price: { $stars } ⭐ or { $uzs } UZS / { $days } days
pro-price_monthly = Price: { $stars } ⭐ a month (auto-renews) or { $uzs } UZS / { $days } days
pro-subscribe_stars = ⭐ Subscribe monthly
pro-title = 💎 <b>PRO subscription</b>
pro-unlimited = unlimited
profile-description =
    Downloads video and music from social networks.
    {""}
    ✔️ No watermarks, original quality
    ✔️ Files up to 2 GB
    ✔️ You pick the quality — 360p to 1080p, or audio only
    ✔️ Full Instagram carousels: every photo and video
    ✔️ History is kept, re-downloads are free
    {""}
    YouTube · Instagram · Facebook · X · VK · Pinterest
    {""}
    Send a link — that's it.
profile-short_description = Video and music downloader. No watermarks, up to 2 GB, with quality choice. YouTube, Instagram and more.
settings-ask_quality = Choose your default quality:
settings-language = Language: { $language }
settings-quality = Quality: { $quality }
settings-quality_ask = 🔁 Ask every time
settings-quality_unset = Ask every time
settings-saved = ✅ Saved.
settings-title = ⚙️ <b>Settings</b>
start-account_line = 🪪 ID: <code>{ $tg_id }</code> · { $tier }
start-choose_language = Choose your language:
start-demo_button = 🎞 See an example
start-greeting =
    Hello, { $name }!
    {""}
    Send me a link — I'll download the video or the audio.
    {""}
    For example: <code>{ $demo_url }</code>
    {""}
    { $platforms }
    {""}
    { $extras }
    {""}
    { $status }
start-group_button = 👥 Add to group
start-help_button = ❓ How to use
start-history_button = 🕓 History
start-inline_hint = 🪄 In any chat type <code>@{ $bot }</code> — we'll find the link
start-invite_button = 🎁 Invite a friend
start-lang_button = 🌐 Language
start-music_teaser = 🎵 From YouTube you can grab audio only (MP3)
start-platforms_coming = Coming soon: Telegram, Reddit, Threads
start-pro_pitch = 💎 <b>PRO</b> — no ads, no channel subs, unlimited. /pro
start-settings_button = ⚙️ Settings
start-social_proof = 📦 Cache: <b>{ $entries }</b> files · <b>{ $hits }</b> instant sends
start-status_bonus = {" "}· invite bonus <b>+{ $bonus }</b>
start-status_free = Today: <b>{ $used }/{ $limit }</b> downloads
start-status_free_unlimited = Today: <b>unlimited</b> downloads
start-status_pro = 💎 <b>PRO</b> · { $days } days left
start-tier_admin = Admin
start-tier_free = Free
start-tier_pro = PRO 💎
user-ads_opt_out_ok = ✅ Ads disabled. Use /start to return
