import re
import os
import time
import uuid
import logging
import aiohttp
from telethon import events
from telethon.tl.custom.message import Message

from config import YOUTUBE_API_BASE
from modules.common import register_common_handlers, verify_user_access
from modules.social_engine import download_media_async, send_downloaded_media

DOWNLOAD_DIR = os.path.join(os.getcwd(), "downloads")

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
            res = None
            api_base = (YOUTUBE_API_BASE or "https://downloader-api-tau.vercel.app").rstrip("/")
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(f"{api_base}/api/download/facebook", params={"url": url}, timeout=30) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            res_obj = data.get("result") if isinstance(data.get("result"), dict) else data
                            dl_url = (
                                res_obj.get("HD")
                                or res_obj.get("hd")
                                or res_obj.get("SD")
                                or res_obj.get("sd")
                                or res_obj.get("url")
                                or res_obj.get("downloadUrl")
                                or res_obj.get("video_url")
                                or (res_obj.get("medias", [{}])[0].get("url") if isinstance(res_obj.get("medias"), list) and res_obj.get("medias") else None)
                            )
                            if dl_url:
                                os.makedirs(DOWNLOAD_DIR, exist_ok=True)
                                out_path = os.path.join(DOWNLOAD_DIR, f"facebook_{uuid.uuid4().hex[:8]}.mp4")
                                async with session.get(dl_url, timeout=120) as vid_resp:
                                    if vid_resp.status == 200:
                                        total_bytes = int(vid_resp.headers.get("Content-Length", 0) or 0)
                                        title = data.get("title") or res_obj.get("title") or "Facebook Video"
                                        short_name = str(title)[:45]
                                        downloaded = 0
                                        start_t = time.time()
                                        last_edit = 0.0
                                        with open(out_path, "wb") as f:
                                            while True:
                                                chunk = await vid_resp.content.read(1024 * 256)
                                                if not chunk:
                                                    break
                                                f.write(chunk)
                                                downloaded += len(chunk)
                                                now = time.time()
                                                if now - last_edit >= 1.5:
                                                    last_edit = now
                                                    elapsed = max(now - start_t, 0.1)
                                                    speed_mb = (downloaded / (1024 * 1024)) / elapsed
                                                    dl_mb = downloaded / (1024 * 1024)
                                                    tot_str = f"{total_bytes / (1024 * 1024):.2f} MB" if total_bytes else "Unknown"
                                                    pct = f" ({downloaded * 100 // total_bytes}%)" if total_bytes else ""
                                                    try:
                                                        await status_msg.edit(
                                                            f"⬇️ **Downloading Facebook{pct}**\n"
                                                            f"📄 **File:** `{short_name}`\n"
                                                            f"📦 **Size:** `{dl_mb:.2f} MB / {tot_str}`\n"
                                                            f"⚡ **Speed:** `{speed_mb:.2f} MB/s`"
                                                        )
                                                    except Exception:
                                                        pass
                                        res = {
                                            "success": True,
                                            "file_path": out_path,
                                            "files": [out_path],
                                            "title": title,
                                        }
            except Exception as api_err:
                log.warning(f"Facebook API fallback to yt-dlp: {api_err}")

            if not res:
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
