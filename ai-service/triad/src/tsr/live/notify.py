"""Telegram notifier and Arabic message texts.

The bot token and chat id are read from environment variables TSR_TELEGRAM_TOKEN / TSR_TELEGRAM_CHAT_ID or from the
project's .env file (never printed, never logged). Without them, or with dry_run=True, messages are only printed and
written to data/live/messages.log. Optional TSR_RISK_USD (the $ value of 1R) adds a lot-size line to signals.
Times are shown on the MT5 platform clock (Europe/Athens) with New York time in brackets.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

from .. import config

LOG = config.DATA / "live" / "messages.log"
POINT = 0.10        # the user's "نقطة" on gold = $0.10


def load_env(path: Path = config.ROOT / ".env") -> dict:
    env = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("TSR_TELEGRAM_TOKEN", "TSR_TELEGRAM_CHAT_ID", "TSR_RISK_USD"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


class Notifier:
    def __init__(self, dry_run: bool = False, log_path: Path = LOG, quiet: bool = False):
        env = load_env()
        self.log, self.quiet = Path(log_path), quiet
        self.token = env.get("TSR_TELEGRAM_TOKEN")
        self.chat = env.get("TSR_TELEGRAM_CHAT_ID")
        self.risk_usd = float(env["TSR_RISK_USD"]) if env.get("TSR_RISK_USD") else None
        self.dry = dry_run or not (self.token and self.chat)
        self.log.parent.mkdir(parents=True, exist_ok=True)

    def send(self, text: str) -> bool:
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(f"--- {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M:%S} UTC{' (dry-run)' if self.dry else ''}\n{text}\n")
        if self.dry:
            if not self.quiet:
                print(text + "\n")
            return True
        err = "unknown"
        data = urllib.parse.urlencode({"chat_id": self.chat, "text": text, "parse_mode": "HTML",
                                       "disable_web_page_preview": "true"}).encode()
        for _ in range(2):
            try:
                with urllib.request.urlopen(f"https://api.telegram.org/bot{self.token}/sendMessage", data=data,
                                            timeout=15) as r:
                    if json.loads(r.read().decode()).get("ok"):
                        return True
            except Exception as e:  # noqa: BLE001  (network errors must not stop the service)
                err = type(e).__name__
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(f"!!! send failed ({err})\n")
        return False


# ---------------------------------------------------------------------------------------------- texts
def _t(ts) -> str:
    ts = pd.Timestamp(ts)
    return f"{ts.tz_convert(config.SERVER_TZ):%H:%M} (NY {ts.tz_convert('America/New_York'):%H:%M})"


def _d(ts) -> str:
    return f"{pd.Timestamp(ts).tz_convert(config.SERVER_TZ):%Y-%m-%d}"


LEVEL_AR = {"pdh": "قمة اليوم الماضي", "pdl": "قاع اليوم الماضي", "pwh": "قمة الأسبوع الماضي",
            "pwl": "قاع الأسبوع الماضي", "ash": "قمة آسيا", "asl": "قاع آسيا", "h4h": "قمة آخر 4 ساعات",
            "h4l": "قاع آخر 4 ساعات", "rnd_up": "رقم مدوّر", "rnd_dn": "رقم مدوّر"}
SETUP_AR = {"NR7": "أضيق يوم من 7", "NR4W": "أضيق أسبوع من 4", "VOLC": "انضغاط التذبذب (ATR5/ATR20)"}


def signal_text(sig, pos, risk_usd: float | None) -> str:
    buy = sig.side > 0
    head = "🟢 BUY" if buy else "🔴 SELL"
    sl = sig.ref_price - sig.side * sig.sl_dist
    lines = []
    if sig.book == "V12":
        star = " ⭐ (أعلى 2% — مخاطرة 2R)" if sig.weight >= 2 else " (مخاطرة 1R)"
        lines.append(f"<b>{head} XAUUSD — v1.2</b>{star}")
        lines.append(f"الكسر: {LEVEL_AR.get(sig.info['level_name'], sig.info['level_name'])} {sig.info['level']:.2f}")
        lines.append(f"الثقة (احتمال الربح تاريخياً): {sig.info['confidence']:.0%}")
        cs = sig.info.get("conf_size")
        if cs is not None and cs == cs:
            lines.append(f"👁 حجم الثقة المقترح (مراقبة، لا تعتمده): {cs:.2f}R")
    elif sig.book == "COMPRESS":
        lines.append(f"<b>{head} XAUUSD — COMPRESS (trial)</b> (مخاطرة 0.5R)")
        lines.append(f"الإعداد: {SETUP_AR.get(sig.info['setup'], sig.info['setup'])} — كسر {sig.info['level']:.2f}")
    elif sig.book == "BOTX":
        st = "🟢 شغّال" if sig.info.get("switch_on") else "⚪ مطفي"
        lines.append(f"<b>👁 مراقبة — بدون تداول | {head} XAUUSD — نسخة البوت (BOTX)</b>")
        lines.append(f"مؤشر التشغيل (آخر 6 أشهر): {st} ({sig.info.get('switch_avg', 0):+.3f}R)")
        e2 = sig.ref_price - sig.side * 0.15 * sig.sl_dist
        k2 = sig.info.get("e2m", 2.0)
        lines.append(f"E2: {'BUY' if sig.side > 0 else 'SELL'} LIMIT ≈ {e2:.2f} بلوت ×{k2:g}، نفس الستوب والهدف")
        lines.append(f"إعدادات الشهر: هدف {sig.info.get('target', 1.0):g}× الستوب، حركة الساعة ≥ {sig.info.get('thr', 0.3):g} ATR")
    elif sig.book == "ADD":
        lines.append(f"<b>👁 مراقبة — بدون تداول | {head} XAUUSD — إضافة v1.2</b> (تُحسب بـ 0.5R)")
        lines.append(f"على صفقة v1.2 #{sig.info['parent']}: تصحيح {sig.info['depth']:.1f} ATR ثم كسر القمة/القاع من جديد")
    else:
        lines.append(f"<b>👁 مراقبة — بدون تداول | {head} XAUUSD — REV2</b>")
        lines.append(f"كسر ضعيف جداً حسب الموديل ({LEVEL_AR.get(sig.info['level_name'], '')} {sig.info['level']:.2f}) "
                     "← الصفقة المعاكسة 1:1")
    lines.append(f"الدخول: ماركت الآن (≈ {sig.ref_price:.2f}) — الإشارة {_t(sig.ts)}")
    lines.append(f"SL: {sl:.2f} ({sig.sl_dist:.2f}$ = {sig.sl_dist / POINT:.0f} نقطة)")
    if sig.tp_dist:
        tp = sig.ref_price + sig.side * sig.tp_dist
        lines.append(f"TP: {tp:.2f} ({sig.tp_dist:.2f}$ = {sig.tp_dist / POINT:.0f} نقطة)")
    else:
        lines.append("TP: بلا هدف")
    if sig.book == "COMPRESS":
        lines.append(f"الخروج: SL أو TP أو بعد 48 ساعة ({_d(sig.force_exit)} {_t(sig.force_exit)})")
    elif sig.book == "BOTX":
        lines.append(f"الخروج: SL أو TP أو {_t(sig.force_exit)} (16:55 نيويورك). الستوب النهائي بيتحدد عند التنفيذ.")
    else:
        lines.append(f"الخروج الإجباري: {_t(sig.force_exit)} (قبل الخبر أو 16:55 نيويورك)")
        lines.append("بدون BE وبدون trailing.")
    if risk_usd and sig.book not in ("REV2", "ADD", "BOTX"):
        lots = risk_usd * sig.weight / (sig.sl_dist * 100)
        lines.append(f"الحجم: ≈ {lots:.2f} لوت (1R = {risk_usd:.0f}$)")
    if pos is None:
        lines.append("⚠️ ما انفتحت افتراضياً (حد الصفقات).")
    else:
        lines.append(f"#{pos.pid}")
    return "\n".join(lines)


def skip_text(sig, why: str) -> str:
    return f"ℹ️ إشارة {sig.book} {'BUY' if sig.side > 0 else 'SELL'} عند {_t(sig.ts)} ما انحسبت: {why}"


def close_text(p) -> str:
    name = {"V12": "v1.2", "COMPRESS": "COMPRESS (trial)", "REV2": "👁 REV2 (مراقبة)", "ADD": "👁 إضافة v1.2 (مراقبة)",
            "BOTX": "👁 نسخة البوت (مراقبة)"}[p.book]
    why = {"sl": "ضرب الستوب", "tp": "وصل الهدف", "time": "خروج بالوقت (خبر / 16:55 / 48 ساعة)"}[p.reason]
    icon = "✅" if p.r > 0 else "❌"
    pts = p.side * (p.exit - p.entry) / POINT
    return (f"{icon} إغلاق #{p.pid} — {name} {'BUY' if p.side > 0 else 'SELL'}\n"
            f"{why} عند {p.exit:.2f} ({_t(p.exit_ts)})\n"
            f"النتيجة: {p.r:+.2f}R ({pts:+.0f} نقطة) × حجم {p.weight:g}"
            + ("\nE2 انتفذ (ضعف اللوت) — النتيجة على مخاطرة الاتنين" if p.book == "BOTX" and p.extra.get("e2") is not None else "")
            + (f"\n👁 بحجم الثقة ({p.info['conf_size']:.2f}R): {p.r * p.info['conf_size']:+.2f}R"
               if p.book == "V12" and p.info.get("conf_size") == p.info.get("conf_size") and p.info.get("conf_size") is not None
               else ""))


def brief_text(b: dict, open_pos: list, stats: dict) -> str:
    lines = [f"<b>☀️ تقرير اليوم {pd.Timestamp(b['day']):%Y-%m-%d}</b>",
             f"التذبذب المتوقع لباقي اليوم: <b>{b['label']}</b> — المدى المعتاد بهالحالة ≈ {b['typical_range']:.1f}$ "
             f"({b['typical_range'] / POINT:.0f} نقطة)، ATR اليومي {b['atr_d1']:.1f}$"]
    if b["events"]:
        lines.append("أخبار الدولار القوية اليوم:")
        lines += [f"• {_t(ts)} — {name}" for ts, name in b["events"]]
    else:
        lines.append("ما في أخبار دولار قوية اليوم.")
    if open_pos:
        lines.append("صفقات مفتوحة: " + ", ".join(f"#{p.pid} {p.book} {'BUY' if p.side > 0 else 'SELL'}" for p in open_pos))
    for book, s in stats.items():
        if s["n"]:
            lines.append(f"{book}: {s['n']} صفقة، مجموع {s['sum']:+.1f}R، متوسط {s['avg']:+.2f}R")
    return "\n".join(lines)
