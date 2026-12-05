import re
import logging
from telethon import events
from telethon.tl.custom.message import Message

from modules.common import register_common_handlers, verify_user_access
from modules.social_engine import download_media_async, send_downloaded_media

log = logging.getLogger(__name__)

FACEBOOK_URL_REGEX = re.compile(
    r'https?://(?:www\.|m\.|web\.|l\.)?(?:facebook\.com|fb\.watch|fb\.com)/[^\s]+',
    re.IGNORECASE,
)

WELCOME_TEXT = """
👋 **Welcome to Facebook Downloader Bot!** 📘

Send me any **Facebook Video, Reel, or Watch link**, and I will download it for you in HD instantly! 🚀

📌 **Examples:**
• `https://www.facebook.com/reel/1234567890`
• `https://fb.watch/abc123xyz/`
"""


def register_facebook_bot(client):
    """Registers Facebook Downloader Bot handlers onto client."""
    register_common_handlers(client, "Facebook Downloader", WELCOME_TEXT)

    @client.on(events.NewMessage(incoming=True, outgoing=False, func=lambda m: m.is_private and m.text))
    async def facebook_link_handler(m: Message):
        text = m.text.strip()
        if text.startswith("/"):
            return

        match = FACEBOOK_URL_REGEX.search(text)
        if not match:
            if "instagram.com" in text or "youtube.com" in text or "youtu.be" in text or "terabox" in text:
                return await m.reply("⚠️ This bot is for **Facebook** links only. Please send a valid Facebook URL.")
            return

        url = match.group(0)

        allowed = await verify_user_access(client, m, "Facebook")
        if not allowed:
            return

        status_msg = await m.reply("⏳ **Fetching Facebook media... Please wait.**")
        try:
            res = await download_media_async(url, platform="facebook", status_msg=status_msg)
            if not res.get("success"):
                err = res.get("error", "Failed to extract media.")
                return await status_msg.edit(f"❌ **Download Failed:** `{err}`")

            await status_msg.edit("⬆️ **Uploading to Telegram...**")
            await send_downloaded_media(
                client=client,
                chat_id=m.chat_id,
                media_info=res,
                platform_name="Facebook",
                reply_to=m.id,
            )
            await status_msg.delete()
        except Exception as e:
            log.error(f"Facebook download error: {e}")
            await status_msg.edit(f"❌ **Download Failed:** `{str(e)[:150]}`")
