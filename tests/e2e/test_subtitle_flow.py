"""Subtitle alohida `.srt` hujjat sifatida ketadi.

Videoga singdirish tekshirilmagan: u butun oqimni qayta kodlashni talab
qiladi va Telegram pleyeri tashqi trekni baribir ko'rsatmaydi. Alohida
fayl esa istalgan pleyerda ochiladi va foydalanuvchi uni saqlab qo'yadi.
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

USER = 981_400
VIDEO = "https://www.youtube.com/watch?v=SubtitleXYZ"


def _batch(video: Path, subtitles: list[Path]) -> DownloadBatch:
    return DownloadBatch(
        download_id=1,
        from_cache=False,
        items=[
            DownloadResult(
                download_id=1,
                from_cache=False,
                file_id=None,
                file_path=video,
                title="Subtitrli video",
                size=video.stat().st_size,
                duration_s=10,
                media_type="video",
                subtitle_paths=subtitles,
            )
        ],
    )


async def _send(bot: Bot, container: Container, batch: DownloadBatch, chat_id: int = USER) -> None:
    await send_batch(
        bot=bot,
        chat_id=chat_id,
        notice_message_id=None,
        container=container,
        t=BoundTranslator(Translator(container.settings), "uz"),
        batch=batch,
        parsed=parse(VIDEO),
        quality="720p",
    )


class TestSubtitleDelivery:
    async def test_srt_is_sent_as_a_document_after_the_video(
        self,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
        sample_video: Path,
        tmp_path: Path,
    ) -> None:
        video = tmp_path / "kino.mp4"
        shutil.copy(sample_video, video)
        subtitle = tmp_path / "kino.uz.srt"
        subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nsalom\n")

        await _send(bot, container, _batch(video, [subtitle]))

        methods = [m.method for m in telegram_state.sent]
        assert "sendDocument" in methods, f"subtitle yuborilmadi: {methods}"
        assert methods.index("sendVideo") < methods.index("sendDocument"), (
            "subtitle videodan oldin ketdi"
        )

    async def test_subtitle_file_is_removed_after_sending(
        self,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
        sample_video: Path,
        tmp_path: Path,
    ) -> None:
        """Aks holda har yuklash diskda `.srt` qoldirardi."""
        video = tmp_path / "kino.mp4"
        shutil.copy(sample_video, video)
        subtitle = tmp_path / "kino.uz.srt"
        subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nsalom\n")

        await _send(bot, container, _batch(video, [subtitle]))

        assert not subtitle.exists()

    async def test_no_subtitles_means_no_extra_message(
        self,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
        sample_video: Path,
        tmp_path: Path,
    ) -> None:
        """Standart holat: `downloader.subtitles` o'chiq, hujjat ham yo'q."""
        video = tmp_path / "kino.mp4"
        shutil.copy(sample_video, video)

        await _send(bot, container, _batch(video, []))

        assert not [m for m in telegram_state.sent if m.method == "sendDocument"]
