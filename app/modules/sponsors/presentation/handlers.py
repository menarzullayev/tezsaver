"""Homiy boshqaruvi — admin uchun.

v1 da boshqaruv qo'lda (ADR-007): admin buyruq bilan homiy, kanal va slot
qo'shadi. Ma'lumotlar modeli self-service uchun tayyor, shuning uchun v2 da
faqat mijoz kabineti UI si qo'shiladi.
"""

from __future__ import annotations

import html

import structlog
from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, ChatJoinRequest, ChatMemberUpdated, Message

from app.infrastructure.container import Container
from app.shared.core.errors import TezSaverError
from app.shared.i18n.translator import BoundTranslator

logger = structlog.get_logger(__name__)


#: Buyruqlar uchun foydalanish namunalari.
def _usage(t: BoundTranslator, key: str) -> str:
    """Foydalanish matni — burchakli qavslar ekranlangan holda.

    `admin.usage` matnni `<code>` ichiga oladi va HTML rejimida yuboriladi,
    `USAGE` qiymatlarida esa `<homiy_id>` kabi o'rin egallovchilar bor.
    Ekranlanmasa Telegram butun xabarni rad etadi ("Unsupported start tag")
    va buyruq JIMGINA javobsiz qoladi: to'rtta admin buyrug'i argumentsiz
    chaqirilganda aynan shunday bo'lgan.
    """
    return t("admin.usage", usage=html.escape(USAGE[key], quote=False))


USAGE = {
    "homiy_qoshish": "/homiy_qoshish Nomi | @kontakt",
    "kanal_qoshish": "/kanal_qoshish <homiy_id> | <chat_id> | Nomi | havola",
    "slot_ijara": "/slot_ijara <kanal_id> | <slot> | <kun> | <narx>",
    "slot_hisobot": "/slot_hisobot <slot_id>",
    "kanal_rejimi": "/kanal_rejimi <kanal_id> | avto|qo'lda",
}


async def channel_mode(
    message: Message,
    command: CommandObject,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """`/kanal_rejimi <kanal_id> | avto|qo'lda` — kirish so'rovlarini kim tasdiqlaydi."""
    if not is_admin:
        return
    parts = [p.strip() for p in (command.args or "").split("|")]
    if len(parts) != 2 or not parts[0].isdigit():
        await message.answer(_usage(t, "kanal_rejimi"), parse_mode="HTML")
        return

    mode = parts[1].lower()
    if mode not in ("avto", "qo'lda", "qolda"):
        await message.answer(_usage(t, "kanal_rejimi"), parse_mode="HTML")
        return

    try:
        channel = await container.sponsors.set_auto_approve(int(parts[0]), enabled=mode == "avto")
    except TezSaverError as exc:
        await message.answer(str(exc))
        return

    state = "avtomatik tasdiqlanadi" if channel.auto_approve else "qo'lda tasdiqlanadi"
    await message.answer(
        f"✅ <b>{html.escape(channel.title, quote=False)}</b> — kirish so'rovlari {state}.",
        parse_mode="HTML",
    )


#: Bot shu holatlarda kanalga kira olmaydi.
_LOST_ACCESS = ("left", "kicked", "restricted")


async def track_bot_access(update: ChatMemberUpdated, container: Container) -> None:
    """Bot homiy kanalidan chiqarilsa, kanalni gate'dan olib tashlaydi.

    Bu jimgina to'liq to'xtash holati: bot admin bo'lmasa `getChatMember`
    "chat not found" beradi, ya'ni **hech kim** hech narsa yuklay olmaydi —
    faqat o'sha homiy emas, hamma. Va bot yiqilmagani uchun `OnFailure` ham
    ishlamaydi.

    `administrator` dan `member` ga tushish ham kifoya: kanalda a'zolikni
    faqat admin o'qiy oladi.
    """
    status = update.new_chat_member.status
    if status not in _LOST_ACCESS and status != "member":
        return

    channel = await container.sponsors.deactivate_channel(update.chat.id)
    if channel is None:
        return
    await container.gate.forget_known_chats()

    logger.warning(
        "removed_from_sponsor_channel",
        channel_title=channel.title,
        chat_id=update.chat.id,
    )
    await _alert_admins(
        update,
        container,
        f"⚠️ <b>{html.escape(channel.title, quote=False)}</b> kanalida bot huquqini yo'qotdi.\n"
        f"Homiy: {html.escape(channel.sponsor.name, quote=False)}\n"
        f"Kanal gate'dan olib tashlandi — qolgan botlar ishlashda davom etmoqda.\n"
        f"Slot bekor qilinmadi.",
    )


async def _channel_problem(message: Message, chat_id: int) -> str | None:
    """Kanal gate uchun yaroqli bo'lmasa sababini qaytaradi, aks holda `None`.

    Tekshiruv **yozishdan oldin** bo'lishi shart. Noto'g'ri `chat_id` yoki
    admin bo'lmagan bot bazaga tushsa, gate o'sha kanalga obunani talab
    qiladi, `getChatMember` esa "chat not found" beradi — natijada **hech
    kim** hech narsa yuklay olmaydi. Va bunday holatda `my_chat_member`
    yangilanishi ham kelmaydi, ya'ni o'z-o'zidan tuzalmaydi.
    """
    if message.bot is None:  # pragma: no cover — aiogram har doim biriktiradi
        return None
    try:
        chat = await message.bot.get_chat(chat_id)
    except TelegramAPIError:
        return (
            f"❌ <code>{chat_id}</code> topilmadi.\n"
            "Bot shu kanalda admin ekanini va ID to'g'ri ko'chirilganini tekshiring."
        )

    try:
        me = await message.bot.get_me()
        member = await message.bot.get_chat_member(chat_id, me.id)
    except TelegramAPIError as exc:  # pragma: no cover — getChat o'tgach kam uchraydi
        return f"❌ A'zolikni tekshirib bo'lmadi: {exc.message}"

    if member.status != "administrator":
        chat_title = html.escape(str(chat.title), quote=False)
        status = html.escape(str(member.status), quote=False)
        return (
            f"❌ Bot <b>{chat_title}</b> kanalida admin emas (holati: {status}).\n"
            "A'zolikni faqat admin o'qiy oladi — gate ishlamaydi."
        )
    return None


async def _alert_admins(update: ChatMemberUpdated, container: Container, text: str) -> None:
    """Adminlarga ogohlantirish yuboradi."""
    if update.bot is None:  # pragma: no cover — aiogram har doim biriktiradi
        return
    dynamic = await container.settings.get_list("service.admin_ids")
    for admin_id in {
        *container.bootstrap.BOOTSTRAP_ADMIN_IDS,
        *(int(item) for item in dynamic),
    }:
        try:
            await update.bot.send_message(chat_id=admin_id, text=text, parse_mode="HTML")
        except Exception as exc:
            logger.warning("admin_warning_failed", admin_id=admin_id, error=str(exc))


async def track_membership(update: ChatMemberUpdated, container: Container) -> None:
    """Homiy kanaliga qo'shilish va undan chiqishni qayd etadi.

    Bot kanalda admin bo'lgani uchun Telegram ikkalasini ham **darhol**
    xabar qiladi.

    Chiqish yozib qo'yiladi: usiz a'zolik keshi eskirgunicha odam obunachi
    bo'lib sanalardi va homiyga haqiqatdan katta raqam ko'rsatilardi.

    Qo'shilishda esa faqat kesh bekor qilinadi. 2026-09-10 jonli sinovda
    topildi: kanalga a'zo bo'lgan odam «Tasdiqlash» o'rniga YANGI HAVOLA
    yuborsa, gate uni o'sha kanalga qayta chaqirardi — 10 daqiqagacha
    (`cache.subscription_ttl_seconds`). «Tasdiqlash» keshni majburan
    yangilagani uchun bu faqat o'sha yo'ldan yurmaganlarda ko'rinardi va
    bot buzuqday tuyulardi.
    """
    if not await container.gate.should_auto_approve(update.chat.id):
        # Bizga tegishli bo'lmagan kanal — bot boshqa joylarda ham admin.
        return

    if update.new_chat_member.status not in ("left", "kicked"):
        await container.gate.invalidate_membership(update.chat.id, update.new_chat_member.user.id)
        return
    marked = await container.gate.mark_left(update.chat.id, update.new_chat_member.user.id)
    if marked:
        logger.info(
            "left_channel",
            user_id=update.new_chat_member.user.id,
            chat_id=update.chat.id,
            slots=marked,
        )


async def approve_join_request(request: ChatJoinRequest, container: Container) -> None:
    """Homiy kanaliga kelgan kirish so'rovini tasdiqlaydi.

    Kanal "kirish so'rovi bilan" rejimida bo'lsa, havolani bosgan foydalanuvchi
    a'zo bo'lmaydi — so'rovi navbatga tushadi. Uni hech kim tasdiqlamasa gate
    hech qachon o'tmaydi va o'sha kanalda homiy sloti umuman ishlamaydi.

    Bizga tegishli bo'lmagan kanallar e'tiborsiz qoldiriladi: bot boshqa
    guruhlarda ham admin bo'lishi mumkin.
    """
    if not await container.gate.should_auto_approve(request.chat.id):
        return
    try:
        await request.approve()
    except TelegramBadRequest as exc:
        # Allaqachon tasdiqlangan yoki so'rov bekor qilingan — qayta urinish
        # ma'nosiz va bu xato yuklashni to'xtatmasligi kerak.
        logger.warning("join_request_approve_failed", chat_id=request.chat.id, reason=exc.message)
        return
    # A'zolik keshi eskirdi: foydalanuvchi endi a'zo, lekin kesh "yo'q" deb
    # turgan bo'lishi mumkin — u holda gate ishlamay qolardi.
    await container.gate.invalidate_membership(request.chat.id, request.from_user.id)
    logger.info("join_request_approved", user_id=request.from_user.id, chat_id=request.chat.id)


async def list_sponsors(
    message: Message, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Homiylar va ularning kanallari."""
    if not is_admin:
        await message.answer(t("admin.denied"))
        return

    sponsors = await container.sponsors.list_sponsors()
    if not sponsors:
        await message.answer(t("admin.sponsor_empty"))
        return

    lines = [t("admin.sponsor_list", count=len(sponsors)), ""]
    for sponsor in sponsors:
        name = html.escape(sponsor.name, quote=False)
        contact = html.escape(sponsor.contact or "—", quote=False)
        lines.append(f"<b>#{sponsor.id} {name}</b> · {contact}")
        for channel in sponsor.channels:
            state = "✅" if channel.is_active else "⏸"
            title = html.escape(channel.title, quote=False)
            lines.append(f"   {state} #{channel.id} {title} ({channel.chat_id})")
    await message.answer("\n".join(lines), parse_mode="HTML")


async def add_sponsor(
    message: Message,
    command: CommandObject,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Yangi homiy qo'shadi."""
    if not is_admin:
        await message.answer(t("admin.denied"))
        return

    parts = _split(command.args, expected=1)
    if parts is None:
        await message.answer(_usage(t, "homiy_qoshish"), parse_mode="HTML")
        return

    name = parts[0]
    contact = parts[1] if len(parts) > 1 else None
    sponsor = await container.sponsors.add_sponsor(name=name, contact=contact)
    await message.answer(
        t("admin.sponsor_added", name=html.escape(sponsor.name, quote=False), id=sponsor.id),
        parse_mode="HTML",
    )


async def add_channel(
    message: Message,
    command: CommandObject,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Homiyga kanal qo'shadi."""
    if not is_admin:
        await message.answer(t("admin.denied"))
        return

    parts = _split(command.args, expected=4)
    if parts is None:
        await message.answer(_usage(t, "kanal_qoshish"), parse_mode="HTML")
        return

    try:
        sponsor_id, chat_id = int(parts[0]), int(parts[1])
    except ValueError:
        await message.answer(_usage(t, "kanal_qoshish"), parse_mode="HTML")
        return

    problem = await _channel_problem(message, chat_id)
    if problem is not None:
        await message.answer(problem, parse_mode="HTML")
        return

    channel = await container.sponsors.add_channel(
        sponsor_id=sponsor_id, chat_id=chat_id, title=parts[2], invite_link=parts[3]
    )
    # Kanal ro'yxati keshi eskirdi — usiz yangi kanalning a'zolik
    # yangilanishlari kesh muddati tugagunicha e'tiborsiz qolardi.
    await container.gate.forget_known_chats()
    await message.answer(
        t("admin.channel_added", title=html.escape(channel.title, quote=False), id=channel.id),
        parse_mode="HTML",
    )


async def rent_slot(
    message: Message,
    command: CommandObject,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Slotni ijaraga beradi."""
    if not is_admin:
        await message.answer(t("admin.denied"))
        return

    parts = _split(command.args, expected=4)
    if parts is None:
        await message.answer(_usage(t, "slot_ijara"), parse_mode="HTML")
        return

    try:
        channel_id, slot_no, days, fee = (int(part) for part in parts[:4])
    except ValueError:
        await message.answer(_usage(t, "slot_ijara"), parse_mode="HTML")
        return

    try:
        placement = await container.sponsors.rent_slot(
            channel_id=channel_id, slot_no=slot_no, days=days, fee=fee
        )
    except TezSaverError as exc:
        await message.answer(t(exc.message_key, **exc.context))
        return

    await message.answer(t("admin.slot_rented", slot=placement.slot_no, days=days))


async def show_slots(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Slotlar va ularning hisoboti.

    Obunachi soni — homiyni slotni uzaytirishga ko'ndiradigan yagona raqam.
    """
    if not is_admin:
        await callback.answer(t("admin.denied"), show_alert=True)
        return

    await container.sponsors.refresh_statuses()
    reports = await container.sponsors.list_placements()

    if not isinstance(callback.message, Message):
        await callback.answer()
        return

    if not reports:
        await callback.message.edit_text(t("admin.slot_empty"))
        await callback.answer()
        return

    lines = [t("admin.slot_list"), ""]
    for report in reports:
        lines.append(
            t(
                "admin.slot_item",
                id=report.placement_id,
                slot=report.slot_no,
                title=report.channel_title,
                days=report.days_left,
                subs=report.subscribers,
            )
        )
    await callback.message.edit_text("\n".join(lines), parse_mode="HTML")
    await callback.answer()


def _split(args: str | None, *, expected: int) -> list[str] | None:
    """`a | b | c` ko'rinishidagi argumentlarni ajratadi."""
    if not args:
        return None
    parts = [part.strip() for part in args.split("|")]
    if len(parts) < expected or not all(parts[:expected]):
        return None
    return parts


async def slot_report(
    message: Message,
    command: CommandObject,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Slot bo'yicha hisobot — homiyga ko'rsatiladigan raqamlar.

    `SponsorService.report()` yozilgan edi, lekin uni ochadigan buyruq yo'q
    edi: metod faqat testlardan chaqirilardi. Homiy bilan gaplashganda
    kerak bo'ladigan yagona ekran shu.
    """
    if not is_admin:
        await message.answer(t("admin.denied"))
        return

    parts = _split(command.args, expected=1)
    if parts is None:
        await message.answer(_usage(t, "slot_hisobot"), parse_mode="HTML")
        return

    try:
        placement_id = int(parts[0])
    except ValueError:
        await message.answer(_usage(t, "slot_hisobot"), parse_mode="HTML")
        return

    report = await container.sponsors.report(placement_id)
    if report is None:
        await message.answer(t("admin.slot_not_found", slot_id=placement_id))
        return

    await message.answer(
        t(
            "admin.slot_report",
            slot=report.slot_no,
            channel=html.escape(report.channel_title, quote=False),
            status=t("admin.slot_active") if report.is_active else t("admin.slot_expired"),
            starts=report.starts_at.strftime("%Y-%m-%d"),
            ends=report.ends_at.strftime("%Y-%m-%d"),
            fee=f"{report.fee:,}".replace(",", " "),
            currency=report.currency,
            subscribers=report.subscribers,
            ever=report.ever_subscribed,
            churned=report.churned,
        ),
        parse_mode="HTML",
    )


def build_router() -> Router:
    """Homiy handler'larini yangi routerga ulaydi."""
    router = Router(name="sponsors")
    router.chat_join_request.register(approve_join_request)
    router.chat_member.register(track_membership)
    # Filtr shart: bu router `common` dan oldin ulanadi va filtrsiz handler
    # shaxsiy chatdagi bloklash yangilanishini ham yutib yuborardi.
    router.my_chat_member.register(track_bot_access, F.chat.type != "private")
    router.message.register(channel_mode, Command("kanal_rejimi"))
    router.message.register(list_sponsors, Command("homiylar"))
    router.message.register(add_sponsor, Command("homiy_qoshish"))
    router.message.register(add_channel, Command("kanal_qoshish"))
    router.message.register(rent_slot, Command("slot_ijara"))
    router.message.register(slot_report, Command("slot_hisobot"))
    router.callback_query.register(show_slots, F.data == "adm:sponsors")
    return router
