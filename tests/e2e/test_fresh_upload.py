"""Keshsiz yuklashda faylni Telegram'ga yuborish.

Kesh hit'i (`file_id`) keng sinalgan, DISKDAN yuborish esa yo'q edi —
holbuki har yangi media aynan shu yo'ldan o'tadi. Uchta tur uchtaga
ajraladi: rasm `sendPhoto`, audio `sendAudio`, qolgani `sendVideo`.
Rasm `sendVideo` bilan ketsa Telegram uni 0 soniyalik klip qilib
ko'rsatadi — Pinterest pinida aynan shunday bo'lgan.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from aiogram import Bot

from app.infrastructure.container import Container
from app.modules.download.infrastructure.download_service import DownloadBatch, DownloadResult
from app.modules.download.infrastructure.url_parser import parse
from app.modules.download.presentation.handlers import send_batch
from app.shared.i18n.translator import BoundTranslator, Translator
from tests.support.telegram_server import TelegramState

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 982_500
LINK = "https://www.youtube.com/watch?v=FreshUpload1"


def _batch(path: Path, media_type: str, *, cover: Path | None = None) -> DownloadBatch:
    return DownloadBatch(
        download_id=1,
        from_cache=False,
        items=[
            DownloadResult(
                download_id=1,
                from_cache=False,
                file_id=None,
                file_path=path,
                title="Yangi media",
                size=path.stat().st_size,
                duration_s=10,
                media_type=media_type,
                uploader="Muallif",
                cover_path=cover,
            )
        ],
    )


async def _send(bot: Bot, container: Container, batch: DownloadBatch) -> None:
    await send_batch(
        bot=bot,
        chat_id=USER,
        notice_message_id=None,
        container=container,
        t=BoundTranslator(Translator(container.settings), "uz"),
        batch=batch,
        parsed=parse(LINK),
        quality="720p",
    )


class TestFreshUpload:
    async def test_photo_goes_out_as_a_photo(
        self, bot: Bot, container: Container, telegram_state: TelegramState, tmp_path: Path
    ) -> None:
        photo = tmp_path / "pin.jpg"
        photo.write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 200)

        await _send(bot, container, _batch(photo, "photo"))

        assert [m.method for m in telegram_state.sent if m.method.startswith("send")] == [
            "sendPhoto"
        ]
        assert not photo.exists(), "yuborilgan fayl diskda qoldi"
        cached = await container.cache.lookup(
            platform="youtube", media_id="FreshUpload1", quality="720p"
        )
        assert cached is not None, "rasm keshlanmadi — har so'rovda qayta yuklanardi"

    async def test_audio_goes_out_as_audio_and_is_cached(
        self, bot: Bot, container: Container, telegram_state: TelegramState, tmp_path: Path
    ) -> None:
        song = tmp_path / "qo'shiq.mp3"
        song.write_bytes(b"ID3" + b"0" * 500)

        await _send(bot, container, _batch(song, "audio"))

        audios = [m for m in telegram_state.sent if m.method == "sendAudio"]
        assert audios, [m.method for m in telegram_state.sent]
        assert audios[0].payload.get("performer") == "Muallif"
        cached = await container.cache.lookup(
            platform="youtube", media_id="FreshUpload1", quality="720p"
        )
        assert cached is not None, "yangi audio keshlanmadi"

    async def test_video_cover_is_attached(
        self,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
        sample_video: Path,
        tmp_path: Path,
    ) -> None:
        """Muqova yuklab olingan bo'lsa u ham ketishi kerak — aks holda bekorga yuklangan."""
        video = tmp_path / "kino.mp4"
        shutil.copy(sample_video, video)
        cover = tmp_path / "kino.jpg"
        cover.write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 200)

        await _send(bot, container, _batch(video, "video", cover=cover))

        assert [m for m in telegram_state.sent if m.method == "sendVideo"]
        assert not cover.exists(), "muqova diskda qoldi"


class TestFreshCarousel:
    """Karusel diskdan yuborilganda HAR element alohida keshlanishi kerak.

    Kesh kaliti `item_index` ni ham o'z ichiga oladi: usiz ikkinchi
    element birinchisining o'rnini egallardi va keyingi so'rovda albom
    bitta rasmdan iborat bo'lib qolardi.
    """

    async def test_every_item_is_cached_with_its_index(
        self, bot: Bot, container: Container, telegram_state: TelegramState, tmp_path: Path
    ) -> None:
        first = tmp_path / "1.mp4"
        first.write_bytes(b"video" * 40)
        second = tmp_path / "2.jpg"
        second.write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 200)

        batch = DownloadBatch(
            download_id=2,
            from_cache=False,
            items=[
                DownloadResult(
                    download_id=2,
                    from_cache=False,
                    file_id=None,
                    file_path=path,
                    title="Albom",
                    size=path.stat().st_size,
                    duration_s=None,
                    media_type=kind,
                    item_index=index,
                )
                for index, (path, kind) in enumerate(((first, "video"), (second, "photo")))
            ],
        )

        await _send(bot, container, batch)

        assert [m for m in telegram_state.sent if m.method == "sendMediaGroup"]
        cached = await container.cache.lookup_group(
            platform="youtube", media_id="FreshUpload1", quality="720p"
        )
        assert len(cached) == 2, f"har element keshlanmadi: {cached}"
        assert [row.item_index for row in cached] == [0, 1]
        assert not first.exists() and not second.exists(), "fayllar diskda qoldi"


class TestPaidFromDisk:
    """Stars evaziga sotish — DISKDAN yuborilganda.

    Keshdagi `file_id` bilan sotish sinalgan edi, yangi yuklashni sotish
    esa yo'q — holbuki har birinchi sotuv aynan shu yo'ldan o'tadi va
    daromadning eng qimmat nuqtasi.
    """

    async def _sell(self, bot: Bot, container: Container, path: Path, *, stars: int = 15) -> None:
        await send_batch(
            bot=bot,
            chat_id=USER,
            notice_message_id=None,
            container=container,
            t=BoundTranslator(Translator(container.settings), "uz"),
            batch=_batch(path, "video"),
            parsed=parse(LINK),
            quality="720p",
            paid_stars=stars,
        )

    async def test_the_file_is_uploaded_and_the_price_is_carried(
        self, bot: Bot, container: Container, telegram_state: TelegramState, tmp_path: Path
    ) -> None:
        video = tmp_path / "sotiladi.mp4"
        video.write_bytes(b"video" * 60)

        await self._sell(bot, container, video, stars=25)

        paid = [m for m in telegram_state.sent if m.method == "sendPaidMedia"]
        assert paid, [m.method for m in telegram_state.sent]
        assert int(paid[0].payload["star_count"]) == 25
        # Narx payload'da ham ketishi kerak: `PaidMediaPurchased` to'langan
        # Stars sonini bermaydi, daromadni yozish uchun esa u kerak.
        assert paid[0].payload["payload"].endswith(":25")

    async def test_the_sold_copy_is_cached_as_paid(
        self, bot: Bot, container: Container, telegram_state: TelegramState, tmp_path: Path
    ) -> None:
        """Aks holda har sotuv faylni qaytadan yuklardi."""
        video = tmp_path / "sotiladi.mp4"
        video.write_bytes(b"video" * 60)

        await self._sell(bot, container, video)

        paid_hit = await container.cache.lookup(
            platform="youtube", media_id="FreshUpload1", quality="720p", is_paid=True
        )
        assert paid_hit is not None, "sotilgan nusxa keshlanmadi"
        free_hit = await container.cache.lookup(
            platform="youtube", media_id="FreshUpload1", quality="720p"
        )
        assert free_hit is None, "pullik nusxa bepul keshga tushdi"

    async def test_the_temp_file_is_removed(
        self, bot: Bot, container: Container, telegram_state: TelegramState, tmp_path: Path
    ) -> None:
        video = tmp_path / "sotiladi.mp4"
        video.write_bytes(b"video" * 60)

        await self._sell(bot, container, video)

        assert not video.exists()

    async def test_subtitles_are_dropped_behind_the_paywall(
        self, bot: Bot, container: Container, telegram_state: TelegramState, tmp_path: Path
    ) -> None:
        """Subtitr hujjat sifatida ketsa to'lov devoridan tashqarida qolardi."""
        video = tmp_path / "sotiladi.mp4"
        video.write_bytes(b"video" * 60)
        subtitle = tmp_path / "sotiladi.uz.srt"
        subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nsalom\n")

        batch = _batch(video, "video")
        batch.items[0].subtitle_paths.append(subtitle)
        await send_batch(
            bot=bot,
            chat_id=USER,
            notice_message_id=None,
            container=container,
            t=BoundTranslator(Translator(container.settings), "uz"),
            batch=batch,
            parsed=parse(LINK),
            quality="720p",
            paid_stars=15,
        )

        assert not [m for m in telegram_state.sent if m.method == "sendDocument"]
        assert not subtitle.exists(), "subtitle diskda qoldi"
