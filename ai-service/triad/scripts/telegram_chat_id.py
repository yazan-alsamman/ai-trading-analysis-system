"""Find your Telegram chat id: send any message to your bot first, then run this script.
Reads the bot token from .env (TSR_TELEGRAM_TOKEN). Prints only chat ids and names, never the token."""
import json
import time
import urllib.error
import urllib.request

from tsr.live.notify import load_env

tok = load_env().get("TSR_TELEGRAM_TOKEN")
if not tok:
    raise SystemExit("TSR_TELEGRAM_TOKEN is missing in .env")
data = None
for attempt in range(4):
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getUpdates", timeout=40) as r:
            data = json.loads(r.read().decode())
        break
    except urllib.error.HTTPError as e:
        body = json.loads(e.read().decode() or "{}")
        if e.code == 429:
            wait = int(body.get("parameters", {}).get("retry_after", 10)) + 1
            print(f"Telegram asks to wait {wait}s (too many requests)...")
            time.sleep(wait)
            continue
        raise SystemExit(f"Telegram error {e.code}: {body.get('description', '')}")
    except (TimeoutError, urllib.error.URLError) as e:
        print(f"network problem ({type(e).__name__}), retrying...")
        time.sleep(5)
if data is None:
    raise SystemExit("Could not reach Telegram. Check the internet connection and try again.")
seen = set()
for u in data.get("result", []):
    chat = (u.get("message") or u.get("channel_post") or {}).get("chat")
    if chat and chat["id"] not in seen:
        seen.add(chat["id"])
        print(f"chat id: {chat['id']}  ({chat.get('first_name') or chat.get('title') or ''})")
if not seen:
    print("No messages found. Send any message to your bot in Telegram, then run this again.")
