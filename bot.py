import asyncio
import html
import logging
import os
import shutil

import random
from telegram import Update
from telegram.ext import CommandHandler, ContextTypes

from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import downloader  # your yt-dlp logic

# ─── Configuration ────────────────────────────────────────────────────────────

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set in .env")

TELEGRAM_MAX_BYTES = 50 * 1024 * 1024  # 50MB

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ─── Helpers ──────────────────────────────────────────────────────────────────


def _format_duration(seconds: int) -> str:
    if not seconds:
        return "unknown"
    h, r = divmod(int(seconds), 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _cleanup(path: Path) -> None:
    try:
        if path and path.parent.exists() and path.parent.name.startswith("ytdl_"):
            shutil.rmtree(path.parent, ignore_errors=True)
        elif path and path.exists():
            path.unlink()
    except Exception:
        pass


# ─── Command Handlers ─────────────────────────────────────────────────────────


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            "<b>mos jam o download video oy :3</b>\n\n"
            "Use:\n<code>/dl &lt;YouTube URL&gt;</code>\n\n"
            "Then choose MP4 or MP3.",
            parse_mode=ParseMode.HTML,
        )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            "<b>Usage:</b>\n\n"
            "<code>/dl &lt;YouTube URL&gt;</code>\n\n"
            "🎬 MP4 = video\n"
            "🎵 MP3 = audio\n\n"
            "⚠️ Max file: 50MB\n",
            parse_mode=ParseMode.HTML,
        )


async def cmd_dl(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return

    if not context.args:
        await update.message.reply_text(
            "❌ Provide a URL.\nUsage:\n<code>/dl &lt;Video URL&gt;</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    url = context.args[0].strip()
    status_msg = await update.message.reply_text("🔍 O rok mer sin babe...")

    try:
        info = await asyncio.to_thread(downloader.get_video_info, url)
    except Exception as exc:
        logger.exception("Info fetch failed")
        await status_msg.edit_text(
            f"❌ Failed:\n<code>{html.escape(str(exc))}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    title = html.escape(info.get("title") or "Unknown")
    uploader = html.escape(info.get("uploader") or "Unknown")
    duration = _format_duration(info.get("duration"))

    key = str(status_msg.message_id)
    context.user_data[key] = url

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🎬 MP4", callback_data=f"mp4|{key}"),
            InlineKeyboardButton("🎵 MP3", callback_data=f"mp3|{key}")
        ]
    ])

    await status_msg.edit_text(
        f"🎬 <b>{title}</b>\n"
        f"👤 {uploader} | ⏱ {duration}\n\n"
        "Choose format:",
        parse_mode=ParseMode.HTML,
        reply_markup=keyboard,
    )

async def cmd_kiss(update: Update, context: ContextTypes.DEFAULT_TYPE):
  # Check if the user typed a name/mention after /kiss
  if not context.args:
    await update.message.reply_text("Kiss na ke? Kiss b leap men? Usage: /kiss @user")
    return

  target = " ".join(context.args)
  sender = update.effective_user.first_name

  responses = [
      f"o venta kissed {target} <3",
      f"Te, kperm kiss {target} nas",
  ]
  await update.message.reply_text(random.choice(responses))

# ─── Text Message Handler ─────────────────────────────────────────────────────


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip().lower()

    # Change "..." and the reply text to whatever you want
    if text == "sl b ot":
        await update.message.reply_text("o sl tea b leap te")
    

# ─── Callback ─────────────────────────────────────────────────────────────────


async def callback_download(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query

    if not query or not query.message:
        return

    await query.answer()

    try:
        fmt, key = query.data.split("|", 1)
    except Exception:
        await query.edit_message_text("❌ Invalid request.")
        return

    url = context.user_data.get(key)

    if not url:
        await query.edit_message_text("❌ Session expired. Use /dl again.")
        return

    fmt_label = "MP4 🎬" if fmt == "mp4" else "MP3 🎵"
    await query.edit_message_text(f"⏳ O pg download {fmt_label}... wait :3")

    file_path: Optional[Path] = None

    try:
        file_path = await asyncio.to_thread(
            downloader.download_video if fmt == "mp4" else downloader.download_audio,
            url
        )

        if not file_path or not file_path.exists():
            raise RuntimeError("Download failed")

        size = file_path.stat().st_size

        if size > TELEGRAM_MAX_BYTES:
            await query.edit_message_text(
                f"❌ File too large ({size/1024/1024:.1f} MB &gt; 50 MB)",
                parse_mode=ParseMode.HTML,
            )
            return

        await query.edit_message_text(f"📤 Sending {fmt_label}...")

        with open(file_path, "rb") as f:
            if fmt == "mp4":
                await context.bot.send_video(
                    chat_id=query.message.chat.id,
                    video=f,
                    filename=file_path.name,
                    supports_streaming=True,
                )
            else:
                await context.bot.send_audio(
                    chat_id=query.message.chat.id,
                    audio=f,
                    filename=file_path.name,
                )

        await query.edit_message_text(f"✅ {fmt_label} sent!")

    except Exception as exc:
        logger.exception("Download/send failed")
        await query.edit_message_text(
            f"❌ Failed:\n<code>{html.escape(str(exc))}</code>",
            parse_mode=ParseMode.HTML,
        )

    finally:
        if file_path:
            _cleanup(file_path)
        context.user_data.pop(key, None)


# ─── Main ─────────────────────────────────────────────────────────────────────


def main() -> None:
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .read_timeout(120)
        .write_timeout(120)
        .connect_timeout(30)
        .build()
    )

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("kiss", cmd_kiss))
    app.add_handler(CommandHandler("dl", cmd_dl))
    app.add_handler(CallbackQueryHandler(callback_download))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    logger.info("Bot started...")
    app.run_polling()


if __name__ == "__main__":
    main()