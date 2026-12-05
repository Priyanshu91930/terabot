import re
import logging
from telethon import events
from telethon.tl.custom.message import Message

from modules.common import register_common_handlers, verify_user_access
from modules.social_engine import download_media_async, send_downloaded_media

log = logging.getLogger(__name__)

TIKTOK_URL_REGEX = re.compile(
    r'https?://(?:www\.|vm\.|vt\.|m\.)?tiktok\.com/[^\s]+',
    re.IGNORECASE,
)

WELCOME_TEXT = """
👋 **Welcome to TikTok Downloader Bot!** 🎵

Send me any **TikTok Video link**, and I will download it for you without watermark in HD! 🚀

📌 **Examples:**
• `https://www.tiktok.com/@user/video/1234567890`
• `https://vm.tiktok.com/ZM6abc123/`
"""


def register_tiktok_bot(client):
    """Registers TikTok Downloader Bot handlers onto client."""
    register_common_handlers(client, "TikTok Downloader", WELCOME_TEXT)

    @client.on(events.NewMessage(incoming=True, outgoing=False, func=lambda m: m.is_private and m.text))
    async def tiktok_link_handler(m: Message):
        text = m.text.strip()
        if text.startswith("/"):
            return

        match = TIKTOK_URL_REGEX.search(text)
        if not match:
            if "instagram.com" in text or "youtube.com" in text or "facebook.com" in text or "terabox" in text:
                return await m.reply("⚠️ This bot is for **TikTok** links only. Please send a valid TikTok URL.")
            return

        url = match.group(0)

        allowed = await verify_user_access(client, m, "TikTok")
        if not allowed:
            return

        status_msg = await m.reply("⏳ **Fetching TikTok video... Please wait.**")
        try:
            res = await download_media_async(url, platform="tiktok", status_msg=status_msg)
            if not res.get("success"):
                err = res.get("error", "Failed to extract media.")
                return await status_msg.edit(f"❌ **Download Failed:** `{err}`")

            await status_msg.edit("⬆️ **Uploading to Telegram...**")
            await send_downloaded_media(
                client=client,
                chat_id=m.chat_id,
                media_info=res,
                platform_name="TikTok",
                reply_to=m.id,
            )
            await status_msg.delete()
        except Exception as e:
            log.error(f"TikTok download error: {e}")
            await status_msg.edit(f"❌ **Download Failed:** `{str(e)[:150]}`")
