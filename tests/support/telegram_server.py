"""Haqiqiy Telegram Bot API serveri (testlar uchun).

Bu **mock emas**: aiohttp asosidagi haqiqiy HTTP server bo'lib, Bot API ning
biz ishlatadigan qismini amalga oshiradi. aiogram unga haqiqiy so'rov yuboradi,
haqiqiy JSON serializatsiyasi va xatolik ishlovi sinaladi.

Server holatni xotirada saqlaydi: kanal a'zolari, yuborilgan xabarlar,
fayl identifikatorlari. Test shu holatni to'g'ridan-to'g'ri o'qiy oladi.
"""

from __future__ import annotations

import json
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, get_args

from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import (
    AcceptedGiftTypes,
    ChatFullInfo,
    ChatMemberAdministrator,
    ChatMemberBanned,
    ChatMemberLeft,
    ChatMemberMember,
    ChatMemberOwner,
    ChatMemberRestricted,
)
from aiohttp import BodyPartReader, web
from pydantic import BaseModel

#: aiohttp tavsiya qiladigan tipli kalit (`app["..."]` eskirgan).
STATE_KEY: web.AppKey[TelegramState] = web.AppKey("telegram_state")


@dataclass
class SentMessage:
    """Bot yuborgan xabar."""

    method: str
    chat_id: int
    payload: dict[str, Any]
    message_id: int


@dataclass
class TelegramState:
    """Serverning xotiradagi holati."""

    #: `(chat_id, user_id) -> a'zolik holati`
    memberships: dict[tuple[int, int], str] = field(default_factory=dict)
    #: Yuborilgan barcha xabarlar (test tekshiradi).
    sent: list[SentMessage] = field(default_factory=list)
    #: Sun'iy xatoliklar: `method -> (error_code, description)`.
    failures: dict[str, tuple[int, str]] = field(default_factory=dict)
    #: Alohida chat uchun xatoliklar: `chat_id -> (error_code, description)`.
    chat_failures: dict[int, tuple[int, str]] = field(default_factory=dict)
    #: `getChatMember` chaqiruvlari soni — keshning ishlashini o'lchash uchun.
    call_counts: dict[str, int] = field(default_factory=dict)
    bot_id: int = 424242
    chat_titles: dict[int, str] = field(default_factory=dict)
    bot_username: str = "TezSaverTestBot"
    #: `getMe` qaytaradigan nom — nom sinxronizatsiyasi testlari uchun.
    bot_name: str = "TezSaver"
    _next_message_id: int = 1000

    def next_message_id(self) -> int:
        self._next_message_id += 1
        return self._next_message_id

    def set_member(self, chat_id: int, user_id: int, status: str = "member") -> None:
        """Foydalanuvchini kanalga a'zo qilib qo'yadi."""
        self.memberships[(chat_id, user_id)] = status

    def remove_member(self, chat_id: int, user_id: int) -> None:
        """Foydalanuvchini kanaldan chiqaradi."""
        self.memberships[(chat_id, user_id)] = "left"

    floods: dict[str, list[int]] = field(default_factory=dict)

    def fail(self, method: str, code: int = 400, description: str = "Bad Request") -> None:
        """Berilgan metod uchun xatolik qaytarishni yoqadi (chaos testlari)."""
        self.failures[method] = (code, description)

    def flood(self, method: str, *, retry_after: int = 1, times: int = 1) -> None:
        """Berilgan metod `times` marta 429 qaytaradi, keyin ishlaydi.

        Telegram tezlik chegarasini taqlid qiladi: javobda
        `parameters.retry_after` bo'ladi, aiogram uni `TelegramRetryAfter`
        ga aylantiradi.

        `retry_after` musbat bo'lishi shart: aiogram `if parameters.retry_after`
        deb tekshiradi, ya'ni nol qiymat oddiy `TelegramAPIError` beradi va
        qayta urinish mantiqi umuman ishga tushmaydi.
        """
        if retry_after < 1:
            raise ValueError("retry_after musbat bo'lishi kerak, aks holda 429 tanilmaydi")
        self.floods[method] = [retry_after, times]

    def recover(self, method: str) -> None:
        """Sun'iy xatolikni o'chiradi."""
        self.failures.pop(method, None)

    def block_bot(self, chat_id: int) -> None:
        """Foydalanuvchi botni bloklaganini taqlid qiladi (403)."""
        self.chat_failures[chat_id] = (403, "Forbidden: bot was blocked by the user")

    def fail_chat(self, chat_id: int, code: int, description: str) -> None:
        """Berilgan chat uchun xatolik qaytarishni yoqadi."""
        self.chat_failures[chat_id] = (code, description)

    def messages_to(self, chat_id: int) -> list[SentMessage]:
        """Berilgan chatga yuborilgan xabarlar."""
        return [m for m in self.sent if m.chat_id == chat_id]

    def clear(self) -> None:
        """Holatni tozalaydi."""
        self.memberships.clear()
        self.floods.clear()
        self.sent.clear()
        self.failures.clear()
        self.chat_failures.clear()
        self.call_counts.clear()


def build_app(state: TelegramState) -> web.Application:
    """Bot API ni amalga oshiruvchi aiohttp ilovasini quradi."""
    app = web.Application()
    app[STATE_KEY] = state
    app.router.add_route("*", "/bot{token}/{method}", _handle)
    app.router.add_route("*", "/bot{token}/test/{method}", _handle)
    return app


async def _read_payload(request: web.Request) -> dict[str, Any]:
    """So'rov tanasini o'qiydi (JSON yoki multipart)."""
    if request.content_type == "application/json":
        body: Any = await request.json()
        return dict(body) if isinstance(body, dict) else {}
    if request.content_type.startswith("multipart/"):
        result: dict[str, Any] = {}
        reader = await request.multipart()
        while (part := await reader.next()) is not None:
            # Ichma-ich joylashgan multipart bo'limlari bizda uchramaydi.
            if not isinstance(part, BodyPartReader):
                continue
            name = part.name or ""
            if part.filename:
                result[name] = f"<file:{part.filename}>"
                await part.read()
            else:
                result[name] = (await part.text()).strip()
        return result
    return dict(await request.post())


async def _handle(request: web.Request) -> web.Response:
    """Barcha Bot API metodlarini yagona nuqtada qayta ishlaydi."""
    state = request.app[STATE_KEY]
    method = request.match_info["method"]
    state.call_counts[method] = state.call_counts.get(method, 0) + 1

    if method in state.failures:
        code, description = state.failures[method]
        return web.json_response(
            {"ok": False, "error_code": code, "description": description}, status=code
        )

    flood = state.floods.get(method)
    if flood and flood[1] > 0:
        flood[1] -= 1
        return web.json_response(
            {
                "ok": False,
                "error_code": 429,
                "description": f"Too Many Requests: retry after {flood[0]}",
                "parameters": {"retry_after": flood[0]},
            },
            status=429,
        )

    payload = await _read_payload(request)

    chat_id = payload.get("chat_id")
    if chat_id is not None and int(chat_id) in state.chat_failures:
        code, description = state.chat_failures[int(chat_id)]
        return web.json_response(
            {"ok": False, "error_code": code, "description": description}, status=code
        )

    if (tag := _bad_html(payload)) is not None:
        return web.json_response(
            {
                "ok": False,
                "error_code": 400,
                "description": (
                    f'Bad Request: can\'t parse entities: Unsupported start tag "{tag}"'
                ),
            },
            status=400,
        )

    if _empty_button(payload):
        return web.json_response(
            {
                "ok": False,
                "error_code": 400,
                "description": "Bad Request: inline keyboard button text must be non-empty",
            },
            status=400,
        )

    result = _dispatch(state, method, payload)
    if result is None:
        return web.json_response(
            {"ok": False, "error_code": 404, "description": f"Method not found: {method}"},
            status=404,
        )
    return web.json_response({"ok": True, "result": result})


#: Telegram HTML rejimida qabul qiladigan teglar.
_SUPPORTED_TAGS = frozenset(
    "b strong i em u ins s strike del span a code pre blockquote tg-spoiler tg-emoji".split()
)

_TAG = re.compile(r"</?([a-zA-Z][\w-]*)")


def _bad_html(payload: dict[str, Any]) -> str | None:
    """Telegram tanimaydigan teg bormi?

    Haqiqiy API `parse_mode=HTML` da noma'lum tegni ko'rsa butun xabarni
    rad etadi ("Unsupported start tag"). Bu server matnni umuman
    tekshirmasdi va shu sababli to'rtta admin buyrug'i jonli muhitda
    JIMGINA javobsiz qolardi: foydalanish matnidagi `<homiy_id>` kabi
    o'rin egallovchilar ekranlanmagan edi, testlar esa o'tardi.
    """
    if payload.get("parse_mode") != "HTML":
        return None
    for name in ("text", "caption"):
        value = payload.get(name)
        if not isinstance(value, str):
            continue
        for tag in _TAG.findall(value):
            if tag.lower() not in _SUPPORTED_TAGS:
                return str(tag)
    return None


def _empty_button(payload: dict[str, Any]) -> bool:
    """Bo'sh matnli tugma bormi?

    Haqiqiy Telegram bunday so'rovni butunlay rad etadi. Bu server uni
    qabul qilardi va shu sababli jiddiy nuqson testlardan o'tib ketdi:
    `RichEmojiMiddleware` faqat emojidan iborat yorliqni ikonkaga ko'chirib,
    matnni bo'shatardi — admin panelidagi HAR BIR sozlama ekrani jonli
    muhitda ochilmasdi, testlar esa yashil edi.
    """
    markup = payload.get("reply_markup")
    if isinstance(markup, str):
        try:
            markup = json.loads(markup)
        except ValueError:
            return False
    if not isinstance(markup, dict):
        return False
    rows = markup.get("inline_keyboard") or markup.get("keyboard") or []
    for row in rows:
        for button in row:
            if isinstance(button, dict) and not str(button.get("text", "")).strip():
                return True
    return False


def _dispatch(state: TelegramState, method: str, payload: dict[str, Any]) -> Any:
    """Metodni bajaradi. Noma'lum metod uchun `None`."""
    match method:
        case "getMe":
            return {
                "id": state.bot_id,
                "is_bot": True,
                "first_name": state.bot_name,
                "username": state.bot_username,
                "can_join_groups": True,
                "can_read_all_group_messages": False,
                "supports_inline_queries": True,
                "supports_guest_queries": False,
                "needs_inline_query_location": False,
                "can_connect_to_business": False,
                "has_main_web_app": False,
                "has_topics_enabled": False,
                "allows_users_to_create_topics": False,
                "has_topic_sidebar": False,
                "can_manage_bots": False,
                "supports_join_request_queries": False,
            }

        case "getChatMember":
            chat_id = int(payload["chat_id"])
            user_id = int(payload["user_id"])
            # Botning o'zi sukut bo'yicha admin: haqiqiy o'rnatishda uni
            # kanalga admin qilib qo'shish shart, va testlar buni har safar
            # takrorlamasligi kerak. Kerak bo'lsa `set_member` bilan
            # o'zgartiriladi.
            default = "administrator" if user_id == state.bot_id else "left"
            status = state.memberships.get((chat_id, user_id), default)
            return _chat_member(status, user_id)

        case "getChat":
            # Mavjud bo'lmagan kanalni sinash uchun `fail_chat` ishlatiladi —
            # u so'rov dispatcher'ga yetib borishidan oldin tutadi.
            #
            # Javob aiogram modelidan quriladi: `ChatFullInfo` majburiy
            # maydonlari versiyadan versiyaga o'zgaradi va ularni qo'lda
            # sanab chiqish har yangilanishda testlarni sindirardi.
            chat_id = int(payload["chat_id"])
            return ChatFullInfo(
                id=chat_id,
                type="channel",
                title=state.chat_titles.get(chat_id, "Sinov kanali"),
                accent_color_id=0,
                max_reaction_count=11,
                accepted_gift_types=AcceptedGiftTypes(
                    unlimited_gifts=False,
                    limited_gifts=False,
                    unique_gifts=False,
                    premium_subscription=False,
                    gifts_from_channels=False,
                ),
            ).model_dump(mode="json", exclude_none=True)

        case "sendMediaGroup":
            chat_id = int(payload["chat_id"])
            state.sent.append(SentMessage(method, chat_id, payload, 0))
            return _media_group_result(state, chat_id, payload)

        case "approveChatJoinRequest" | "declineChatJoinRequest":
            chat_id = int(payload["chat_id"])
            state.sent.append(SentMessage(method, chat_id, payload, 0))
            if method == "approveChatJoinRequest":
                state.set_member(chat_id, int(payload["user_id"]), "member")
            return True

        case "sendPaidMedia":
            # Telegram pullik xabarni oddiy `Message` sifatida qaytaradi;
            # media to'lovgacha `paid_media` ichida yashiringan bo'ladi.
            # `paid_media` ni qaytarish SHART: usiz `_remember_paid` erta
            # chiqib ketardi va sotilgan nusxa hech qachon keshlanmasdi —
            # sinovda ham, haqiqatda ham. 2026-09-10 da shu yo'l umuman
            # sinalmagani aniqlandi.
            chat_id = int(payload["chat_id"])
            message_id = state.next_message_id()
            state.sent.append(SentMessage(method, chat_id, payload, message_id))
            result = _message_result(state, "sendMessage", chat_id, message_id, payload)
            result["paid_media"] = _paid_media_result(payload)
            return result

        case (
            "sendMessage" | "sendVideo" | "sendAudio" | "sendPhoto" | "sendDocument" | "sendInvoice"
        ):
            _assert_markup_is_parsed(method, payload)
            chat_id = int(payload["chat_id"])
            message_id = state.next_message_id()
            state.sent.append(SentMessage(method, chat_id, payload, message_id))
            return _message_result(state, method, chat_id, message_id, payload)

        case "editMessageMedia":
            # Telegram tahrirlangan xabarni qaytaradi; media turi `media`
            # payload'idagi `type` dan olinadi.
            chat_id = int(payload.get("chat_id", 0))
            message_id = int(payload.get("message_id", 0))
            state.sent.append(SentMessage(method, chat_id, payload, message_id))
            raw = payload.get("media")
            spec = json.loads(raw) if isinstance(raw, str) else (raw or {})
            kind = "sendAudio" if spec.get("type") == "audio" else "sendVideo"
            return _message_result(state, kind, chat_id, message_id, payload)

        case "editMessageText" | "editMessageReplyMarkup" | "editMessageCaption":
            _assert_markup_is_parsed(method, payload)
            chat_id = int(payload.get("chat_id", 0))
            message_id = int(payload.get("message_id", 0))
            state.sent.append(SentMessage(method, chat_id, payload, message_id))
            return _message_result(state, "sendMessage", chat_id, message_id, payload)

        case (
            "answerCallbackQuery"
            | "sendChatAction"
            | "sendMessageDraft"
            | "deleteMessage"
            | "answerInlineQuery"
            | "setMyDefaultAdministratorRights"
            | "setMyCommands"
            | "setMyDescription"
            | "setMyShortDescription"
            | "setMyName"
            | "setChatMenuButton"
            | "answerPreCheckoutQuery"
            | "refundStarPayment"
            | "editUserStarSubscription"
            | "setMessageReaction"
        ):
            state.sent.append(SentMessage(method, int(payload.get("chat_id", 0)), payload, 0))
            return True

        case "createInvoiceLink":
            # Telegram to'lov havolasini qaytaradi; `subscription_period`
            # payload'da qoladi, ya'ni test uni tekshira oladi.
            state.sent.append(SentMessage(method, 0, payload, 0))
            return f"https://t.me/invoice/{payload.get('payload', 'x')}"

        case "getFile":
            return {"file_id": payload["file_id"], "file_unique_id": "u", "file_path": "a/b.mp4"}

        case _:
            return None


#: Bot API `ChatMember` variantlari — aiogram modellaridan olinadi.
_MEMBER_MODELS: dict[str, type[BaseModel]] = {
    "creator": ChatMemberOwner,
    "administrator": ChatMemberAdministrator,
    "member": ChatMemberMember,
    "restricted": ChatMemberRestricted,
    "left": ChatMemberLeft,
    "kicked": ChatMemberBanned,
}


def _chat_member(status: str, user_id: int) -> dict[str, Any]:
    """Bot API `ChatMember` obyektini quradi.

    Majburiy maydonlar aiogram modelidan **avtomatik** aniqlanadi. Ularni
    qo'lda ro'yxat qilib yozish aiogram yangilanganda buzilardi; bu yerda esa
    shakl har doim mijoz kutgan bilan mos keladi.
    """
    user = {"id": user_id, "is_bot": False, "first_name": "Test"}
    payload: dict[str, Any] = {"status": status, "user": user}

    model = _MEMBER_MODELS.get(status)
    if model is None:
        return payload

    for name, spec in model.model_fields.items():
        if name in payload or not spec.is_required():
            continue
        payload[name] = _placeholder(spec.annotation)
    return payload


def _placeholder(annotation: Any) -> Any:
    """Majburiy maydon uchun neytral qiymat.

    Union turlarida (`datetime | int` kabi) birinchi mos keladigan oddiy tur
    tanlanadi; sana maydonlari Unix vaqt sifatida beriladi, chunki Bot API
    aynan shunday qaytaradi.
    """
    options = get_args(annotation) or (annotation,)
    for option in options:
        if option is bool:
            return False
        if option is int:
            return 0
        if option is str:
            return ""
        if option is datetime:
            return 0  # Bot API sanalarni Unix vaqt sifatida yuboradi
    return None


def _paid_media_result(payload: dict[str, Any]) -> dict[str, Any]:
    """`PaidMediaInfo` — har yuborilgan element uchun bitta yozuv."""
    raw = payload.get("media", "[]")
    try:
        items = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        items = []
    if not isinstance(items, list):
        items = []
    return {
        "star_count": int(payload.get("star_count", 0)),
        "paid_media": [
            {
                "type": "video",
                "video": {
                    "file_id": f"paid-{secrets.token_hex(6)}",
                    "file_unique_id": secrets.token_hex(6),
                    "width": 480,
                    "height": 480,
                    "duration": 44,
                },
            }
            for _ in items
        ],
    }


def _media_group_result(
    state: TelegramState, chat_id: int, payload: dict[str, Any]
) -> list[dict[str, Any]]:
    """`sendMediaGroup` — har element uchun bitta xabar (Telegram massiv qaytaradi)."""
    import json as _json

    raw_media = payload.get("media", "[]")
    try:
        media_items = _json.loads(raw_media) if isinstance(raw_media, str) else raw_media
    except (ValueError, TypeError):
        media_items = []
    if not isinstance(media_items, list) or not media_items:
        media_items = [{"type": "video"}]

    messages: list[dict[str, Any]] = []
    for index, item in enumerate(media_items):
        message_id = state.next_message_id()
        message: dict[str, Any] = {
            "message_id": message_id,
            "date": 1_700_000_000,
            "chat": {"id": chat_id, "type": "private"},
            "from": {
                "id": state.bot_id,
                "is_bot": True,
                "first_name": state.bot_name,
                "username": state.bot_username,
            },
            "media_group_id": "mg-1",
        }
        media_type = item.get("type", "video") if isinstance(item, dict) else "video"
        if index == 0 and isinstance(item, dict) and item.get("caption"):
            message["caption"] = item["caption"]
        if media_type == "photo":
            message["photo"] = [
                {
                    "file_id": f"photo-{secrets.token_hex(6)}",
                    "file_unique_id": secrets.token_hex(6),
                    "width": 800,
                    "height": 600,
                    "file_size": 50_000,
                }
            ]
        else:
            message["video"] = {
                "file_id": f"video-{secrets.token_hex(6)}",
                "file_unique_id": secrets.token_hex(6),
                "width": 480,
                "height": 480,
                "duration": 30,
            }
        messages.append(message)
    return messages


def _message_result(
    state: TelegramState,
    method: str,
    chat_id: int,
    message_id: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Telegram `Message` obyektini quradi."""
    message: dict[str, Any] = {
        "message_id": message_id,
        "date": 1_700_000_000,
        "chat": {"id": chat_id, "type": "private"},
        "from": {
            "id": state.bot_id,
            "is_bot": True,
            "first_name": "TezSaver",
            "username": state.bot_username,
        },
    }
    if text := payload.get("text"):
        message["text"] = text
    if caption := payload.get("caption"):
        message["caption"] = caption
    if method == "sendVideo":
        message["video"] = {
            "file_id": f"video-{secrets.token_hex(6)}",
            "file_unique_id": secrets.token_hex(6),
            "width": 480,
            "height": 480,
            "duration": 44,
        }
    if method == "sendInvoice":
        message["invoice"] = {
            "title": payload.get("title", ""),
            "description": payload.get("description", ""),
            "start_parameter": "",
            "currency": payload.get("currency", "XTR"),
            "total_amount": 0,
        }
    if method == "sendAudio":
        message["audio"] = {
            "file_id": f"audio-{secrets.token_hex(6)}",
            "file_unique_id": secrets.token_hex(6),
            "duration": 213,
        }
    if method == "sendPhoto":
        # Telegram RO'YXAT qaytaradi — har o'lcham uchun bitta yozuv, oxirgisi
        # eng kattasi. Bu yerda ham shunday: bitta obyekt qaytarilsa kod
        # `sent.photo[-1]` ni topa olmasdi va nuqson testdan o'tib ketardi.
        unique = secrets.token_hex(6)
        message["photo"] = [
            {
                "file_id": f"photo-small-{unique}",
                "file_unique_id": f"s{unique}",
                "width": 90,
                "height": 90,
            },
            {
                "file_id": f"photo-{unique}",
                "file_unique_id": unique,
                "width": 1280,
                "height": 1280,
            },
        ]
    return message


class FastClosingSession(AiohttpSession):
    """`AiohttpSession`, lekin yopilishda kutmaydi.

    aiogram'ning `close()` metodi SSL ulanishlari uzilishi uchun qattiq
    yozilgan `asyncio.sleep(0.25)` bajaradi. Testlarda server oddiy HTTP va
    localhost'da, ya'ni kutadigan narsa yo'q — lekin `bot` fixture'ini
    ishlatadigan har bir test shu chorak soniyani to'laydi.

    O'lchandi: ~500 test, har biri 0.25 s — jami ikki daqiqaga yaqin,, ya'ni butun to'plamning
    ya'ni butun to'plamning yarmidan ko'pi va CI vaqtining aksariyati.
    """

    async def close(self) -> None:
        """Ulanishni yopadi, SSL kutishisiz."""
        if self._session is not None and not self._session.closed:
            await self._session.close()


#: Kataloglarda ishlatiladigan teglar. `parse_mode` berilmasa Telegram
#: bularni matn sifatida ko'rsatadi — foydalanuvchi `<code>` so'zini o'qiydi.
_HTML_TAGS = ("<b>", "<i>", "<u>", "<s>", "<code>", "<pre>", "<a ", "<blockquote")


def _assert_markup_is_parsed(method: str, payload: dict[str, Any]) -> None:
    """Teg yuborilib `parse_mode` berilmagan holatni ushlaydi.

    Bu jimgina nuqson: Telegram xato qaytarmaydi, shunchaki teglarni xom
    matn qilib chiqaradi. `/qaytarish` xabari aynan shu yo'l bilan
    foydalanuvchiga `<code>` ko'rsatgan edi.
    """
    text = str(payload.get("text") or payload.get("caption") or "")
    if payload.get("parse_mode"):
        return
    found = [tag for tag in _HTML_TAGS if tag in text]
    if found:
        raise AssertionError(
            f"{method}: parse_mode berilmagan, lekin teg bor {found}: {text[:120]!r}"
        )
