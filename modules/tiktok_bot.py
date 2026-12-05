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
            res = None
            api_base = (YOUTUBE_API_BASE or "https://downloader-api-tau.vercel.app").rstrip("/")
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(f"{api_base}/api/download/tiktok", params={"url": url}, timeout=30) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            norm_media = data.get("normalized", {}).get("media") if isinstance(data.get("normalized"), dict) else None
                            res_obj = data.get("result") if isinstance(data.get("result"), dict) else data
                            nested_res = res_obj.get("result") if isinstance(res_obj.get("result"), dict) else res_obj
                            video_val = nested_res.get("video") or res_obj.get("video")
                            dl_url = (
                                (norm_media[0].get("url") if isinstance(norm_media, list) and norm_media else None)
                                or (video_val[0] if isinstance(video_val, list) and video_val else (video_val if isinstance(video_val, str) else None))
                                or res_obj.get("url")
                                or res_obj.get("downloadUrl")
                                or res_obj.get("video_url")
                            )
                            if dl_url:
                                os.makedirs(DOWNLOAD_DIR, exist_ok=True)
                                out_path = os.path.join(DOWNLOAD_DIR, f"tiktok_{uuid.uuid4().hex[:8]}.mp4")
                                async with session.get(dl_url, timeout=120) as vid_resp:
                                    if vid_resp.status == 200:
                                        total_bytes = int(vid_resp.headers.get("Content-Length", 0) or 0)
                                        title = data.get("title") or res_obj.get("title") or "TikTok Video"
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
                                                            f"⬇️ **Downloading TikTok{pct}**\n"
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
                log.warning(f"TikTok API fallback to yt-dlp: {api_err}")

            if not res:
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
