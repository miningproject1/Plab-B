"""
Refer & Earn Telegram Bot
Python 3.11+ | python-telegram-bot 22.8+ | SQLite

Railway environment variables:
  BOT_TOKEN = fresh token from @BotFather
  ADMIN_ID  = 6995426618
  DB_PATH   = /data/bot.db
"""
import os
import html
import re
import asyncio
import random
import secrets
import sqlite3
import logging
import asyncio
import math
import csv
import tempfile
from types import SimpleNamespace
import json
import time
import hmac
import hashlib
import threading
import httpx
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote_plus, urlparse, parse_qs, parse_qsl
from datetime import datetime, timezone, timedelta
from decimal import Decimal

from telegram import (
    WebAppInfo,
    Update,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    CopyTextButton,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError, RetryAfter
from telegram.ext import (
    Application,
    ExtBot,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("referbot")

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "6995426618"))
DB_PATH = os.getenv("DB_PATH", "bot.db")

# Replace these IDs with your actual Telegram custom/premium emoji document IDs
# Premium emoji IDs collected from the reference file numberbotmain.py.
# Environment variables can still override any ID.
PREMIUM_EMOJI = {
    "rocket": "6235655011796261649", "binance": "6237610939902858402", "gateway": "5195113117490621021",
    "balance": os.getenv("PE_BALANCE", "5190899075968441286"),
    "withdraw": os.getenv("PE_WITHDRAW", "5352585194295564660"),
    "profile": os.getenv("PE_PROFILE", "5352861489541714456"),
    "refer": os.getenv("PE_REFER", "5420396762189831222"),
    "support": os.getenv("PE_SUPPORT", "5337302974806922068"),
    "history": os.getenv("PE_HISTORY", "5352721946054268944"),
    "admin": os.getenv("PE_ADMIN", "5353032893096567467"),
    "check": os.getenv("PE_CHECK", "5352694861990501856"),
    "warn": os.getenv("PE_WARN", "5336944168944047463"),
    "stats": os.getenv("PE_STATS", "5352877703043258544"),
    "link": os.getenv("PE_LINK", "5420517437885943844"),
    "clock": os.getenv("PE_CLOCK", "5352597830089347330"),
    "star": os.getenv("PE_STAR", "5352552689983067014"),
    "user_id": "5352862640592949843",
    "username": "5337132498965010628",
    "person": "5353027129250453493",
    "earned": "5352552689983067014",
    "referrals": "5420396762189831222",
    "withdrawn": "5420517437885943844",
    "joined": "5352585194295564660",
    "pay": "5190899075968441286",
    "bkash": os.getenv("PE_BKASH", "6237975191784266396"),
    "nagad": os.getenv("PE_NAGAD", "6235336389647407554"),
    "video": os.getenv("PE_VIDEO", ""),
    "minimum": "5352922460897452503",
}
# subscription cards: one separate key per row
for _key, _source in (("plan_title", "star"), ("plan_cycle", "clock"), ("plan_hour", "stats"), ("plan_price", "minimum"), ("plan_total", "withdrawn"), ("plan_current", "check"), ("rev_title", "balance"), ("rev_plan", "admin"), ("rev_done", "history"), ("rev_earned", "refer"), ("rev_total", "withdraw"), ("rev_left", "warn"), ("rev_note", "support")):
    PREMIUM_EMOJI[_key] = os.getenv(f"PE_{_key.upper()}", PREMIUM_EMOJI[_source])

LABELS = {
    "withdraw": "Withdrawal",
    "profile": "My Profile",
    "refer": "Refer & Earn",
    "support": "Support",
    "history": "Withdrawal History",
    "admin": "Admin Panel",
    "subscription": "Subscription",
    "back_user": "User Panel",
    "deposit": "Deposit",
    "free_earn": "Free Earn",
}


USER_BUTTONS = {
    "profile": "My Profile", "subscription": "Subscription", "deposit": "Deposit",
    "withdraw": "Withdrawal", "refer": "Refer & Earn", "support": "Support",
    "free_earn": "Free Earn",
}
def button_enabled(key: str) -> bool:
    return setting(f"user_button_{key}", "1") == "1"
def set_user_language(uid: int, lang: str):
    with db() as c:
        c.execute("UPDATE users SET language=? WHERE user_id=?", (lang, uid))

# fallback emoji shown inside the premium emoji tag (the tag must not be empty)
FALLBACK = {
    "rocket": "🚀", "binance": "🔶", "gateway": "🏦",
    "balance": "💰", "withdraw": "💵", "profile": "👤", "refer": "🎁", "support": "💬",
    "history": "📜", "admin": "🛠", "check": "✅", "warn": "⚠️",
    "stats": "📊", "link": "🔗", "clock": "⏰", "star": "🏆",
    "user_id": "🔢", "username": "📱", "person": "👋", "earned": "💸",
    "pay": "💳", "video": "🎬", "bkash": "🩷", "nagad": "🟠",
    "referrals": "🎁", "withdrawn": "💴", "joined": "📅", "minimum": "📍",
    "plan_title": "💎", "plan_cycle": "⏳", "plan_hour": "⚡", "plan_price": "🏷", "plan_total": "🤑", "plan_current": "🟢", "rev_title": "📈", "rev_plan": "📦", "rev_done": "🕐", "rev_earned": "🪙", "rev_total": "🏦", "rev_left": "⌛", "rev_note": "📌",
}
BUTTON_KEYS = {
    "Withdrawal": "withdraw", "My Profile": "profile", "Refer & Earn": "refer",
    "Support": "support", "Withdrawal History": "history",
    "Admin Panel": "admin", "Subscription": "star", "Subscription Plans": "star", "Approve": "check", "Reject": "warn", "Free Earn": "refer",
    "Deposit": "pay", "Pay Now": "pay", "Deposit History": "history",
    "Consol": "admin", "Deposit Management": "pay", "Mining Management": "plan_hour",
}


BAD_IDS: set[str] = set()  # IDs Telegram does not recognise, filled at startup

# first matching word in a button label or table row decides its icon
WORDS = [
    ("bkash", "bkash"), ("বিকাশ", "bkash"), ("rocket", "rocket"), ("রকেট", "rocket"), ("binance", "binance"), ("nagad", "nagad"), ("nogod", "nagad"), ("নগদ", "nagad"),
    ("withdraw", "withdraw"), ("balance", "balance"), ("earn", "balance"), ("income", "balance"),
    ("amount", "balance"), ("currency", "balance"), ("usd", "balance"), ("bdt", "balance"),
    ("referr", "refer"), ("refer", "refer"), ("admin", "admin"), ("user", "profile"), ("name", "profile"),
    ("profile", "profile"), ("support", "support"), ("ticket", "support"), 
    ("history", "history"), ("database", "history"),
    ("join", "link"), ("link", "link"), ("channel", "link"), ("summary", "stats"), ("statistic", "stats"),
    ("approve", "check"), ("verify", "check"), ("enable", "check"), ("add", "check"),
    ("reject", "warn"), ("remove", "warn"), ("ban", "warn"), ("broadcast", "warn"), ("method", "balance"),
    ("pending", "clock"), ("response", "clock"), ("set", "stats"),
]


def key_for(text: str, default: str = "check") -> str:
    low = text.lower()
    return next((key for word, key in WORDS if word in low), default)


def emoji_id(key: str) -> str:
    """ID saved with /setemoji or /emojipack wins over the default. Unknown IDs are skipped."""
    eid = setting(f"emoji_{key}", PREMIUM_EMOJI.get(key, ""))
    return "" if eid in BAD_IDS else eid


def pe(key: str) -> str:
    eid = emoji_id(key)
    return f'<tg-emoji emoji-id="{eid}">{FALLBACK[key]}</tg-emoji>' if eid else FALLBACK[key]


def _icon(text: str):
    key = BUTTON_KEYS.get(text) or key_for(text)
    return emoji_id(key) or None


def _kb_btn(text: str, style: str | None = None, icons: bool = True) -> KeyboardButton:
    return KeyboardButton(text, style=style, icon_custom_emoji_id=_icon(text) if icons else None)


def _inline_btn(text: str, *, callback_data: str | None = None, url: str | None = None, style: str | None = None) -> InlineKeyboardButton:
    return InlineKeyboardButton(text, callback_data=callback_data, url=url, style=style,
                                icon_custom_emoji_id=_icon(text))


def plain(text: str) -> str:
    """Replace premium emoji tags with their normal emoji (used if Telegram rejects them)."""
    return re.sub(r"<tg-emoji [^>]*>(.*?)</tg-emoji>", r"\1", text)


def no_icons(markup):
    """Same keyboard without premium icons."""
    if not markup:
        return None
    data = markup.to_dict()
    for row in data.get("inline_keyboard", []) + data.get("keyboard", []):
        for button in row:
            button.pop("icon_custom_emoji_id", None)
    return data


async def _rich(bot, method: str, base: dict, text: str, markup=None):
    error = None
    for body, kb in ((text, markup), (text, no_icons(markup)), (plain(text), no_icons(markup))):
        data = {**base, "rich_message": {"html": body}}
        if kb:
            data["reply_markup"] = kb
        try:
            return await bot.do_api_request(method, api_kwargs=data)
        except BadRequest as e:
            error = e
            log.warning("Rich message rejected: %s", e)
    raise error


async def reply_card(message, text: str, reply_markup=None):
    await _rich(message.get_bot(), "sendRichMessage", {"chat_id": message.chat_id}, text, reply_markup)


async def edit_card(query, text: str, reply_markup=None):
    base = {"chat_id": query.message.chat_id, "message_id": query.message.message_id}
    await _rich(query.get_bot(), "editMessageText", base, text, reply_markup)


async def send_card(bot, chat_id, text: str):
    """Table notification to any chat; a blocked bot must not break the caller."""
    try:
        await _rich(bot, "sendRichMessage", {"chat_id": chat_id}, text)
    except TelegramError as e:
        log.warning("Notification to %s failed: %s", chat_id, e)


def new_withdraw_code(c) -> str:
    while True:
        code = f"DEV{secrets.randbelow(9000) + 1000}_{secrets.randbelow(9000) + 1000}"
        if not c.execute("SELECT 1 FROM withdrawals WHERE code=?", (code,)).fetchone():
            return code


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
          balance REAL NOT NULL DEFAULT 0, total_earned REAL NOT NULL DEFAULT 0,
          total_withdrawn REAL NOT NULL DEFAULT 0, referrals INTEGER NOT NULL DEFAULT 0,
          referred_by INTEGER, banned INTEGER NOT NULL DEFAULT 0,
          joined_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS admins(user_id INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS payment_methods(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
          details TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS withdrawals(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          amount REAL NOT NULL, currency TEXT NOT NULL, method TEXT NOT NULL,
          account TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
          created_at TEXT NOT NULL, handled_at TEXT
        );
        CREATE TABLE IF NOT EXISTS tickets(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ticket_messages(
          id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL,
          sender_id INTEGER NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS activity_channels(chat_id TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS force_channels(chat_id TEXT PRIMARY KEY, invite_url TEXT);
        CREATE TABLE IF NOT EXISTS transactions(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          kind TEXT NOT NULL, amount REAL NOT NULL, currency TEXT NOT NULL,
          note TEXT, created_at TEXT NOT NULL
        );
        """)
        cols = {r["name"] for r in c.execute("PRAGMA table_info(users)").fetchall()}
        if "language" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN language TEXT NOT NULL DEFAULT 'bn'")
        if "total_earned" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN total_earned REAL NOT NULL DEFAULT 0")
        if "total_withdrawn" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN total_withdrawn REAL NOT NULL DEFAULT 0")
        payment_cols = {r["name"] for r in c.execute("PRAGMA table_info(payment_methods)").fetchall()}
        if "min_amount" not in payment_cols:
            c.execute("ALTER TABLE payment_methods ADD COLUMN min_amount REAL NOT NULL DEFAULT 0")

        if "title" not in {r["name"] for r in c.execute("PRAGMA table_info(force_channels)")}:
            c.execute("ALTER TABLE force_channels ADD COLUMN title TEXT")
        if "code" not in {r["name"] for r in c.execute("PRAGMA table_info(withdrawals)")}:
            c.execute("ALTER TABLE withdrawals ADD COLUMN code TEXT")
        for r in c.execute("SELECT id FROM withdrawals WHERE code IS NULL").fetchall():
            c.execute("UPDATE withdrawals SET code=? WHERE id=?", (new_withdraw_code(c), r["id"]))
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_withdraw_code ON withdrawals(code)")
        if "ref_counted" not in {r["name"] for r in c.execute("PRAGMA table_info(users)")}:
            c.execute("ALTER TABLE users ADD COLUMN ref_counted INTEGER NOT NULL DEFAULT 0")
            c.execute("UPDATE users SET ref_counted=1")  # old users were already counted
        c.execute("INSERT OR IGNORE INTO admins(user_id) VALUES(?)", (ADMIN_ID,))
        defaults = {
            "currency": "BDT",
            "usd_rate": "120",
            "commission_type": "fixed",
            "commission_value": "2",
            "join_bonus": "15",
            "min_withdraw": "10",
            "max_withdraw": "0",
            "referral_enabled": "1",
            "activity_enabled": "1",
            "force_enabled": "0",
            "support_handle": "@OWNER_MILON_BOSS",
            "support_button_name": "Contact Support",
            "support_text": "Send your message. Our team will reply.",
            "share_message": "✨ Join with us and Earn Easy from Subscription.\n💳 And many more Earning Gateways.\n\n✅ আমাদের সাথে যুক্ত হন এবং মেম্বারশিপ গ্রহণের মাধ্যমে সহজে আয় করুন।\n✨ এবং আরো বিভিন্ন ধরনের উপার্জনের ব্যবস্থা রয়েছে.",
        }
        if not c.execute("SELECT 1 FROM settings WHERE key='commission_percent'").fetchone():
            kind = c.execute("SELECT value FROM settings WHERE key='commission_type'").fetchone()
            percent = "0"
            if kind and kind["value"] == "percent":
                old = c.execute("SELECT value FROM settings WHERE key='commission_value'").fetchone()
                percent = old["value"] if old else "0"
                c.execute("UPDATE settings SET value='0' WHERE key='commission_value'")
            c.execute("INSERT INTO settings(key,value) VALUES('commission_percent',?)", (percent,))
        for k, v in defaults.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        c.execute("UPDATE settings SET value=? WHERE key='support_text' AND value=?",
                  ("Send your message. Our team will reply.", "If you have any problem or question, contact our support team."))
        c.execute("CREATE TABLE IF NOT EXISTS activity_queue(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL)")
        c.execute("""CREATE TABLE IF NOT EXISTS plans(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, hours INTEGER NOT NULL,
          per_hour REAL NOT NULL, price REAL NOT NULL, enabled INTEGER NOT NULL DEFAULT 1)""")
        c.execute("""CREATE TABLE IF NOT EXISTS user_plans(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, plan_id INTEGER NOT NULL,
          name TEXT NOT NULL, hours INTEGER NOT NULL, per_hour REAL NOT NULL, price REAL NOT NULL,
          started_at TEXT NOT NULL, paid_hours INTEGER NOT NULL DEFAULT 0,
          active INTEGER NOT NULL DEFAULT 1)""")
        # one running plan per user
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_plan ON user_plans(user_id) WHERE active=1")
        c.execute("""CREATE TABLE IF NOT EXISTS deposits(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, amount REAL NOT NULL,
          paid REAL NOT NULL, method TEXT NOT NULL, reference TEXT NOT NULL, trx TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL, provider TEXT NOT NULL, created_at TEXT NOT NULL, reviewed_at TEXT)""")


def setting(key: str, default: str = "") -> str:
    with db() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value):
    with db() as c:
        c.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )


def is_admin(uid: int) -> bool:
    with db() as c:
        return c.execute("SELECT 1 FROM admins WHERE user_id=?", (uid,)).fetchone() is not None


def admin_ids():
    with db() as c:
        return [r["user_id"] for r in c.execute("SELECT user_id FROM admins").fetchall()]


def money(value) -> str:
    return f"{float(value):,.2f}".rstrip("0").rstrip(".") if float(value).is_integer() else f"{float(value):,.2f}"


def method_min(method) -> float:
    """A method's own minimum; the global one only when the method has none."""
    return float(method["min_amount"] or 0) or float(setting("min_withdraw", "10"))


def withdraw_min() -> float:
    with db() as c:
        methods = c.execute("SELECT min_amount FROM payment_methods WHERE enabled=1").fetchall()
    return min((method_min(m) for m in methods), default=float(setting("min_withdraw", "10")))


def currency() -> str:
    return setting("currency", "BDT")


def symbol() -> str:
    return "$" if currency() == "USD" else "৳"


class PremiumBot(ExtBot):
    """Adds an emoji to messages that have none; retries without premium ones if refused."""

    async def _do_post(self, endpoint, data, **kwargs):
        text = data.get("text")
        if endpoint in ("sendMessage", "editMessageText") and text and not data.get("entities"):
            if "<tg-emoji" not in text:
                if not data.get("parse_mode"):
                    text = html.escape(text, quote=False)
                data = {**data, "text": f"{pe(key_for(text))} {text}", "parse_mode": ParseMode.HTML}
        try:
            return await super()._do_post(endpoint, data, **kwargs)
        except BadRequest as e:
            if endpoint not in ("sendMessage", "editMessageText") or not data.get("text"):
                raise
            log.warning("Retrying without premium emoji: %s", e)
            retry = {**data, "text": plain(data["text"])}
            markup = data.get("reply_markup")
            if markup:
                retry["reply_markup"] = no_icons(markup)
            return await super()._do_post(endpoint, retry, **kwargs)


async def check_emojis(app: Application):
    """Find IDs that do not exist, so they cannot break messages."""
    for key in FALLBACK:
        eid = emoji_id(key)
        if not eid:
            continue
        try:
            if not await app.bot.get_custom_emoji_stickers([eid]):
                BAD_IDS.add(eid)
        except BadRequest:
            BAD_IDS.add(eid)
        except TelegramError as e:
            log.warning("Could not check emoji %s: %s", key, e)


def unique_emoji(text: str) -> str:
    seen = set()
    spare = [k for k in ("stats", "link", "clock", "support", "refer", "admin", "username", "check", "warn", "history",
                         "profile", "star", "pay", "gateway")]

    def fix(m):
        eid, char = m[1], m[2]
        if eid in seen:
            key = next((k for k in spare if emoji_id(k) and emoji_id(k) not in seen), None)
            if key:
                eid, char = emoji_id(key), FALLBACK[key]
        seen.add(eid)
        return f'<tg-emoji emoji-id="{eid}">{char}</tg-emoji>'

    return re.sub(r'<tg-emoji emoji-id="(\d+)">(.*?)</tg-emoji>', fix, text)


def table_card(title: str, icon_key: str, rows: list[tuple[str, str]], footer: str = "") -> str:
    """Real bordered table (Bot API rich message). Values must already be HTML-escaped."""
    def render_label(label: str) -> str:
        # Permit only the bot-generated premium emoji tags in otherwise escaped labels.
        escaped = html.escape(label)
        escaped = re.sub(r"&lt;tg-emoji emoji-id=&quot;(\d+)&quot;&gt;(.*?)&lt;/tg-emoji&gt;",
                         r'<tg-emoji emoji-id="\1">\2</tg-emoji>', escaped)
        return escaped if "<tg-emoji " in escaped or not label[:1].isascii() else f"{pe(key_for(label, icon_key))} {escaped}"
    body = "".join(f"<tr><td>{render_label(k)}</td><td><b>{v}</b></td></tr>" for k, v in rows)
    text = f"<p>{pe(icon_key)} <b>{html.escape(title)}</b></p><hr/><table bordered>{body}</table>"
    if footer:
        text += f"<p>{footer}</p>"
    return unique_emoji(text)


def user_keyboard(uid: int) -> ReplyKeyboardMarkup:
    rows = []
    for pair in (("profile", "subscription"), ("deposit", "withdraw"), ("refer", "support"), ("free_earn",)):
        visible = [_kb_btn(LABELS[k], style=("success" if k in ("refer", "support") else "primary"))
                   for k in pair if button_enabled(k)]
        if visible:
            rows.append(visible)
    if is_admin(uid):
        rows.append([_kb_btn(LABELS["admin"], style="danger")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            _inline_btn("Summary Report", callback_data="adm_summary", style="primary"),
            _inline_btn("Broadcast", callback_data="adm_broadcast", style="danger"),
        ],
        [
            _inline_btn("Refer Manager", callback_data="adm_refer", style="primary"),
            _inline_btn("Database", callback_data="adm_database", style="primary"),
        ],
        [
            _inline_btn("Force Join", callback_data="adm_force", style="primary"),
            _inline_btn("Admin Management", callback_data="adm_admins", style="primary"),
        ],
        [
            _inline_btn("Manage Support", callback_data="adm_support", style="primary"),
            _inline_btn("User Management", callback_data="adm_users", style="primary"),
        ],
        [
            _inline_btn("Withdrawal Manager", callback_data="adm_withdrawals", style="danger"),
            _inline_btn("Currency", callback_data="adm_currency", style="primary"),
        ],
        [
            _inline_btn("Subscription Plans", callback_data="adm_plans", style="success"),
            _inline_btn("Channel Links", callback_data="adm_links", style="primary"),
        ],
        [
            _inline_btn("Consol", callback_data="adm_consol", style="success"),
            _inline_btn("Deposit Management", callback_data="dep:admin", style="success"),
        ],
        [_inline_btn("Mining Management", callback_data="mn:home", style="success")],
        [_inline_btn("Toggle Switch", callback_data="adm_toggle_switch", style="success")],
        [_inline_btn("Edit Share Message", callback_data="adm_share_edit", style="primary")],
        [_inline_btn("User Panel", callback_data="adm_userpanel", style="danger")],
    ])


def convert_all(new_currency: str):
    old = currency()
    if old == new_currency:
        return
    rate = Decimal(setting("usd_rate", "120"))
    if rate <= 0:
        raise ValueError("USD rate must be greater than zero")
    factor = (Decimal("1") / rate) if old == "BDT" else rate
    with db() as c:
        c.execute(
            "UPDATE users SET balance=balance*?, total_earned=total_earned*?, total_withdrawn=total_withdrawn*?",
            (float(factor), float(factor), float(factor)),
        )
        c.execute("UPDATE settings SET value=CAST(value AS REAL)*? WHERE key='join_bonus'", (float(factor),))
        c.execute("UPDATE payment_methods SET min_amount=min_amount*?", (float(factor),))
        c.execute("UPDATE settings SET value=CAST(value AS REAL)*? WHERE key='min_withdraw'", (float(factor),))
        c.execute("UPDATE plans SET price=price*?, per_hour=per_hour*?", (float(factor), float(factor)))
        c.execute("UPDATE user_plans SET price=price*?, per_hour=per_hour*?", (float(factor), float(factor)))
        c.execute("UPDATE withdrawals SET amount=amount*?, currency=?", (float(factor), new_currency))
        c.execute("UPDATE transactions SET amount=amount*?, currency=?", (float(factor), new_currency))
        c.execute("UPDATE settings SET value=? WHERE key='currency'", (new_currency,))
        c.execute(
            "INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) "
            "VALUES(0,'currency_conversion',0,?,'Global currency conversion',?)",
            (new_currency, now()),
        )


def register_user(tg_user, referrer=None) -> bool:
    with db() as c:
        exists = c.execute("SELECT user_id FROM users WHERE user_id=?", (tg_user.id,)).fetchone()
        if exists:
            c.execute(
                "UPDATE users SET username=?,first_name=? WHERE user_id=?",
                (tg_user.username, tg_user.first_name, tg_user.id),
            )
            return False
        valid_ref = None
        if referrer and referrer != tg_user.id:
            r = c.execute("SELECT user_id FROM users WHERE user_id=? AND banned=0", (referrer,)).fetchone()
            if r:
                valid_ref = referrer
        c.execute(
            "INSERT INTO users(user_id,username,first_name,referred_by,joined_at) VALUES(?,?,?,?,?)",
            (tg_user.id, tg_user.username, tg_user.first_name, valid_ref, now()),
        )
        return True


def commission_rows() -> list:
    """Active referral commissions, as table rows."""
    if setting("referral_enabled", "1") != "1":
        return []
    rows = []
    fixed = float(setting("commission_value", "2"))
    percent = float(setting("commission_percent", "0"))
    if fixed > 0:
        rows.append((f"{pe('balance')} Per new referral", f"{symbol()}{money(fixed)}"))
    if percent > 0:
        rows.append((f"{pe('earned')} Deposit commission", f"{percent:g}%"))
    return rows


def plan_revenue_total(uid: int) -> float:
    """Money received from all plans, finished ones included."""
    return one("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE user_id=? AND kind='plan_income'", (uid,))


async def pay_deposit_commission(context, uid: int, amount: float):
    """Give the inviter a percentage of the referred user's deposit."""
    percent = float(setting("commission_percent", "0"))
    if setting("referral_enabled", "1") != "1" or percent <= 0 or amount <= 0:
        return
    bonus = round(amount * percent / 100, 2)
    if bonus <= 0:
        return
    with db() as c:
        row = c.execute("SELECT u.referred_by AS ref FROM users u JOIN users i ON i.user_id=u.referred_by "
                        "WHERE u.user_id=? AND u.ref_counted=1 AND i.banned=0", (uid,)).fetchone()
        if not row:
            return
        ref = row["ref"]
        c.execute("UPDATE users SET balance=balance+?, total_earned=total_earned+? WHERE user_id=?",
                  (bonus, bonus, ref))
        c.execute("INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) VALUES(?,?,?,?,?,?)",
                  (ref, "deposit_commission", bonus, currency(), f"Deposit by {uid}", now()))
        balance = c.execute("SELECT balance FROM users WHERE user_id=?", (ref,)).fetchone()["balance"]
    await send_card(context.bot, ref, table_card("Deposit Commission", "refer", [
        (f"{pe('user_id')} From user", f"<code>{uid}</code>"),
        (f"{pe('balance')} Deposit", f"{symbol()}{money(amount)}"),
        (f"{pe('earned')} Commission ({percent:g}%)", f"{symbol()}{money(bonus)}"),
        (f"{pe('balance')} New balance", f"{symbol()}{money(balance)}"),
    ]))
    await activity(context, activity_msg("commission", ref=ref, uid=uid, amount=bonus))


def join_bonus(c=None) -> float:
    if c is None:
        return float(setting("join_bonus", "15"))
    row = c.execute("SELECT value FROM settings WHERE key='join_bonus'").fetchone()
    return float(row["value"]) if row else 0


def credit_referral(uid: int):
    """Count the referral once. Returns the inviter ID only the first time."""
    with db() as c:
        first = c.execute("UPDATE users SET ref_counted=1 WHERE user_id=? AND ref_counted=0", (uid,)).rowcount
        if not first:
            return None
        ref = c.execute("SELECT referred_by FROM users WHERE user_id=?", (uid,)).fetchone()["referred_by"]
        if not ref or not c.execute("SELECT 1 FROM users WHERE user_id=? AND banned=0", (ref,)).fetchone():
            return None
        c.execute("UPDATE users SET referrals=referrals+1 WHERE user_id=?", (ref,))
        bonus = join_bonus(c)
        if bonus > 0:
            c.execute("UPDATE users SET balance=balance+?, total_earned=total_earned+? WHERE user_id=?",
                      (bonus, bonus, uid))
            c.execute("INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) VALUES(?,?,?,?,?,?)",
                      (uid, "join_bonus", bonus, currency(), "Joining bonus", now()))
        value = float(setting("commission_value", "2"))
        if setting("referral_enabled", "1") == "1" and value > 0:
            c.execute("UPDATE users SET balance=balance+?, total_earned=total_earned+? WHERE user_id=?",
                      (value, value, ref))
            c.execute("INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) VALUES(?,?,?,?,?,?)",
                      (ref, "referral", value, currency(), f"Referral joined: {uid}", now()))
        return ref


async def finish_join(context, tg_user):
    """Call only after the force-join check has passed."""
    ref = credit_referral(tg_user.id)
    if ref:
        await notify_referrer(context, tg_user)
        if join_bonus() > 0:
            await send_card(context.bot, tg_user.id, table_card("Joining Bonus", "balance", [
                ("Bonus", f"{symbol()}{money(join_bonus())}")], footer="Added to your balance."))
        await activity(context, activity_msg("referral", ref=ref, uid=tg_user.id))


async def send_welcome(message, tg_user):
    if setting("plan_enabled", "1") == "1":
        plan_rows = [
            (f"{pe('plan_title')} Subscription", "Buy a plan with your balance"),
        ]
    else:
        plan_rows = [(f"{pe('plan_title')} Subscription", "Coming soon")]
    text = table_card(f"Welcome, {tg_user.first_name or 'User'}!", "star", [
        (f"{pe('star')} Free Earn", "Earn rewards through the web app"),
        (f"{pe('plan_hour')} Mining System", "Start mining and claim your earnings"),
        ("🤖 Robot System", "Activate robots to earn while mining"),
        (f"{pe('support')} Help", "Tap Support anytime"),
    ] + plan_rows, footer=f"{pe('check')} Choose a button below to start.")
    await reply_card(message, text, user_keyboard(tg_user.id))


async def notify_referrer(context, new_user):
    with db() as c:
        row = c.execute("SELECT referred_by FROM users WHERE user_id=?", (new_user.id,)).fetchone()
        ref = row["referred_by"] if row else None
        if not ref:
            return
        inviter = c.execute("SELECT balance,referrals FROM users WHERE user_id=?", (ref,)).fetchone()
        bonus = c.execute("SELECT amount FROM transactions WHERE user_id=? AND kind='referral' AND note=?",
                          (ref, f"Referral joined: {new_user.id}")).fetchone()
    await send_card(context.bot, ref, table_card("New Referral Joined", "refer", [
        (f"{pe('person')} Name", html.escape(new_user.full_name)),
        (f"{pe('username')} Username", html.escape(f"@{new_user.username}" if new_user.username else "N/A")),
        (f"{pe('user_id')} User ID", f"<code>{new_user.id}</code>"),
        (f"{pe('earned')} Bonus", f"{symbol()}{money(bonus['amount'] if bonus else 0)}"),
        (f"{pe('balance')} New balance", f"{symbol()}{money(inviter['balance'])}"),
        (f"{pe('referrals')} Total referrals", str(inviter["referrals"])),
    ]))


def consol_timer():
    """(minutes, low, high) or None."""
    value = setting("consol_timer", "").split()
    return tuple(map(int, value)) if len(value) == 3 else None


def consol_active() -> bool:
    return setting("consol_enabled", "0") == "1" and consol_timer() is not None


def mask_uid(uid) -> str:
    s = str(uid)
    return f"{s[:4]}****{s[-2:]}" if len(s) > 6 else f"{s[:2]}****"


def mask_trx_id(trx) -> str:
    """Never expose transaction IDs in real or console activity posts."""
    return "********"


def mask_person_name(value: str) -> str:
    """Mask first and last names while keeping a small readable fragment."""
    parts = str(value or "User").strip().split()
    if not parts:
        return "Use**"
    if len(parts) == 1:
        word = parts[0]
        return (word[:3] + "**") if len(word) > 3 else word[:1] + "**"
    first, last = parts[0], parts[-1]
    first_masked = first[:3] + "**" if len(first) > 3 else first[:1] + "**"
    last_masked = "**" + last[-3:] if len(last) > 3 else "**" + last[-1:]
    return f"{first_masked} {last_masked}"


DEMO_NAMES = [
    "Rahim Khan", "Sabbir Ahmed", "Tanvir Hasan", "Nusrat Jahan", "Mehedi Islam",
    "Sakib Hossain", "Ayesha Akter", "Arif Rahman", "Sumaiya Noor", "Fahim Chowdhury",
    "Imran Kabir", "Mim Sultana", "Nayeem Uddin", "Jannat Ara", "Rifat Mahmud",
    "Farhan Alam", "Tania Karim", "Shakil Ahmed", "Nabila Islam", "Rakibul Hasan",
    "Alex Morgan", "Daniel Smith", "Michael Brown", "Emily Johnson", "James Wilson",
    "Olivia Davis", "Ethan Miller", "Sophia Anderson", "Noah Taylor", "Ava Thomas",
    "Liam Jackson", "Isabella White", "Mason Harris", "Mia Martin", "Lucas Thompson",
    "Charlotte Garcia", "Logan Martinez", "Amelia Robinson", "Benjamin Clark", "Harper Lewis",
    "William Walker", "Evelyn Hall", "Henry Allen", "Abigail Young", "Jack King",
    "Ella Wright", "Owen Scott", "Grace Green", "Samuel Baker", "Chloe Adams",
]


CHANNEL_KINDS = {"new_user", "referral", "commission", "deposit", "request", "handled", "plan", "revenue", "mining"}


def activity_msg(kind: str, **d) -> str:
    """Every activity channel template. User IDs are always masked."""
    if kind not in CHANNEL_KINDS:
        return ""
    uid = f"<code>{mask_uid(d['uid'])}</code>" if "uid" in d else ""
    amt = f"{symbol()}{money(d['amount'])}" if "amount" in d else ""
    name = html.escape(mask_person_name(str(d.get("name", ""))))
    if kind == "new_user":
        return f"{pe('profile')} <b>New user joined</b>\nID: {uid}\nName: {name}"
    if kind == "referral":
        return f"{pe('refer')} <b>Referral joined</b>\nInviter: <code>{mask_uid(d['ref'])}</code>\nNew user: {uid}"
    if kind == "commission":
        return f"{pe('refer')} <b>Deposit commission</b>\nInviter: <code>{mask_uid(d['ref'])}</code>\nFrom: {uid}\nAmount: {amt}"
    if kind == "deposit":
        return (f"{pe('balance')} <b>Deposit approved</b>\nUser: {uid}\nAmount: {amt}\n"
                f"Gateway: SecurePay (Auto Payment)\nTrx ID: <code>{html.escape(mask_trx_id(d['trx']))}</code>\n"
                f"Request: <code>DEP_{d['dep_id']:04d}</code>")
    if kind == "request":
        return (f"{pe('withdraw')} <b>New withdrawal request</b>\nID: <code>{d['code']}</code>\n"
                f"User: {uid}\nAmount: {amt}\nMethod: {html.escape(d['method'])}")
    if kind == "handled":
        ok = d["approved"]
        return (f"{pe('check' if ok else 'warn')} <b>Withdrawal {'approved' if ok else 'rejected'}</b>\n"
                f"ID: <code>{d['code']}</code>\nUser: {uid}\nAmount: {amt}")
    if kind == "plan":
        return f"{pe('star')} <b>Plan purchased</b>\nUser: {uid}\nPlan: {html.escape(d['plan'])}\nPrice: {money_s(d['amount'])}"
    if kind == "revenue":
        return (f"{pe('balance')} <b>Plan revenue</b>\nUser: {uid}\nPlan: {html.escape(d['plan'])}\n"
                f"Revenue: {money_s(d['amount'])}\nHours: {d['done']} / {d['hours']}")
    if kind == "mining":
        title = "<b>Mining claim</b>" if d["claim"] else "🤖 <b>Robot buy</b>"
        return f"{title}\nUser: {uid}\nAmount: {d['usd']:.3f}$"
    if kind == "ticket":
        return f"{pe('support')} <b>New support ticket</b>\nTicket: #{d['tid']}\nUser: {uid}"
    if kind == "balance":
        return f"{pe('balance')} <b>Balance updated by admin</b>\nUser: {uid}\nAction: {d['action']}\nAmount: {amt}"
    if kind == "m_added":
        return f"{pe('check')} <b>Withdrawal method added</b>\nMethod: {name}\nMinimum: {amt}"
    if kind == "m_renamed":
        return f"{pe('stats')} <b>Withdrawal method renamed</b>\nNew name: {name}"
    if kind == "m_min":
        return f"{pe('stats')} <b>Withdrawal minimum updated</b>\nMethod ID: {d['method_id']}\nMinimum: {amt}"
    if kind == "m_removed":
        return f"{pe('warn')} <b>Withdrawal method removed</b>\nMethod: {name}"
    if kind == "m_status":
        return f"{pe('stats')} <b>Withdrawal method status changed</b>\nMethod: {name}\nStatus: {'Enabled' if d['enabled'] else 'Disabled'}"
    raise ValueError(f"Unknown activity template: {kind}")


def _demo_uid() -> int:
    """Synthetic ID used only in visibly labelled demo posts."""
    return random.randint(100000000, 9999999999)


def _demo_amounts(kind: str) -> list[float]:
    """Read amount patterns from this bot's own database; never alter balances."""
    with db() as c:
        if kind == "deposit":
            # Console must display the amount actually credited to the wallet.
            # deposits.paid is the provider-side BDT value and can be very different
            # from the wallet amount when the wallet currency is USD.
            rows = c.execute("SELECT amount FROM transactions WHERE kind='deposit' AND amount > 0 ORDER BY id DESC LIMIT 200").fetchall()
            if not rows:
                rows = c.execute("SELECT amount FROM transactions WHERE kind LIKE '%deposit%' AND amount > 0 ORDER BY id DESC LIMIT 200").fetchall()
            return [float(r[0]) for r in rows if float(r[0]) > 0]
        if kind in ("request", "handled"):
            rows = c.execute("SELECT amount FROM withdrawals WHERE amount > 0 ORDER BY id DESC LIMIT 200").fetchall()
            if not rows:
                rows = c.execute("SELECT amount FROM transactions WHERE kind LIKE '%withdraw%' AND amount > 0 ORDER BY id DESC LIMIT 200").fetchall()
            return [float(r[0]) for r in rows if float(r[0]) > 0]
    return []


def _demo_template_data(kind: str) -> tuple[str, dict]:
    """Build one synthetic example from configured plans and DB amount patterns."""
    uid = _demo_uid()
    with db() as c:
        plans = c.execute("SELECT name,price,per_hour,hours FROM plans WHERE enabled=1 ORDER BY id").fetchall()
        gateways = c.execute("SELECT name FROM payment_methods WHERE enabled=1 ORDER BY id").fetchall()
    if kind == "new_user":
        return kind, {"uid": uid, "name": random.choice(DEMO_NAMES)}
    if kind == "referral":
        return kind, {"uid": uid, "ref": _demo_uid()}
    if kind == "commission":
        return kind, {"uid": uid, "ref": _demo_uid(), "amount": round(float(setting("commission_value", "2") or 2), 2)}
    if kind == "deposit":
        amounts = _demo_amounts("deposit")
        amount = random.choice(amounts) if amounts else float(setting("join_bonus", "15") or 15)
        gateway = "SecurePay (Auto Payment)"
        return kind, {"uid": uid, "amount": amount, "gateway": gateway,
                      "trx": f"DEMO-{secrets.token_hex(4).upper()}", "dep_id": random.randint(1, 999999)}
    if kind == "request" or kind == "handled":
        amounts = _demo_amounts("request")
        amount = random.choice(amounts) if amounts else float(setting("min_withdraw", "10") or 10)
        methods = one_rows("SELECT name FROM payment_methods WHERE enabled=1 ORDER BY id")
        method = random.choice(methods)["name"] if methods else "Configured method"
        code = f"DEV_{random.randint(100000, 999999)}"
        data = {"uid": uid, "code": code, "amount": amount, "method": method}
        if kind == "handled":
            data["approved"] = random.choice([True, False])
        return kind, data
    if kind == "plan":
        if plans:
            plan = random.choice(plans)
            return kind, {"uid": uid, "plan": plan["name"], "amount": float(plan["price"])}
        return kind, {"uid": uid, "plan": "No configured plan", "amount": 0}
    if kind == "revenue":
        if plans:
            plan = random.choice(plans)
            hours = max(1, int(plan["hours"]))
            done = random.randint(1, hours)
            amount = float(plan["per_hour"]) * done
            return kind, {"uid": uid, "plan": plan["name"], "amount": amount, "done": done, "hours": hours}
        return kind, {"uid": uid, "plan": "No configured plan", "amount": 0, "done": 0, "hours": 0}
    if kind == "mining":
        return kind, {"uid": uid, "claim": True, "usd": round(random.uniform(0.01, 2), 3)}
    raise ValueError(f"Unsupported demo template: {kind}")


def demo_activity_message(kind: str, auto: bool = False) -> str:
    _, data = _demo_template_data(kind)
    label = "" if auto else ""
    return f" <b>{label}</b>\n{activity_msg(kind, **data)}"


def test_activity_messages() -> list[str]:
    """One visibly labelled demo sample of every message variant."""
    kinds = []
    for kind in CHANNEL_KINDS:
        if kind == "handled":
            for approved in (True, False):
                _, data = _demo_template_data(kind)
                data["approved"] = approved
                kinds.append((kind, data))
        elif kind == "mining":
            for claim in (True, False):
                kinds.append((kind, {"uid": _demo_uid(), "claim": claim,
                                     "usd": round(random.uniform(0.01, 2), 3)}))
        else:
            kinds.append(_demo_template_data(kind))
    random.shuffle(kinds)
    return [f"\n{activity_msg(kind, **data)}"
            for kind, data in kinds]


async def warn_admins(bot, text: str):
    for aid in admin_ids():
        try:
            await bot.send_message(aid, text)
        except TelegramError:
            pass


async def send_activity(bot, text: str) -> list[str]:
    """Send to every activity channel; returns one error line per failed channel."""
    with db() as c:
        chats = c.execute("SELECT chat_id FROM activity_channels").fetchall()
    errors = []
    for row in chats:
        chat_ref = parse_chat(row["chat_id"])[0] or row["chat_id"]
        try:
            await bot.send_message(chat_ref, text, parse_mode=ParseMode.HTML)
        except TelegramError as e:
            log.warning("Activity channel send failed: %s: %s", row["chat_id"], e)
            errors.append(f"{row['chat_id']}: {e}")
    set_setting("activity_error", errors[0][:150] if errors else "")
    return errors


async def add_activity_channel(context, message, value: str) -> tuple[bool, str]:
    origin = getattr(message, "forward_origin", None)
    source = getattr(origin, "chat", None) or getattr(origin, "sender_chat", None)
    chat_ref = source.id if source else parse_chat(value)[0]
    if chat_ref is None:
        return False, "Send @username, a -100 ID, or forward a post from the channel."
    try:
        chat = await context.bot.get_chat(chat_ref)
        await context.bot.send_message(chat.id, "Activity channel connected.")
    except TelegramError as e:
        return False, f"Cannot post there: {e}. Make the bot an admin with post permission."
    with db() as c:
        c.execute("INSERT OR IGNORE INTO activity_channels(chat_id) VALUES(?)", (str(chat.id),))
    link = f"https://t.me/{chat.username}" if chat.username else chat.invite_link
    if not link:
        try:
            link = await context.bot.export_chat_invite_link(chat.id)
        except TelegramError as e:
            log.warning("No invite link for activity channel: %s", e)
    set_setting("link_activity", link or "")
    return True, f"Activity channel added: {chat.title}"


async def activity(context: ContextTypes.DEFAULT_TYPE, text: str):
    if not text or setting("activity_enabled", "1") != "1":
        return
    if consol_active():
        with db() as c:
            c.execute("INSERT INTO activity_queue(text) VALUES(?)", (text,))
    else:
        await send_activity(context.bot, text)


async def consol_step(app, clock: float):
    """Send at most one queued activity when it is due."""
    active = consol_active()
    if active and clock < app.bot_data.get("consol_next", 0):
        return
    if not active and clock < app.bot_data.get("consol_retry", 0):
        return
    with db() as c:
        row = c.execute("SELECT id,text FROM activity_queue ORDER BY id LIMIT 1").fetchone()
        channels = c.execute("SELECT COUNT(*) FROM activity_channels").fetchone()[0]
    if not channels:
        return
    if not row and active:
        # Continuous demo mode: select a different template at random each cycle.
        # Console demo rotation excludes mining claims entirely.
        console_kinds = [k for k in CHANNEL_KINDS if k != "mining"]
        kinds = [k for k in console_kinds if k != app.bot_data.get("consol_last_kind")]
        kind = random.choice(kinds or console_kinds)
        app.bot_data["consol_last_kind"] = kind
        demo_text = demo_activity_message(kind, auto=True)
        with db() as c:
            cur = c.execute("INSERT INTO activity_queue(text) VALUES(?)", (demo_text,))
            row = c.execute("SELECT id,text FROM activity_queue WHERE id=?", (cur.lastrowid,)).fetchone()
    if not row:
        return
    # Never publish queued mining-claim notices through Console.
    if "<b>Mining claim</b>" in row["text"]:
        with db() as c:
            c.execute("DELETE FROM activity_queue WHERE id=?", (row["id"],))
        return
    errors = await send_activity(app.bot, row["text"])
    if errors and len(errors) == channels:  # nothing delivered: keep it and retry later
        app.bot_data["consol_next"] = app.bot_data["consol_retry"] = clock + 60
        # Delivery errors are logged by send_activity; do not spam admins with
        # repetitive "Activity not sent" notices.
        return
    with db() as c:
        c.execute("DELETE FROM activity_queue WHERE id=?", (row["id"],))
    if active:
        minutes, low, high = consol_timer()
        app.bot_data["consol_next"] = clock + minutes * 60 / random.randint(low, high)


async def consol_loop(app):
    while True:
        try:
            await consol_step(app, asyncio.get_running_loop().time())
        except Exception:
            log.exception("Consol loop error")
        await asyncio.sleep(3)  # also keeps under Telegram's 20 messages/minute


async def on_startup(app):
    await check_emojis(app)
    await app.bot.set_my_commands([("start", "Start the bot")])
    app.bot_data["consol_task"] = asyncio.get_running_loop().create_task(consol_loop(app))
    app.bot_data["plan_task"] = asyncio.get_running_loop().create_task(plan_loop(app))
    app.bot_data["deposit_task"] = asyncio.get_running_loop().create_task(deposit_loop(app))
    init_mining()
    seed_wallet_methods()
    reset_emoji_once()
    app.bot_data["webhook"] = start_webhook_server(app, asyncio.get_running_loop())


async def on_stop(app):
    if app.bot_data.get("webhook"):
        app.bot_data["webhook"].shutdown()
    for name in ("consol_task", "plan_task", "deposit_task"):
        task = app.bot_data.get(name)
        if task:
            task.cancel()


def open_ticket(tid: int):
    with db() as c:
        return c.execute("SELECT * FROM tickets WHERE id=? AND status='open'", (tid,)).fetchone()


def save_ticket_message(tid: int, sender: int, message):
    text = message.text or f"[file] {message.caption or ''}".strip()
    with db() as c:
        c.execute("INSERT INTO ticket_messages(ticket_id,sender_id,message,created_at) VALUES(?,?,?,?)",
                  (tid, sender, text, now()))


def ticket_buttons(tid: int):
    return kb([("Reply", f"tk_reply_{tid}", "success"), ("Close", f"tk_close_{tid}", "danger")],
              [("History", f"tk_view_{tid}", "primary")])


async def user_ticket_message(update, context):
    uid, message = update.effective_user.id, update.message
    with db() as c:
        row = c.execute("SELECT id FROM tickets WHERE user_id=? AND status='open' ORDER BY id DESC", (uid,)).fetchone()
        tid = row["id"] if row else c.execute("INSERT INTO tickets(user_id,created_at) VALUES(?,?)", (uid, now())).lastrowid
    save_ticket_message(tid, uid, message)
    context.user_data.pop("flow", None)
    await reply_card(message, table_card("Message Sent", "check", [
        ("Ticket", f"#{tid}"), ("Status", "Waiting for reply")],
        footer=f"{pe('support')} To write more, tap Support again."))
    card = table_card(f"Ticket #{tid}", "support", [
        (f"{pe('person')} Name", html.escape(update.effective_user.full_name)),
        (f"{pe('user_id')} User ID", f"<code>{uid}</code>"),
        (f"{pe('clock')} Type", "Follow up" if row else "New ticket")])
    for aid in admin_ids():
        try:
            await _rich(context.bot, "sendRichMessage", {"chat_id": aid}, card, ticket_buttons(tid))
            await context.bot.copy_message(aid, message.chat_id, message.message_id)
        except TelegramError as e:
            log.warning("Ticket delivery to %s failed: %s", aid, e)
    if not row:
        await activity(context, activity_msg("ticket", tid=tid, uid=uid))


async def admin_ticket_reply(context, message, tid: int) -> str:
    ticket = open_ticket(tid)
    if not ticket:
        return "This ticket is closed or not found."
    try:
        await _rich(context.bot, "sendRichMessage", {"chat_id": ticket["user_id"]}, table_card(
            "Support Reply", "support", [("Ticket", f"#{tid}")],
            footer=f"{pe('check')} To answer, tap Support and write."))
        await context.bot.copy_message(ticket["user_id"], message.chat_id, message.message_id)
    except TelegramError as e:
        return f"Reply not delivered: {e}"
    save_ticket_message(tid, message.from_user.id, message)
    return f"Reply sent to ticket #{tid}."


async def close_ticket(context, tid: int) -> str:
    ticket = open_ticket(tid)
    if not ticket:
        return "This ticket is already closed or not found."
    with db() as c:
        c.execute("UPDATE tickets SET status='closed' WHERE id=?", (tid,))
    await send_card(context.bot, ticket["user_id"], table_card(
        "Ticket Closed", "check", [("Ticket", f"#{tid}"), ("Status", "Solved")]))
    return f"Ticket #{tid} closed."


async def show_consol(q):
    timer = consol_timer()
    status = "ON" if setting("consol_enabled", "0") == "1" else "OFF"
    await edit_card(q, table_card(f"Consol ({status})", "stats", [
        ("Timer", f"{timer[1]}-{timer[2]} in {timer[0]} min" if timer else "Not set"),
        ("Waiting activity", str(one("SELECT COUNT(*) FROM activity_queue"))),
        ("Activity channels", str(one("SELECT COUNT(*) FROM activity_channels"))),
        ("Last error", html.escape(setting("activity_error") or "None")),
    ]), kb(
        [("Send Test", "consol_test", "primary"), ("Test All Templates", "consol_test_all", "primary")],
        [("Set Timer", "consol_set", "success"), ("Remove Timer", "consol_remove", "danger")],
        [(f"Toggle switch: {status}", "consol_toggle", "primary")], [HOME]))


async def force_join_ok(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    if setting("force_enabled", "0") != "1" or is_admin(user_id):
        return True
    with db() as c:
        channels = c.execute("SELECT chat_id FROM force_channels").fetchall()
    for ch in channels:
        try:
            member = await context.bot.get_chat_member(ch["chat_id"], user_id)
        except TelegramError as e:
            log.warning("Force-join check failed for %s: %s", ch["chat_id"], e)
            # tell admins at most once an hour per channel
            key, stamp = f"fj_warn_{ch['chat_id']}", datetime.now(timezone.utc).timestamp()
            if stamp - context.bot_data.get(key, 0) > 3600:
                context.bot_data[key] = stamp
                for aid in admin_ids():
                    try:
                        await context.bot.send_message(
                            aid, f"Force join check failed for {ch['chat_id']}: {e}\nMake the bot an admin there.")
                    except TelegramError:
                        pass
            return False
        if member.status in ("left", "kicked") or (member.status == "restricted" and not member.is_member):
            return False
    return True


def link_btn(text: str, **kwargs) -> InlineKeyboardButton:
    """Channel buttons always use the link icon, whatever the channel is called."""
    return InlineKeyboardButton(text, icon_custom_emoji_id=emoji_id("link") or None, **kwargs)


async def force_join_prompt(message, context: ContextTypes.DEFAULT_TYPE):
    with db() as c:
        channels = c.execute("SELECT chat_id,invite_url,title FROM force_channels").fetchall()
    rows = []
    for ch in channels:
        if ch["invite_url"]:
            rows.append([link_btn(f"Join {ch['title'] or ch['chat_id']}", url=ch["invite_url"], style="primary")])
    rows.append([_inline_btn("I Joined - Verify", callback_data="force_verify", style="success")])
    await message.reply_text(
        f"{pe('warn')} <b>Join all channels, then press Verify.</b>",
        reply_markup=InlineKeyboardMarkup(rows),
        parse_mode=ParseMode.HTML,
    )


CHANNEL_LINKS = {"activity": "Activity Channel", "main": "Main Channel", "withdraw": "Withdrawal Updates"}


def channel_link(key: str) -> str:
    link = setting(f"link_{key}", "")
    if not link and key == "activity":  # fall back to a public activity channel
        for r in one_rows("SELECT chat_id FROM activity_channels"):
            if r["chat_id"].startswith("@"):
                return "https://t.me/" + r["chat_id"][1:]
    return link


def channel_buttons() -> InlineKeyboardMarkup:
    def button(key, style):
        link = channel_link(key)
        target = {"url": link} if link else {"callback_data": f"nolink_{key}"}
        return _inline_btn(CHANNEL_LINKS[key], style=style, **target)
    return InlineKeyboardMarkup([[button("activity", "primary"), button("main", "primary")],
                                 [button("withdraw", "success")]])


def profile_plan_rows(uid: int) -> list:
    p = active_plan(uid)
    if not p:
        status = "No active plan" if setting("plan_enabled", "1") == "1" else "Coming soon"
        return [(f"{pe('rev_plan')} Current plan", status),
                (f"{pe('rev_total')} Total plan revenue", money_s(plan_revenue_total(uid)))]
    end = datetime.fromisoformat(p["started_at"]) + timedelta(hours=p["hours"])
    left = max(0, int((end - datetime.now(timezone.utc)).total_seconds()))
    return [
        (f"{pe('rev_plan')} Current plan", html.escape(p["name"])),
        (f"{pe('plan_hour')} Per hour", money_s(p["per_hour"])),
        (f"{pe('rev_done')} Hours completed", f"{p['paid_hours']} / {p['hours']}"),
        (f"{pe('rev_earned')} Plan earned", money_s(p["paid_hours"] * p["per_hour"])),
        (f"{pe('rev_left')} Time left", f"{left // 3600}h {left % 3600 // 60}m"),
        (f"{pe('rev_total')} Total plan revenue", money_s(plan_revenue_total(uid))),
    ]


async def send_profile_card(message, uid: int):
    with db() as c:
        row = c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
    text = table_card(
        "My Profile",
        "profile",
        [
            (f"{pe('user_id')} User ID", f"<code>{uid}</code>"),
            (f"{pe('person')} Name", html.escape(row["first_name"] or "N/A")),
            (f"{pe('balance')} Balance", f"{symbol()}{money(row['balance'])}"),
            (f"{pe('earned')} Total earned", f"{symbol()}{money(row['total_earned'])}"),
            (f"{pe('withdrawn')} Total withdrawn", f"{symbol()}{money(row['total_withdrawn'])}"),
            (f"{pe('joined')} Joined", html.escape(row["joined_at"][:10])),
        ] + profile_mining_rows(uid) + profile_plan_rows(uid),
    )
    rows = list(channel_buttons().inline_keyboard) + [[
        _inline_btn("Deposit History", callback_data="hist_dep", style="primary"),
        _inline_btn("Withdrawal History", callback_data="hist_wd", style="primary")]]
    await reply_card(message, text, InlineKeyboardMarkup(rows))


def share_text(mark=lambda key: FALLBACK[key]) -> str:
    bonus = join_bonus()
    lines = [f"You can Claim Joining bonus {symbol()} {money(bonus)}"] if bonus > 0 else []
    custom = (setting("share_message", "") or "").replace("\\n", "\n").strip()
    lines.extend(custom.splitlines() if custom else [
        "✨ Join with us and Earn Easy from Subscription.",
        "💳 And many more Earning Gateways.", "",
        "✅ আমাদের সাথে যুক্ত হন এবং মেম্বারশিপ গ্রহণের মাধ্যমে সহজে আয় করুন।",
        "✨ এবং আরো বিভিন্ন ধরনের উপার্জনের ব্যবস্থা রয়েছে."
    ])
    return "\n".join(lines)


async def send_share_post(message, context, uid: int):
    me = await context.bot.get_me()
    link = f"https://t.me/{me.username}?start={uid}"
    share_url = "https://t.me/share/url?url=" + quote_plus(link) + "&text=" + quote_plus(share_text())
    lines = share_text(pe).split("\n")
    body = f"<p>{pe('link')} {html.escape(link)}</p><p>{'<br>'.join(lines)}</p>"
    await reply_card(message, body, InlineKeyboardMarkup([[_inline_btn("Share Link", url=share_url, style="primary")]]))


async def send_refer_card(message, context: ContextTypes.DEFAULT_TYPE, uid: int):
    me = await context.bot.get_me()
    with db() as c:
        row = c.execute("SELECT referrals FROM users WHERE user_id=?", (uid,)).fetchone()
        ref_income = c.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE user_id=? AND kind IN ('referral','deposit_commission')",
                               (uid,)).fetchone()[0]
    link = f"https://t.me/{me.username}?start={uid}"
    earn = []
    if setting("referral_enabled", "1") == "1":
        fixed = float(setting("commission_value", "2"))
        percent = float(setting("commission_percent", "0"))
        if fixed > 0:
            earn.append(f"{pe('check')} Earn <b>{symbol()}{money(fixed)}</b> when a new user joins with your link.")
        if percent > 0:
            earn.append(f"{pe('check')} Earn <b>{percent:g}%</b> commission on every deposit of your referrals.")
    text = table_card(
        "Refer & Earn",
        "refer",
        [
            ("Total referrals", str(row["referrals"])),
            ("Referral income", f"{symbol()}{money(ref_income)}"),
            ("Your link", html.escape(link)),
        ],
        footer="<br>".join(earn),
    )
    kb = InlineKeyboardMarkup([[
        _inline_btn("Share", callback_data="share_post", style="primary"),
        InlineKeyboardButton("Copy Link", copy_text=CopyTextButton(text=link), style="success",
                             icon_custom_emoji_id=emoji_id("link") or None),
    ]])
    await reply_card(message, text, kb)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    refresh_only = bool(context.args and context.args[0].lower() == "refresh")
    if refresh_only:
        context.user_data.clear()
    ref = None
    if context.args:
        try:
            ref = int(context.args[0])
        except ValueError:
            pass
    fresh = register_user(user, None if refresh_only else ref)
    if fresh:
        await activity(
            context,
            activity_msg("new_user", uid=user.id, name=user.full_name),
        )
    with db() as c:
        banned = c.execute("SELECT banned FROM users WHERE user_id=?", (user.id,)).fetchone()
    if banned and banned["banned"]:
        await update.message.reply_text(f"{pe('warn')} Your account is blocked.", parse_mode=ParseMode.HTML)
        return
    if not await force_join_ok(user.id, context):
        await force_join_prompt(update.message, context)
        return
    await finish_join(context, user)
    await send_welcome(update.message, user)


async def language_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    rows = [[_inline_btn("English", callback_data="lang:en", style="primary"),
             _inline_btn("বাংলা", callback_data="lang:bn", style="success")]]
    await update.effective_message.reply_text("Choose your bot language / ভাষা নির্বাচন করুন:",
                                              reply_markup=InlineKeyboardMarkup(rows))


async def show_admin(update: Update, text: str = "Admin Panel"):
    msg = update.effective_message
    await msg.reply_text(
        f"{pe('admin')} <b>{html.escape(text)}</b>",
        reply_markup=admin_keyboard(),
        parse_mode=ParseMode.HTML,
    )


def wallet_key(name: str) -> str:
    key = key_for(name, "")
    return key if key in ("bkash", "nagad", "rocket", "binance") else "gateway"


def method_label(name: str) -> str:
    """Method name with its wallet emoji."""
    return f"{pe(wallet_key(name))} {html.escape(name)}"


def method_button(method) -> InlineKeyboardButton:
    name, key = method["name"], wallet_key(method["name"])
    eid = emoji_id(key)
    return InlineKeyboardButton(name if eid else f"{FALLBACK[key]} {name}", callback_data=f"method_{method['id']}",
                                style="primary", icon_custom_emoji_id=eid or None)


def history_table(title: str, rows: list) -> str:
    """rows = (id, amount, method, status), already HTML-escaped."""
    head = "".join(f"<th>{h}</th>" for h in ("ID", "Amount", "Method", "Status"))
    body = "".join(f"<tr><td><code>{i}</code></td><td><b>{a}</b></td><td>{m}</td><td>{st}</td></tr>"
                   for i, a, m, st in rows)
    return f"<p>{pe('history')} <b>{title}</b></p><hr/><table bordered><tr>{head}</tr>{body}</table>"


async def send_withdraw_history(message, uid: int):
    with db() as c:
        items = c.execute("SELECT * FROM withdrawals WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)).fetchall()
    if not items:
        text = table_card("Withdraw History", "history", [("Status", "No withdraw requests yet.")])
    else:
        mark = {"pending": "Pending", "approved": "Paid", "rejected": "Rejected"}
        text = history_table("Withdraw History", [
            (r["code"], f"{symbol()}{money(r['amount'])}", method_label(r["method"]), mark[r["status"]]) for r in items])
    await reply_card(message, text)


async def send_deposit_history(message, uid: int):
    with db() as c:
        items = c.execute("SELECT * FROM deposits WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)).fetchall()
    if not items:
        text = table_card("Deposit History", "history", [("Status", "No deposits yet.")])
    else:
        mark = {"closed": "Closed", "payment_pending": "Pending", "pending": "Pending", "completed": "Paid",
                "approved": "Paid", "rejected": "Rejected"}
        text = history_table("Deposit History", [
            (f"DEP_{d['id']:04d}", f"{symbol()}{money(to_wallet(d['amount']))}", html.escape(d["method"]),
             mark.get(d["status"], html.escape(d["status"]))) for d in items])
    await reply_card(message, text)


async def user_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    msg = update.message.text.strip()

    if msg == LABELS["admin"] and is_admin(uid):
        await show_admin(update)
        return
    if msg == LABELS["back_user"]:
        await update.message.reply_text(f"{pe('profile')} <b>User Panel</b>", reply_markup=user_keyboard(uid), parse_mode=ParseMode.HTML)
        return
    if msg == LABELS["profile"]:
        await send_profile_card(update.message, uid)
    elif msg == LABELS["refer"]:
        await send_refer_card(update.message, context, uid)
    elif msg == LABELS["withdraw"]:
        with db() as c:
            user = c.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
            methods = c.execute("SELECT * FROM payment_methods WHERE enabled=1").fetchall()
        min_wd = withdraw_min()
        if not methods or user["balance"] < min_wd:
            text = table_card(
                "Cannot withdraw",
                "warn",
                [
                    ("Minimum withdraw", f"{symbol()}{money(min_wd)}"),
                    ("Your balance", f"{symbol()}{money(user['balance'])}"),
                ],
            )
            await reply_card(update.message, text)
            return
        context.user_data["flow"] = "withdraw_amount"
        await update.message.reply_text(withdraw_prompt(), parse_mode=ParseMode.HTML)
    elif msg in (LABELS["history"], "Withdraw History"):
        await send_withdraw_history(update.message, uid)
    elif msg == LABELS["free_earn"]:
        await show_free_earn(update.message, context)
    elif msg == LABELS["deposit"]:
        await show_deposit(update.message, context)
    elif msg == LABELS["subscription"]:
        await show_plans(update.message, context, uid)
    elif msg == LABELS["support"]:
        context.user_data["flow"] = "support_message"
        text = table_card(
            "Support",
            "support",
            [("Reply time", "Very soon"), ("How", "Write your problem here")],
            footer=f"{pe('check')} {html.escape(setting('support_text'))}",
        )
        await reply_card(update.message, text)
    else:
        await update.message.reply_text("Tap a button below.", reply_markup=user_keyboard(uid))



# ================= admin upgrades =================
def money_s(value) -> str:
    return f"{symbol()}{money(value)}"


def one(sql, args=()):
    with db() as c:
        return c.execute(sql, args).fetchone()[0]


def kb(*rows):
    return InlineKeyboardMarkup([[_inline_btn(t, callback_data=d, style=st) for t, d, st in row] for row in rows])


HOME = ("Admin Home", "adm_home", "primary")


# ---------- force join: username / link / ID / forwarded post ----------
def parse_chat(text: str):
    '''Return (chat reference, link) from any supported input; chat is None if unresolvable.'''
    chat = link = None
    for part in text.split():
        m = re.fullmatch(r"(?:https?://)?(?:www\.)?(?:t|telegram)\.(?:me|dog)/(.+?)/?", part, re.I)
        if m:
            path = m.group(1)
            link = "https://t.me/" + path
            private = re.fullmatch(r"c/(\d+)(?:/\d+)?", path)
            public = re.fullmatch(r"(?:s/)?([A-Za-z]\w{3,31})(?:/\d+)?", path)
            if private:
                chat, link = int("-100" + private.group(1)), None
            elif public:
                chat = chat or "@" + public.group(1)
                link = "https://t.me/" + public.group(1)
        elif re.fullmatch(r"-\d{6,}", part):
            chat = int(part)
        elif re.fullmatch(r"\d{10,}", part):
            chat = int(("-" if part.startswith("100") and len(part) >= 13 else "-100") + part)
        elif re.fullmatch(r"@?[A-Za-z]\w{3,31}", part):
            chat = "@" + part.lstrip("@")
    return chat, link


async def add_force_channel(context, message):
    origin = getattr(message, "forward_origin", None)
    source = getattr(origin, "chat", None) or getattr(origin, "sender_chat", None)
    chat_ref, link = parse_chat(message.text or "")
    if source:
        chat_ref, link = source.id, None
    if chat_ref is None:
        return False, ("This could not be read. Send @username, a public link, a -100 ID, or forward a post "
                       "from the channel. For a private invite link send: -100ID https://t.me/+xxxx")
    try:
        chat = await context.bot.get_chat(chat_ref)
        me = await context.bot.get_chat_member(chat.id, context.bot.id)
        if me.status not in ("administrator", "creator"):
            return False, "Make the bot an admin of that channel/group first, then send it again."
        if not link:
            link = (f"https://t.me/{chat.username}" if chat.username
                    else chat.invite_link or await context.bot.export_chat_invite_link(chat.id))
    except TelegramError as e:
        return False, f"Channel not accessible: {e}. Add the bot there as admin and try again."
    key = f"@{chat.username}" if chat.username else str(chat.id)
    with db() as c:
        c.execute("DELETE FROM force_channels WHERE chat_id IN (?,?)", (key, str(chat.id)))
        c.execute("INSERT INTO force_channels(chat_id,invite_url,title) VALUES(?,?,?)", (key, link, chat.title))
    return True, f"Saved: {chat.title} ({key})"


async def show_force(q):
    with db() as c:
        chans = c.execute("SELECT * FROM force_channels").fetchall()
    status = "ON" if setting("force_enabled", "0") == "1" else "OFF"
    rows = [(f"{pe('link')} {r['title'] or r['chat_id']}", html.escape(f"{r['chat_id']} | {r['invite_url'] or 'no link'}")) for r in chans]
    await edit_card(q, table_card(f"Force Join ({status})", "link", rows or [("Channels", "None")]), kb(
        [("Add Channel", "force_add", "success"), ("Remove Channel", "force_remove", "danger")],
        [(f"Toggle: {status}", "force_toggle", "primary")], [HOME]))


# ---------- summary ----------
def summary_card() -> str:
    local = datetime.now(timezone.utc) + timedelta(hours=6)
    today = (local.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=6)).isoformat()
    week = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()

    def wd(status):
        with db() as c:
            n, total = c.execute("SELECT COUNT(*), COALESCE(SUM(amount),0) FROM withdrawals WHERE status=?",
                                 (status,)).fetchone()
        return f"{n} | {money_s(total)}"

    users = [
        ("Total users", one("SELECT COUNT(*) FROM users")),
        ("New users today", one("SELECT COUNT(*) FROM users WHERE joined_at>=?", (today,))),
        ("New users (7 days)", one("SELECT COUNT(*) FROM users WHERE joined_at>=?", (week,))),
        ("Banned users", one("SELECT COUNT(*) FROM users WHERE banned=1")),
        ("Total referrals", one("SELECT COALESCE(SUM(referrals),0) FROM users")),
        ("Referrals today", one("SELECT COUNT(*) FROM users WHERE referred_by IS NOT NULL AND ref_counted=1 AND joined_at>=?", (today,))),
    ]
    finance = [
        ("Users balance", money_s(one("SELECT COALESCE(SUM(balance),0) FROM users"))),
        ("Total earned", money_s(one("SELECT COALESCE(SUM(total_earned),0) FROM users"))),
        ("Pending withdraw", wd("pending")), ("Approved withdraw", wd("approved")),
        ("Rejected withdraw", wd("rejected")),
    ]
    system = [
        ("Open tickets", one("SELECT COUNT(*) FROM tickets WHERE status='open'")),
        ("Admins", one("SELECT COUNT(*) FROM admins")),
        ("Join channels", one("SELECT COUNT(*) FROM force_channels")),
        ("Payment methods", one("SELECT COUNT(*) FROM payment_methods WHERE enabled=1")),
        ("Referral system", "ON" if setting("referral_enabled") == "1" else "OFF"),
        ("Referral commission", f"{money_s(setting('commission_value'))} join + {setting('commission_percent', '0')}% deposit"),
        ("Minimum withdraw", money_s(withdraw_min())),
        ("Currency", currency()),
    ]
    top = one_rows("SELECT user_id,first_name,referrals FROM users WHERE referrals>0 ORDER BY referrals DESC LIMIT 5")
    leaders = [(f"{r['first_name'] or 'User'} ({r['user_id']})", r["referrals"]) for r in top] or [("Referrers", "None")]
    return (table_card("User Summary", "profile", users) + table_card("Finance Summary", "balance", finance)
            + table_card("System Summary", "stats", system) + table_card("Top Referrers", "refer", leaders))


def one_rows(sql, args=()):
    with db() as c:
        return c.execute(sql, args).fetchall()


# ---------- user manager ----------
USER_MENU = lambda: kb(
    [("Manage Balance", "um_balance", "success"), ("Ban / Unban", "um_ban", "danger")],
    [("User Profile", "um_profile", "primary"), ("All User List", "um_list_0", "primary")], [HOME])


def find_user(text: str):
    text = text.strip()
    with db() as c:
        if text.isdigit():
            return c.execute("SELECT * FROM users WHERE user_id=?", (int(text),)).fetchone()
        return c.execute("SELECT * FROM users WHERE lower(username)=?", (text.lstrip("@").lower(),)).fetchone()


def user_view(r, mode: str):
    uid = r["user_id"]
    rows = [("User ID", f"<code>{uid}</code>"), ("Name", html.escape(r["first_name"] or "N/A")),
            ("Username", html.escape("@" + r["username"] if r["username"] else "N/A")),
            ("Balance", money_s(r["balance"])), ("Status", "Banned" if r["banned"] else "Active")]
    balance_row = [("Add Balance", f"user_add_{uid}", "success"), ("Remove Balance", f"user_sub_{uid}", "danger")]
    set_row = [("Set Balance", f"user_set_{uid}", "primary")]
    ban_row = [("Unban User", f"user_ban_{uid}", "success") if r["banned"] else ("Ban User", f"user_ban_{uid}", "danger")]
    buttons = {"balance": [balance_row, set_row], "ban": [ban_row], "profile": [balance_row, set_row + ban_row]}[mode]
    if mode == "profile":
        pending = one("SELECT COUNT(*) FROM withdrawals WHERE user_id=? AND status='pending'", (uid,))
        rows += [("Total earned", money_s(r["total_earned"])), ("Total withdrawn", money_s(r["total_withdrawn"])),
                 ("Pending requests", pending), ("Total referrals", r["referrals"]),
                 ("Referred by", r["referred_by"] or "N/A"),
                 ("Joined", r["joined_at"][:10])]
    return table_card(f"User {uid}", "profile", rows), kb(*buttons, [("Back", "adm_users", "primary")])


async def show_user_list(q, page: int):
    size = 10
    total = one("SELECT COUNT(*) FROM users")
    pages = max(1, math.ceil(total / size))
    page = min(max(page, 0), pages - 1)
    rows = one_rows("SELECT * FROM users ORDER BY joined_at DESC LIMIT ? OFFSET ?", (size, page * size))
    body = "".join(
        f"<tr><td><code>{r['user_id']}</code></td>"
        f"<td>{html.escape('@' + r['username'] if r['username'] else '-')}</td>"
        f"<td>{money_s(r['balance'])}</td><td>{r['referrals']}</td><td>{'Banned' if r['banned'] else 'Active'}</td></tr>"
        for r in rows)
    text = (f"<p>{pe('profile')} <b>All Users: {total} (page {page + 1}/{pages})</b></p><hr/>"
            f"<table bordered><tr><th>User ID</th><th>Username</th><th>Balance</th><th>Ref</th><th>Status</th></tr>{body}</table>")
    nav = []
    if page > 0:
        nav.append(("Previous", f"um_list_{page - 1}", "primary"))
    if page < pages - 1:
        nav.append(("Next", f"um_list_{page + 1}", "primary"))
    buttons = ([nav] if nav else []) + [[("Download Full List", "um_export", "success")], [("Back", "adm_users", "primary")]]
    await edit_card(q, text, kb(*buttons))


async def export_users(context, chat_id):
    def safe(v):  # stop spreadsheet formula injection from user names
        return "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v

    cols = ["user_id", "username", "first_name", "balance", "total_earned", "total_withdrawn",
            "referrals", "referred_by", "banned", "joined_at"]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "users.csv")
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for r in one_rows("SELECT * FROM users ORDER BY joined_at"):
                w.writerow([safe(r[k]) for k in cols])
        with open(path, "rb") as f:
            await context.bot.send_document(chat_id, f, filename="users.csv")


# ---------- database ----------
TABLES = ("users", "settings", "admins", "payment_methods", "withdrawals", "tickets", "ticket_messages",
          "activity_channels", "force_channels", "transactions", "plans", "user_plans")


async def send_backup(context, chat_id, prefix="backup"):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "copy.db")
        src, dst = sqlite3.connect(DB_PATH), sqlite3.connect(path)
        src.backup(dst)
        src.close()
        dst.close()
        with open(path, "rb") as f:
            await context.bot.send_document(chat_id, f, filename=f"{prefix}-{datetime.now():%Y%m%d-%H%M%S}.db")


def check_database(path: str):
    '''Raise ValueError unless the file is a healthy database of this bot.'''
    con = sqlite3.connect(path)
    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("file is damaged")
        if con.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view')").fetchone():
            raise ValueError("triggers or views are not allowed")
        live = sqlite3.connect(DB_PATH)
        try:
            for table in TABLES:
                need = {r[1] for r in live.execute(f"PRAGMA table_info({table})")}
                have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
                if table in ("plans", "user_plans") and not have:
                    continue  # backups made before subscriptions existed
                if table == "force_channels":
                    need.discard("title")
                if table == "users":
                    need.discard("ref_counted")
                if table == "withdrawals":
                    need.discard("code")
                if need - have:
                    raise ValueError(f"table {table} is missing or incomplete")
        finally:
            live.close()
    except sqlite3.DatabaseError:
        raise ValueError("not a SQLite database")
    finally:
        con.close()


async def upload_database(context, message):
    doc = message.document
    if not doc or doc.file_size > 20 * 1024 * 1024:
        await message.reply_text("Send the .db file as a document (20 MB maximum).")
        return False
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "upload.db")
        await (await context.bot.get_file(doc.file_id)).download_to_drive(path)
        try:
            check_database(path)
        except ValueError as e:
            await message.reply_text(f"Upload rejected: {e}")
            return False
        await send_backup(context, message.chat_id, "before-upload")
        src, dst = sqlite3.connect(path), sqlite3.connect(DB_PATH, timeout=30)
        src.backup(dst)
        src.close()
        dst.close()
    init_db()
    init_mining()
    seed_wallet_methods()
    reset_emoji_once()
    await message.reply_text("Database restored. The old data was sent to you as a backup.")
    return True


def clear_database():
    with db() as c:
        for table in TABLES:
            c.execute(f"DELETE FROM {table}")
        c.execute("DELETE FROM activity_queue")
        c.execute("DELETE FROM deposits")
        c.execute("DELETE FROM miners")
        c.execute("DELETE FROM robots")
    init_db()
    init_mining()
    seed_wallet_methods()
    reset_emoji_once()


# ---------- broadcast: text, premium emoji, photo, video, voice, file, album ----------
async def send_to_all(context, from_chat: int, message_ids: list[int]):
    users = [r["user_id"] for r in one_rows("SELECT user_id FROM users WHERE banned=0")]
    sent = failed = 0
    for user in users:
        for attempt in range(2):
            try:
                if len(message_ids) == 1:
                    await context.bot.copy_message(user, from_chat, message_ids[0])
                else:
                    await context.bot.copy_messages(user, from_chat, sorted(message_ids))
                sent += 1
                break
            except RetryAfter as e:
                wait = e.retry_after
                await asyncio.sleep(getattr(wait, "total_seconds", lambda: wait)() + 1)
                if attempt:
                    failed += 1
            except TelegramError:
                failed += 1
                break
        await asyncio.sleep(0.05)
    await context.bot.send_message(from_chat, f"Broadcast complete.\nSent: {sent}\nFailed: {failed}")


async def start_broadcast(context, message):
    group = message.media_group_id
    if not group:
        context.user_data.pop("flow", None)
        await message.reply_text("Broadcast started.")
        context.application.create_task(send_to_all(context, message.chat_id, [message.message_id]))
        return
    albums = context.user_data.setdefault("albums", {})
    first = group not in albums
    albums.setdefault(group, []).append(message.message_id)
    if first:
        async def later():
            await asyncio.sleep(2)  # wait for the rest of the album
            ids = albums.pop(group)
            context.user_data.pop("flow", None)
            await send_to_all(context, message.chat_id, ids)

        await message.reply_text("Broadcast started.")
        context.application.create_task(later())


# ---------- subscription plans ----------
def settle_plans(uid: int | None = None, payouts: list | None = None) -> list:
    """Add every completed hour to the balance. Returns the plans that just finished."""
    finished = []
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        sql, args = "SELECT * FROM user_plans WHERE active=1", ()
        if uid is not None:
            sql, args = sql + " AND user_id=?", (uid,)
        for p in c.execute(sql, args).fetchall():
            passed = datetime.now(timezone.utc) - datetime.fromisoformat(p["started_at"])
            done = max(p["paid_hours"], min(p["hours"], int(passed.total_seconds() // 3600)))
            due = done - p["paid_hours"]
            if due:
                amount = due * p["per_hour"]
                c.execute("UPDATE users SET balance=balance+?, total_earned=total_earned+? WHERE user_id=?",
                          (amount, amount, p["user_id"]))
                c.execute("INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) VALUES(?,?,?,?,?,?)",
                          (p["user_id"], "plan_income", amount, currency(), f"{p['name']}: {due}h", now()))
                if payouts is not None:
                    balance = c.execute("SELECT balance FROM users WHERE user_id=?", (p["user_id"],)).fetchone()
                    payouts.append({"uid": p["user_id"], "name": p["name"], "amount": amount, "done": done,
                                    "hours": p["hours"], "earned": done * p["per_hour"],
                                    "balance": balance["balance"] if balance else 0})
            active = 1 if done < p["hours"] else 0
            c.execute("UPDATE user_plans SET paid_hours=?, active=? WHERE id=?", (done, active, p["id"]))
            if not active:
                finished.append(p)
    return finished


async def settle_and_notify(bot, uid: int | None = None):
    payouts = []
    finished = settle_plans(uid, payouts)
    for x in payouts:
        await send_card(bot, x["uid"], table_card("Revenue Received", "rev_title", [
            (f"{pe('rev_plan')} Plan", html.escape(x["name"])),
            (f"{pe('rev_earned')} Revenue", money_s(x["amount"])),
            (f"{pe('rev_done')} Hours completed", f"{x['done']} / {x['hours']}"),
            (f"{pe('rev_total')} Earned from this plan", money_s(x["earned"])),
            (f"{pe('balance')} New balance", money_s(x["balance"])),
        ]))
        await activity(SimpleNamespace(bot=bot),
                       activity_msg("revenue", uid=x["uid"], plan=x["name"], amount=x["amount"], done=x["done"], hours=x["hours"]))
    for p in finished:
        await send_card(bot, p["user_id"], table_card("Plan Completed", "check", [
            ("Plan", html.escape(p["name"])),
            ("Total revenue", money_s(p["hours"] * p["per_hour"])),
        ], footer="You can buy a new plan now."))


async def plan_loop(app):
    while True:
        try:
            await settle_and_notify(app.bot)
        except Exception:
            log.exception("Plan loop error")
        await asyncio.sleep(60)


def active_plan(uid: int):
    with db() as c:
        return c.execute("SELECT * FROM user_plans WHERE user_id=? AND active=1", (uid,)).fetchone()


def plan_card(p, current: bool = False) -> str:
    return table_card(p["name"], "plan_title", [
        (f"{pe('plan_cycle')} Hour cycle", f"{p['hours']} hour"),
        (f"{pe('plan_hour')} Per hour", money_s(p["per_hour"])),
        (f"{pe('plan_price')} Price", money_s(p["price"])),
        (f"{pe('plan_total')} Total revenue", money_s(p["hours"] * p["per_hour"])),
    ], footer=f"{pe('plan_current')} <mark><b>CURRENT PLAN</b></mark>" if current else "")


def plan_buttons(plan_id: int, current: bool) -> InlineKeyboardMarkup:
    if not current:
        return kb([("Buy Now", f"plan_buy_{plan_id}", "primary")])
    return kb([("View Revenue", f"plan_revenue_{plan_id}", "success")])


async def show_plans(message, context, uid: int):
    if setting("plan_enabled", "1") != "1":
        await message.reply_text(f"{pe('plan_cycle')} <b>Coming soon</b>", parse_mode=ParseMode.HTML)
        return
    await settle_and_notify(context.bot, uid)
    running = active_plan(uid)
    plans = one_rows("SELECT * FROM plans WHERE enabled=1 ORDER BY price,id")
    # a running plan stays visible even if the admin removed or edited it
    if running:
        await reply_card(message, plan_card(running, True), plan_buttons(running["plan_id"], True))
        plans = [p for p in plans if p["id"] != running["plan_id"]]
    if not plans and not running:
        await message.reply_text("No subscription plan available right now.")
    for p in plans:
        await reply_card(message, plan_card(p), plan_buttons(p["id"], False))


def buy_plan(uid: int, plan_id: int) -> str:
    """Returns '' on success, otherwise the reason."""
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM user_plans WHERE user_id=? AND active=1", (uid,)).fetchone():
            return "Your current plan must finish before you can buy a new one."
        p = c.execute("SELECT * FROM plans WHERE id=? AND enabled=1", (plan_id,)).fetchone()
        if not p:
            return "This plan is no longer available."
        paid = c.execute("UPDATE users SET balance=balance-? WHERE user_id=? AND balance>=?",
                         (p["price"], uid, p["price"])).rowcount
        if not paid:
            return f"Not enough balance. Price: {money_s(p['price'])}"
        c.execute("INSERT INTO user_plans(user_id,plan_id,name,hours,per_hour,price,started_at) VALUES(?,?,?,?,?,?,?)",
                  (uid, plan_id, p["name"], p["hours"], p["per_hour"], p["price"], now()))
        c.execute("INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) VALUES(?,?,?,?,?,?)",
                  (uid, "plan_buy", -p["price"], currency(), p["name"], now()))
    return ""


async def plan_callback(q, context, data: str, uid: int):
    await settle_and_notify(context.bot, uid)
    running = active_plan(uid)
    if data.startswith("plan_buy_"):
        if setting("plan_enabled", "1") != "1":
            await q.answer("Coming soon", show_alert=True)
            return
        plan_id = int(data.rsplit("_", 1)[1])
        error = buy_plan(uid, plan_id)
        if error:
            await q.answer(error, show_alert=True)
            return
        await q.answer("Plan activated!", show_alert=True)
        p = active_plan(uid)
        await edit_card(q, plan_card(p, True), plan_buttons(plan_id, True))
        await activity(context, activity_msg("plan", uid=uid, plan=p["name"], amount=p["price"]))
    else:  # View Revenue
        tail = data.rsplit("_", 1)[1]
        if not running or (tail.isdigit() and running["plan_id"] != int(tail)):
            await q.answer("This plan has finished. Revenue is in your balance.", show_alert=True)
            old = one_rows("SELECT * FROM plans WHERE id=? AND enabled=1", (int(tail),)) if tail.isdigit() else []
            if old:  # remove the Current mark and bring Buy Now back
                await edit_card(q, plan_card(old[0]), plan_buttons(old[0]["id"], False))
            return
        await q.answer()
        end = datetime.fromisoformat(running["started_at"]) + timedelta(hours=running["hours"])
        left = max(0, int((end - datetime.now(timezone.utc)).total_seconds()))
        await reply_card(q.message, table_card("My Revenue", "rev_title", [
            (f"{pe('rev_plan')} Plan", html.escape(running["name"])),
            (f"{pe('rev_done')} Hours completed", f"{running['paid_hours']} / {running['hours']}"),
            (f"{pe('rev_earned')} Earned so far", money_s(running["paid_hours"] * running["per_hour"])),
            (f"{pe('rev_total')} Total revenue", money_s(running["hours"] * running["per_hour"])),
            (f"{pe('balance')} Received from all plans", money_s(plan_revenue_total(uid))),
            (f"{pe('rev_left')} Time left", f"{left // 3600}h {left % 3600 // 60}m"),
        ], footer=f"{pe('rev_note')} Revenue is added to your balance every hour. You can withdraw it."))


# ---------- admin: plans ----------
PLAN_FORMAT = "Send in this format:\nName | Hours | Per hour | Price\n\nExample:\nVIP 1 | 24 | 5 | 100"


async def show_admin_plans(q):
    plans = one_rows("SELECT * FROM plans WHERE enabled=1 ORDER BY price,id")
    rows = [(p["name"], f"{p['hours']}h | {money_s(p['per_hour'])}/h | Price {money_s(p['price'])}") for p in plans]
    rows = [(n, html.escape(v)) for n, v in rows] or [("Plans", "None")]
    status = "Enabled" if setting("plan_enabled", "1") == "1" else "Disabled"
    await edit_card(q, table_card(f"Subscription Plans ({status})", "star", rows), kb(
        [("Add Plan", "pln_add", "success")],
        [("Disable Subscription", "pln_toggle", "danger") if status == "Enabled"
         else ("Enable Subscription", "pln_toggle", "success")],
        *[[(f"Edit {p['name']}", f"pln_ed_{p['id']}", "primary"),
           (f"Remove {p['name']}", f"pln_rm_{p['id']}", "danger")] for p in plans],
        [HOME]))


def save_plan(text: str, plan_id: int | None = None) -> bool:
    parts = [x.strip() for x in re.split(r"[|\n]", text) if x.strip()]
    try:
        name, hours, per_hour, price = parts
        hours, per_hour, price = int(hours), float(per_hour), float(price)
    except ValueError:
        return False
    if not (len(name) <= 30 and 1 <= hours <= 8760 and 0 < per_hour < 1e9 and 0 < price < 1e9):
        return False
    with db() as c:
        if plan_id is None:
            c.execute("INSERT INTO plans(name,hours,per_hour,price) VALUES(?,?,?,?)", (name, hours, per_hour, price))
        else:
            c.execute("UPDATE plans SET name=?,hours=?,per_hour=?,price=? WHERE id=?",
                      (name, hours, per_hour, price, plan_id))
    return True


# ---------- routing ----------
async def admin_extra(q, context, data: str, uid: int) -> bool:
    if data == "adm_toggle_switch":
        rows = [[_inline_btn(f"{'🟢 ON' if button_enabled(k) else '🔴 OFF'} · {label}",
                             callback_data=f"usrbtn:{k}", style="success" if button_enabled(k) else "danger")]
                for k, label in USER_BUTTONS.items()]
        rows.append([_inline_btn("Back", callback_data="adm_home", style="primary")])
        await q.edit_message_text("<b>USER PANEL BUTTONS</b>\\nTap a switch to enable or disable a button.",
                                  parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("usrbtn:"):
        key = data.split(":", 1)[1]
        if key in USER_BUTTONS:
            set_setting(f"user_button_{key}", "0" if button_enabled(key) else "1")
        await admin_extra(q, context, "adm_toggle_switch", uid)
    elif data == "adm_share_edit":
        context.user_data["flow"] = "share_message"
        await q.message.reply_text("Send the new share message. Joining bonus is added automatically.",
                                   reply_markup=kb([("Cancel", "adm_cancel", "danger")]))
    elif data == "adm_links":
        context.user_data.clear()
        rows = [(label, html.escape(channel_link(key) or "Not set")) for key, label in CHANNEL_LINKS.items()]
        await edit_card(q, table_card("Channel Links", "link", rows), kb(
            [("Activity Channel", "adm_activity", "success")],
            *[[(f"Set {label}", f"lnk_{key}", "primary")] for key, label in CHANNEL_LINKS.items() if key != "activity"],
            [HOME]))
    elif data.startswith("lnk_"):
        key = data[4:]
        context.user_data["flow"] = f"link_{key}"
        await q.message.reply_text(f"Send the {CHANNEL_LINKS[key]} link (https://t.me/... or @username):",
                                   reply_markup=kb([("Cancel", "adm_cancel", "danger")]))
    elif data == "adm_plans":
        context.user_data.clear()
        await show_admin_plans(q)
    elif data == "pln_toggle":
        set_setting("plan_enabled", "0" if setting("plan_enabled", "1") == "1" else "1")
        await show_admin_plans(q)
    elif data == "pln_add" or data.startswith("pln_ed_"):
        context.user_data["flow"] = "plan_add" if data == "pln_add" else f"plan_edit_{data.rsplit('_', 1)[1]}"
        await q.message.reply_text(PLAN_FORMAT, reply_markup=kb([("Cancel", "adm_cancel", "danger")]))
    elif data.startswith("pln_rm_"):
        with db() as c:  # hidden, not deleted: running subscriptions continue
            c.execute("UPDATE plans SET enabled=0 WHERE id=?", (int(data.rsplit("_", 1)[1]),))
        await show_admin_plans(q)
    elif data == "adm_summary":
        await edit_card(q, summary_card(), kb([("Refresh", "adm_summary", "success")], [HOME]))
    elif data == "adm_broadcast":
        context.user_data["flow"] = "broadcast"
        await q.message.reply_text("Send the message now: text, photo, video, voice, audio or file.",
                                   reply_markup=kb([("Cancel", "adm_cancel", "danger")]))
    elif data in ("adm_cancel", "adm_home"):
        context.user_data.clear()
        await q.edit_message_text("Admin Panel", reply_markup=admin_keyboard())
    elif data == "adm_users":
        context.user_data.clear()
        await q.edit_message_text("User Manager", reply_markup=USER_MENU())
    elif data in ("um_balance", "um_ban", "um_profile"):
        context.user_data["flow"] = data
        await q.message.reply_text("Send the user ID or @username:")
    elif data.startswith("um_list_"):
        await show_user_list(q, int(data.rsplit("_", 1)[1]))
    elif data == "um_export":
        await export_users(context, q.message.chat_id)
    elif data.startswith("user_"):
        _, action, target = data.split("_")
        if action == "ban":
            if is_admin(int(target)):
                await q.message.reply_text("An admin cannot be banned.")
                return True
            with db() as c:
                c.execute("UPDATE users SET banned=1-banned WHERE user_id=?", (int(target),))
            r = find_user(target)
            if r:
                await edit_card(q, *user_view(r, "ban"))
        else:
            context.user_data["flow"] = f"adj_{action}_{target}"
            await q.message.reply_text(f"Send the amount to {action} for user {target}:")
    elif data.startswith("tk_"):
        _, action, raw = data.split("_")
        tid = int(raw)
        if action == "close":
            await q.message.reply_text(await close_ticket(context, tid))
        elif not open_ticket(tid):
            await q.message.reply_text("This ticket is closed or not found.")
        elif action == "reply":
            context.user_data.clear()
            context.user_data["flow"] = f"ticket_{tid}"
            await q.message.reply_text(f"Write your reply for ticket #{tid} (text, photo or file):",
                                       reply_markup=kb([("Cancel", "adm_cancel", "danger")]))
        else:
            owner = open_ticket(tid)["user_id"]
            msgs = one_rows("SELECT sender_id,message FROM ticket_messages WHERE ticket_id=? ORDER BY id DESC LIMIT 10", (tid,))
            rows = [("User" if m["sender_id"] == owner else "Admin", html.escape(m["message"][:200])) for m in reversed(msgs)]
            await reply_card(q.message, table_card(f"Ticket #{tid}", "history", rows), ticket_buttons(tid))
    elif data == "adm_consol":
        context.user_data.clear()
        await show_consol(q)
    elif data == "consol_set":
        context.user_data["flow"] = "consol_timer"
        await q.message.reply_text("Send timer like: [10] 15-20\n10 = minutes, 15-20 = activity limit",
                                   reply_markup=kb([("Cancel", "adm_cancel", "danger")]))
    elif data == "consol_test":
        if not one("SELECT COUNT(*) FROM activity_channels"):
            await q.message.reply_text("No activity channel. Add one from Activity Channel first.")
        else:
            errors = await send_activity(context.bot, "TEST message from admin panel.")
            await q.message.reply_text("\n".join(errors) if errors else "Test sent.")
    elif data == "consol_test_all":
        if not one("SELECT COUNT(*) FROM activity_channels"):
            await q.message.reply_text("No activity channel. Add one from Activity Channel first.")
        else:
            tests = test_activity_messages()
            with db() as c:
                # Replace only old demo samples, leaving genuine queued activities untouched.
                c.execute("DELETE FROM activity_queue WHERE text LIKE '🧪%'")
                c.executemany("INSERT INTO activity_queue(text) VALUES(?)", [(t,) for t in tests])
            await q.message.reply_text(f"{len(tests)} demo templates queued once. Timer will deliver them; Consol may remain OFF.")
            await show_consol(q)
    elif data == "consol_remove":
        set_setting("consol_timer", "")
        await show_consol(q)
    elif data == "consol_toggle":
        turning_on = setting("consol_enabled", "0") != "1"
        set_setting("consol_enabled", "1" if turning_on else "0")
        context.bot_data.pop("consol_next", None)
        if not turning_on:
            # Stop any not-yet-sent continuous demo item immediately.
            with db() as c:
                c.execute("DELETE FROM activity_queue WHERE text LIKE '🧪 <b>DEMO AUTO%'")
        await show_consol(q)
    elif data == "adm_force":
        await show_force(q)
    elif data == "force_add":
        context.user_data["flow"] = "force_add"
        await q.message.reply_text("Send @username, a t.me link, a channel ID, or forward a post from the channel.")
    elif data == "force_remove":
        with db() as c:
            chans = c.execute("SELECT chat_id,title FROM force_channels").fetchall()
        if not chans:
            await q.message.reply_text("No channels to remove.")
            return True
        rows = [[link_btn(r["title"] or r["chat_id"], callback_data=f"force_del_{r['chat_id']}", style="danger")]
                for r in chans]
        rows.append([_inline_btn("Back", callback_data="adm_force", style="primary")])
        await q.edit_message_text("Select the channel to remove:", reply_markup=InlineKeyboardMarkup(rows))
    elif data == "force_toggle":
        set_setting("force_enabled", "0" if setting("force_enabled", "0") == "1" else "1")
        await show_force(q)
    elif data.startswith("force_del_"):
        with db() as c:
            c.execute("DELETE FROM force_channels WHERE chat_id=?", (data[len("force_del_"):],))
        await show_force(q)
    elif data == "adm_database" or data.startswith("dbx_"):
        if uid != ADMIN_ID:
            await q.message.reply_text("Only the main admin can manage the database.")
        elif data == "adm_database":
            context.user_data.clear()
            card = table_card("Database", "history", [
                ("Users", one("SELECT COUNT(*) FROM users")),
                ("Withdraw records", one("SELECT COUNT(*) FROM withdrawals")),
                ("File size", f"{os.path.getsize(DB_PATH) / 1024:.1f} KB")])
            await edit_card(q, card, kb(
                [("Upload Database", "dbx_upload", "primary"), ("Download Database", "dbx_download", "success")],
                [("Clear All Data", "dbx_clear", "danger")], [HOME]))
        elif data == "dbx_download":
            await send_backup(context, q.message.chat_id)
        elif data == "dbx_upload":
            context.user_data["flow"] = "db_upload"
            await q.message.reply_text("Send the .db backup file. It will replace all current data.",
                                       reply_markup=kb([("Cancel", "adm_cancel", "danger")]))
        elif data == "dbx_clear":
            context.user_data["confirm_clear"] = True
            await q.edit_message_text(
                "Delete ALL data: users, balances, withdrawals, tickets, channels, methods, settings and admins?",
                reply_markup=kb([("Yes, Delete Everything", "dbx_clearyes", "danger")],
                                [("Cancel", "adm_cancel", "success")]))
        elif data == "dbx_clearyes" and context.user_data.pop("confirm_clear", False):
            await send_backup(context, q.message.chat_id, "before-clear")
            clear_database()
            await q.edit_message_text("All data cleared. A backup was sent above.", reply_markup=kb([HOME]))
    else:
        return False
    return True


def is_banned(uid: int) -> bool:
    r = find_user(str(uid))
    return bool(r and r["banned"]) and not is_admin(uid)


async def admin_input(update, context, flow: str) -> bool:
    message = update.message
    if flow.startswith("ticket_"):
        result = await admin_ticket_reply(context, message, int(flow.split("_")[1]))
        if not result.startswith("Reply not"):
            context.user_data.clear()
        await message.reply_text(result)
    elif flow == "plan_add" or flow.startswith("plan_edit_"):
        plan_id = None if flow == "plan_add" else int(flow.rsplit("_", 1)[1])
        if not save_plan(message.text or "", plan_id):
            await message.reply_text("Wrong format.\n" + PLAN_FORMAT)
            return True
        context.user_data.clear()
        await message.reply_text("Plan saved.", reply_markup=admin_keyboard())
    elif flow.startswith("link_"):
        value = (message.text or "").strip()
        if re.fullmatch(r"@[A-Za-z]\w{3,31}", value):
            value = "https://t.me/" + value[1:]
        if not re.fullmatch(r"https://t\.me/[\w+/\-]+", value):
            await message.reply_text("Wrong link. Example: https://t.me/yourchannel or @yourchannel")
            return True
        set_setting(flow, value)
        context.user_data.clear()
        await message.reply_text("Link saved.", reply_markup=admin_keyboard())
    elif flow == "share_message":
        value = (message.text or "").strip()
        if not value or len(value) > 3500:
            await message.reply_text("Send a message between 1 and 3500 characters.")
            return True
        set_setting("share_message", value)
        context.user_data.clear()
        await message.reply_text("Share message updated.", reply_markup=admin_keyboard())
    elif flow == "join_bonus":
        try:
            value = float(message.text or "")
        except ValueError:
            value = -1
        if not math.isfinite(value) or value < 0:
            await message.reply_text("Enter 0 or a positive number.")
            return True
        set_setting("join_bonus", value)
        context.user_data.clear()
        await message.reply_text(f"Joining bonus saved: {money_s(value)}", reply_markup=admin_keyboard())
    elif flow == "consol_timer":
        m = re.fullmatch(r"\[?\s*(\d+)\s*\]?\s+(\d+)\s*-\s*(\d+)", (message.text or "").strip())
        minutes, low, high = map(int, m.groups()) if m else (0, 0, 0)
        if not (1 <= minutes <= 1440 and 1 <= low <= high <= minutes * 20):
            await message.reply_text("Wrong format. Example: [10] 15-20\n(Max 20 messages per minute)")
            return True
        set_setting("consol_timer", f"{minutes} {low} {high}")
        context.bot_data.pop("consol_next", None)
        context.user_data.clear()
        await message.reply_text(f"Timer saved: {low}-{high} activity in {minutes} minutes.",
                                 reply_markup=admin_keyboard())
    elif flow == "wd_method_add_name" or flow.startswith("wd_method_edit_name_"):
        value = (message.text or "").strip()[:40]
        if not value:
            await message.reply_text("Method name cannot be empty. Send it again.")
            return True
        context.user_data["wd_method_name"] = value
        if flow.startswith("wd_method_edit_name_"):
            method_id = int(flow.rsplit("_", 1)[1])
            with db() as c:
                c.execute("UPDATE payment_methods SET name=? WHERE id=?", (value, method_id))
            await activity(context, activity_msg("m_renamed", name=value))
            context.user_data.clear()
            await message.reply_text("Withdrawal method name updated.")
        else:
            context.user_data["flow"] = "wd_method_add_min"
            await message.reply_text("Set minimum withdrawal amount:")
        return True
    elif flow == "wd_method_add_min" or flow.startswith("wd_method_edit_min_"):
        try:
            minimum = float((message.text or "").strip())
            if not math.isfinite(minimum) or minimum < 0:
                raise ValueError
        except ValueError:
            await message.reply_text("Enter a valid minimum amount (0 or more).")
            return True
        if flow.startswith("wd_method_edit_min_"):
            method_id = int(flow.rsplit("_", 1)[1])
            with db() as c:
                c.execute("UPDATE payment_methods SET min_amount=? WHERE id=?", (minimum, method_id))
            await activity(context, activity_msg("m_min", method_id=method_id, amount=minimum))
            context.user_data.clear()
            await message.reply_text("Minimum amount updated.")
        else:
            context.user_data["wd_method_min"] = minimum
            context.user_data["flow"] = "wd_method_add_confirm"
            name = html.escape(context.user_data.get("wd_method_name", ""))
            kb = InlineKeyboardMarkup([[
                _inline_btn("Confirm", callback_data="wdm_confirm_add", style="success"),
                _inline_btn("Cancel", callback_data="wdm_home", style="danger"),
            ]])
            await message.reply_text(f"Confirm withdrawal method\nName: <b>{name}</b>\nMinimum: {symbol()}{money(minimum)}", parse_mode=ParseMode.HTML, reply_markup=kb)
        return True
    elif flow == "broadcast":
        await start_broadcast(context, message)
    elif flow == "db_upload":
        if update.effective_user.id == ADMIN_ID and await upload_database(context, message):
            context.user_data.clear()
    elif flow == "force_add":
        ok, reply = await add_force_channel(context, message)
        if ok:
            context.user_data.clear()
        await message.reply_text(reply)
    elif flow in ("um_balance", "um_ban", "um_profile"):
        r = find_user(message.text or "")
        if not r:
            await message.reply_text("User not found. Send the user ID or @username again.")
        else:
            context.user_data.clear()
            text, markup = user_view(r, flow.split("_")[1])
            await reply_card(message, text, markup)
    elif flow.startswith("adj_"):
        _, action, target = flow.split("_")
        try:
            value = float(message.text or "")
        except ValueError:
            value = -1
        if not math.isfinite(value) or value < 0:
            await message.reply_text("Enter a valid positive number.")
            return True
        sql = {"add": "UPDATE users SET balance=balance+?, total_earned=total_earned+? WHERE user_id=?",
               "sub": "UPDATE users SET balance=MAX(0,balance-?) WHERE user_id=?",
               "set": "UPDATE users SET balance=? WHERE user_id=?"}[action]
        args = (value, value, int(target)) if action == "add" else (value, int(target))
        before = find_user(target)
        with db() as c:
            c.execute(sql, args)
        after = find_user(target)
        context.user_data.clear()
        if before and after:
            title = {"add": "Balance Added", "sub": "Balance Reduced", "set": "Balance Updated"}[action]
            changed = value if action != "sub" else before["balance"] - after["balance"]
            await send_card(context.bot, int(target), table_card(title, "balance", [
                (f"{pe('earned')} {'New amount' if action == 'set' else 'Amount'}", f"{symbol()}{money(changed)}"),
                (f"{pe('history')} Previous balance", f"{symbol()}{money(before['balance'])}"),
                (f"{pe('balance')} New balance", f"{symbol()}{money(after['balance'])}"),
                (f"{pe('joined')} Date", (datetime.now(timezone.utc) + timedelta(hours=6)).strftime("%Y-%m-%d %I:%M %p")),
            ], footer=f"{pe('admin')} Updated by admin."))
        await activity(context, activity_msg("balance", uid=target, action=action, amount=value))
        await reply_card(message, *user_view(find_user(target), "balance"))
    else:
        return False
    return True


async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.data != "force_verify" and not q.data.startswith("plan_"):  # these answer themselves so alerts can show
        await q.answer()
    data = q.data
    uid = q.from_user.id
    if data.startswith("lang:"):
        lang = data.split(":", 1)[1]
        if lang in ("en", "bn"):
            set_user_language(uid, lang)
        await q.edit_message_text("Language set to English." if lang == "en" else "ভাষা বাংলা করা হয়েছে।")
        await send_welcome(q.message, q.from_user)
        return

    if is_banned(uid):
        if data.startswith("plan_"):
            await q.answer()
        await q.message.reply_text("Your account is blocked.")
        return

    if data == "force_verify":
        if await force_join_ok(uid, context):
            await q.answer()
            await q.edit_message_text(f"{pe('check')} Membership verified.", parse_mode=ParseMode.HTML)
            await finish_join(context, q.from_user)
            await send_welcome(q.message, q.from_user)
        else:
            await q.answer("Please join every required channel first.", show_alert=True)
        return

    if not await force_join_ok(uid, context):
        if data.startswith("plan_"):
            await q.answer()
        await force_join_prompt(q.message, context)
        return

    await finish_join(context, q.from_user)

    if data == "hist_dep":
        await send_deposit_history(q.message, uid)
        return
    if data == "hist_wd":
        await send_withdraw_history(q.message, uid)
        return
    if data.startswith("mn:"):
        await mining_callback(q, context, data, uid)
        return
    if data.startswith("dep:"):
        await deposit_callback(q, context, data, uid)
        return
    if data.startswith("plan_"):
        await plan_callback(q, context, data, uid)
        return
    if data.startswith("nolink_"):
        await q.message.reply_text("This link is not set yet.")
        return
    if data == "share_post":
        await send_share_post(q.message, context, uid)
        return
    if data == "quick_refer":
        await send_refer_card(q.message, context, uid)
        return
    if data == "quick_withdraw":
        with db() as c:
            user = c.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
            methods = c.execute("SELECT * FROM payment_methods WHERE enabled=1").fetchall()
        min_wd = withdraw_min()
        if not methods or user["balance"] < min_wd:
            await reply_card(q.message, table_card("Cannot withdraw", "warn", [("Minimum withdraw", f"{symbol()}{money(min_wd)}"), ("Your balance", f"{symbol()}{money(user['balance'])}")]))
            return
        context.user_data["flow"] = "withdraw_amount"
        await q.message.reply_text(withdraw_prompt(), parse_mode=ParseMode.HTML)
        return

    if data.startswith("method_"):  # normal users must be able to pick a method
        if context.user_data.get("flow") != "withdraw_method":
            return
        with db() as c:
            m = c.execute("SELECT * FROM payment_methods WHERE id=? AND enabled=1", (int(data.split("_")[1]),)).fetchone()
        if m:
            amount = float(context.user_data.get("withdraw_amount", 0))
            if amount < method_min(m):
                context.user_data["flow"] = "withdraw_amount"
                await q.message.reply_text(f"Minimum for {m['name']} is {money_s(method_min(m))}. Send a higher amount:")
                return
            context.user_data.update(flow="withdraw_account", withdraw_method=m["name"])
            await q.message.reply_text(f"{m['name']}\nMinimum: {money_s(method_min(m))}\n\nSend your account number:")
        return

    if not is_admin(uid):
        await q.edit_message_text("Not authorized.")
        return

    if await admin_extra(q, context, data, uid):
        return

    back_home = InlineKeyboardMarkup([[_inline_btn("Admin Home", callback_data="adm_home", style="primary")]])

    if data == "adm_userpanel":
        await q.edit_message_text("Switched to User Panel.")
        await q.message.reply_text("Main menu", reply_markup=user_keyboard(uid))
    elif data == "adm_refer":
        kb = InlineKeyboardMarkup([
            [_inline_btn("Set Fixed", callback_data="ref_fixed", style="primary"), _inline_btn("Set Percent", callback_data="ref_percent", style="primary")],
            [_inline_btn("Set Joining Bonus", callback_data="ref_bonus", style="success")],
            [_inline_btn("Enable / Disable", callback_data="ref_toggle", style="danger"), _inline_btn("Statistics", callback_data="ref_stats", style="primary")],
            [_inline_btn("Admin Home", callback_data="adm_home", style="primary")],
        ])
        text = table_card("Refer Manager", "refer", [("Fixed (per join)", money_s(setting("commission_value"))), ("Percent (deposit)", f"{setting('commission_percent', '0')}%"), ("Joining bonus", money_s(join_bonus())), ("Enabled", setting("referral_enabled"))])
        await edit_card(q, text, kb)
    elif data == "adm_currency":
        kb = InlineKeyboardMarkup([
            [_inline_btn("BDT ৳", callback_data="currency_BDT", style="primary"), _inline_btn("USD $", callback_data="currency_USD", style="primary")],
            [_inline_btn("Set USD Rate", callback_data="usd_rate", style="primary")],
            [_inline_btn("Admin Home", callback_data="adm_home", style="primary")],
        ])
        text = table_card("Currency", "balance", [("Current", currency()), ("1 USD", f"{setting('usd_rate')} BDT")])
        await edit_card(q, text, kb)
    elif data == "adm_withdrawals":
        with db() as c:
            method_count = c.execute("SELECT COUNT(*) FROM payment_methods").fetchone()[0]
            pending_count = c.execute("SELECT COUNT(*) FROM withdrawals WHERE status='pending'").fetchone()[0]
        kb = InlineKeyboardMarkup([
            [_inline_btn("Withdrawal Method", callback_data="wdm_home", style="primary")],
            [_inline_btn(f"Pending Withdrawal ({pending_count})", callback_data="wd_pending", style="success")],
            [_inline_btn("Admin Home", callback_data="adm_home", style="danger")],
        ])
        await edit_card(q, table_card("Withdrawal Manager", "withdraw", [
            ("Withdrawal methods", str(method_count)), ("Pending requests", str(pending_count))
        ]), kb)
    elif data == "wdm_home":
        context.user_data.pop("flow", None)
        context.user_data.pop("wd_method_name", None)
        context.user_data.pop("wd_method_edit_id", None)
        context.user_data.pop("wd_method_min", None)
        with db() as c:
            methods = c.execute("SELECT id,name,details,enabled,min_amount FROM payment_methods ORDER BY id").fetchall()
        rows = [(m["name"], ("Enabled · " if m["enabled"] else "Disabled · ") + f"Minimum: {symbol()}{money(m['min_amount'])}") for m in methods]
        if not rows:
            rows = [("Methods", "No withdrawal methods added")]
        kb = InlineKeyboardMarkup([
            [_inline_btn("Add New Method", callback_data="wdm_add", style="success")],
            [_inline_btn("Remove Method", callback_data="wdm_remove", style="danger")],
            [_inline_btn("Edit Method", callback_data="wdm_edit", style="primary")],
            [_inline_btn("Back", callback_data="adm_withdrawals", style="danger")],
        ])
        await edit_card(q, table_card("Withdrawal Methods", "withdraw", rows), kb)
    elif data == "wdm_add":
        context.user_data["flow"] = "wd_method_add_name"
        await q.message.reply_text("Send method name (e.g. bKash or Nagad):", reply_markup=InlineKeyboardMarkup([[_inline_btn("Cancel", callback_data="wdm_home", style="danger")]]))
    elif data == "wdm_confirm_add":
        if context.user_data.get("flow") != "wd_method_add_confirm":
            await q.answer("No pending method to confirm.", show_alert=True)
            return
        name = context.user_data.get("wd_method_name", "").strip()
        minimum = float(context.user_data.get("wd_method_min", 0))
        with db() as c:
            c.execute("INSERT INTO payment_methods(name,details,enabled,min_amount) VALUES(?,?,1,?)", (name, "", minimum))
        await activity(context, activity_msg("m_added", name=name, amount=minimum))
        context.user_data.clear()
        await q.answer("Withdrawal method added.", show_alert=True)
        await q.edit_message_text("Withdrawal method added successfully.", reply_markup=InlineKeyboardMarkup([[_inline_btn("Withdrawal Methods", callback_data="wdm_home", style="primary")]]))
    elif data == "wdm_remove":
        with db() as c:
            methods = c.execute("SELECT id,name FROM payment_methods ORDER BY id").fetchall()
        if not methods:
            await q.answer("No withdrawal methods to remove.", show_alert=True)
            return
        rows = [[_inline_btn(m["name"], callback_data=f"wdm_rm_{m['id']}", style="danger")] for m in methods]
        rows.append([_inline_btn("Back", callback_data="wdm_home", style="primary")])
        await q.edit_message_text("Select the withdrawal method to remove:", reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("wdm_rm_"):
        method_id = int(data.rsplit("_", 1)[1])
        with db() as c:
            removed = c.execute("SELECT name FROM payment_methods WHERE id=?", (method_id,)).fetchone()
            c.execute("DELETE FROM payment_methods WHERE id=?", (method_id,))
        if removed:
            await activity(context, activity_msg("m_removed", name=removed["name"]))
        await q.answer("Withdrawal method removed.", show_alert=True)
        with db() as c:
            methods = c.execute("SELECT id,name,details,enabled,min_amount FROM payment_methods ORDER BY id").fetchall()
        rows = [(m["name"], ("Enabled · " if m["enabled"] else "Disabled · ") + f"Minimum: {symbol()}{money(m['min_amount'])}") for m in methods] or [("Methods", "No withdrawal methods added")]
        kb = InlineKeyboardMarkup([
            [_inline_btn("Add New Method", callback_data="wdm_add", style="success")],
            [_inline_btn("Remove Method", callback_data="wdm_remove", style="danger")],
            [_inline_btn("Edit Method", callback_data="wdm_edit", style="primary")],
            [_inline_btn("Back", callback_data="adm_withdrawals", style="danger")],
        ])
        await edit_card(q, table_card("Withdrawal Methods", "withdraw", rows), kb)
    elif data == "wdm_edit":
        with db() as c:
            methods = c.execute("SELECT id,name FROM payment_methods ORDER BY id").fetchall()
        if not methods:
            await q.answer("No withdrawal methods to edit.", show_alert=True)
            return
        rows = [[_inline_btn(m["name"], callback_data=f"wdm_ed_{m['id']}", style="primary")] for m in methods]
        rows.append([_inline_btn("Back", callback_data="wdm_home", style="danger")])
        await q.edit_message_text("Select the withdrawal method to edit:", reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("wdm_ed_"):
        method_id = int(data.rsplit("_", 1)[1])
        with db() as c:
            method = c.execute("SELECT * FROM payment_methods WHERE id=?", (method_id,)).fetchone()
        if not method:
            await q.answer("Method not found.", show_alert=True)
            return
        status = "Enabled" if method["enabled"] else "Disabled"
        kb = InlineKeyboardMarkup([
            [_inline_btn("Enable" if not method["enabled"] else "Disable", callback_data=f"wdm_toggle_{method_id}", style="success" if not method["enabled"] else "danger")],
            [_inline_btn("Edit Name", callback_data=f"wdm_name_{method_id}", style="primary"), _inline_btn("Edit Minimum", callback_data=f"wdm_min_{method_id}", style="primary")],
            [_inline_btn("Back", callback_data="wdm_home", style="danger")],
        ])
        await q.edit_message_text(f"{html.escape(method['name'])}\nStatus: {status}\nMinimum: {symbol()}{money(method['min_amount'])}", reply_markup=kb)
    elif data.startswith("wdm_toggle_"):
        method_id = int(data.rsplit("_", 1)[1])
        with db() as c:
            c.execute("UPDATE payment_methods SET enabled=CASE enabled WHEN 1 THEN 0 ELSE 1 END WHERE id=?", (method_id,))
            changed = c.execute("SELECT name,enabled FROM payment_methods WHERE id=?", (method_id,)).fetchone()
        if changed:
            await activity(context, activity_msg("m_status", name=changed["name"], enabled=changed["enabled"]))
        await q.answer("Method status updated.")
        # Re-open the method editor with the new status.
        with db() as c:
            method = c.execute("SELECT * FROM payment_methods WHERE id=?", (method_id,)).fetchone()
        if method:
            status = "Enabled" if method["enabled"] else "Disabled"
            kb = InlineKeyboardMarkup([
                [_inline_btn("Enable" if not method["enabled"] else "Disable", callback_data=f"wdm_toggle_{method_id}", style="success" if not method["enabled"] else "danger")],
                [_inline_btn("Edit Name", callback_data=f"wdm_name_{method_id}", style="primary"), _inline_btn("Edit Minimum", callback_data=f"wdm_min_{method_id}", style="primary")],
                [_inline_btn("Back", callback_data="wdm_home", style="danger")],
            ])
            await q.edit_message_text(f"{html.escape(method['name'])}\nStatus: {status}\nMinimum: {symbol()}{money(method['min_amount'])}", reply_markup=kb)
    elif data.startswith("wdm_name_"):
        method_id = int(data.rsplit("_", 1)[1])
        context.user_data.update(flow=f"wd_method_edit_name_{method_id}", wd_method_edit_id=method_id)
        await q.message.reply_text("Send the new method name:")
    elif data.startswith("wdm_min_"):
        method_id = int(data.rsplit("_", 1)[1])
        context.user_data.update(flow=f"wd_method_edit_min_{method_id}", wd_method_edit_id=method_id)
        await q.message.reply_text("Send the new minimum withdrawal amount:")
    elif data == "wd_pending":
        with db() as c:
            pending = c.execute("SELECT * FROM withdrawals WHERE status='pending' ORDER BY id").fetchall()
        if not pending:
            await q.edit_message_text("No pending withdrawals.", reply_markup=InlineKeyboardMarkup([[_inline_btn("Back", callback_data="adm_withdrawals", style="primary")]]))
            return
        await q.edit_message_text(f"Pending withdrawal requests: {len(pending)}", reply_markup=InlineKeyboardMarkup([[_inline_btn("Back", callback_data="adm_withdrawals", style="primary")]]))
        for w in pending:
            kb = InlineKeyboardMarkup([[
                _inline_btn("Approve", callback_data=f"wd_approve_{w['id']}", style="success"),
                _inline_btn("Reject", callback_data=f"wd_reject_{w['id']}", style="danger"),
            ]])
            text = table_card(
                f"Withdrawal {w['code']}",
                "withdraw",
                [("User", str(w["user_id"])), ("Amount", f"{w['currency']} {money(w['amount'])}"), ("Method", html.escape(w["method"])), ("Account", html.escape(w["account"]))],
            )
            await reply_card(q.message, text, kb)
    elif data == "adm_admins":
        with db() as c:
            admins = c.execute("SELECT user_id FROM admins").fetchall()
        kb = InlineKeyboardMarkup([
            [_inline_btn("Add Admin", callback_data="admin_add", style="primary"), _inline_btn("Remove Admin", callback_data="admin_remove", style="danger")],
            [_inline_btn("Admin Home", callback_data="adm_home", style="primary")],
        ])
        ids = sorted((a["user_id"] for a in admins), key=lambda i: i != ADMIN_ID)
        await edit_card(q, table_card("Admins", "admin", [(str(i), "Owner" if i == ADMIN_ID else "Admin") for i in ids]), kb)
    elif data == "adm_support":
        with db() as c:
            tickets = c.execute("SELECT id,user_id FROM tickets WHERE status='open' ORDER BY id DESC LIMIT 10").fetchall()
        rows = [(f"#{t['id']}", f"User {t['user_id']}") for t in tickets] or [("Tickets", "None")]
        support_kb = InlineKeyboardMarkup(
            [[_inline_btn(f"Open ticket #{t['id']}", callback_data=f"tk_view_{t['id']}", style="primary")] for t in tickets]
            + [[_inline_btn("Back to Admin", callback_data="adm_home", style="danger")]])
        await edit_card(q, table_card("Support Tickets", "support", rows), support_kb)
    elif data == "adm_activity":
        with db() as c:
            chans = c.execute("SELECT chat_id FROM activity_channels").fetchall()
        kb = InlineKeyboardMarkup([
            [_inline_btn("Add", callback_data="activity_add", style="primary"), _inline_btn("Remove", callback_data="activity_remove", style="danger")],
            [_inline_btn("Back", callback_data="adm_links", style="primary")],
        ])
        rows = [(r["chat_id"], "Active") for r in chans] or [("Channels", "None")]
        await edit_card(q, table_card("Activity Channels", "stats", rows), kb)
    elif data in ("admin_add", "admin_remove", "activity_add", "activity_remove"):
        context.user_data["flow"] = data
        await q.message.reply_text("Send user ID:" if data.startswith("admin_") else "Send channel username/ID:")
    elif data in ("ref_fixed", "ref_percent", "usd_rate"):
        context.user_data["flow"] = data
        prompt = "Send commission amount:" if data == "ref_fixed" else "Send commission percentage:" if data == "ref_percent" else "Send BDT value for 1 USD:"
        await q.message.reply_text(prompt)
    elif data == "ref_bonus":
        context.user_data["flow"] = "join_bonus"
        await q.message.reply_text("Send the joining bonus amount (0 = off):")
    elif data == "ref_toggle":
        set_setting("referral_enabled", "0" if setting("referral_enabled", "1") == "1" else "1")
        await q.edit_message_text("Referral status: " + ("Enabled" if setting("referral_enabled") == "1" else "Disabled"), reply_markup=back_home)
    elif data == "ref_stats":
        with db() as c:
            total = c.execute("SELECT COALESCE(SUM(referrals),0) n FROM users").fetchone()["n"]
        await q.edit_message_text(f"Total successful referrals: {total}", reply_markup=back_home)
    elif data.startswith("currency_"):
        new_curr = data.split("_", 1)[1]
        try:
            convert_all(new_curr)
            await q.edit_message_text(f"Currency changed to {new_curr}.", reply_markup=back_home)
        except Exception as e:
            await q.edit_message_text(f"Conversion failed: {e}", reply_markup=back_home)
    elif data.startswith("wd_"):
        _, action, wid = data.split("_")
        with db() as c:
            w = c.execute("SELECT * FROM withdrawals WHERE id=? AND status='pending'", (int(wid),)).fetchone()
            if not w:
                await q.edit_message_text("This request has already been processed.")
                return
            if action == "reject":
                c.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (w["amount"], w["user_id"]))
                c.execute(
                    "INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) VALUES(?,?,?,?,?,?)",
                    (w["user_id"], "withdrawal_refund", w["amount"], w["currency"], f"Rejected withdrawal {w['code']}", now()),
                )
            elif action == "approve":
                c.execute("UPDATE users SET total_withdrawn=total_withdrawn+? WHERE user_id=?", (w["amount"], w["user_id"]))
            c.execute("UPDATE withdrawals SET status=?,handled_at=? WHERE id=?", ("approved" if action == "approve" else "rejected", now(), int(wid)))
        await q.edit_message_text(f"Withdrawal {w['code']} {action}d.")
        await activity(context, activity_msg("handled", code=w["code"], uid=w["user_id"], amount=w["amount"], approved=action == "approve"))
        try:
            await context.bot.send_message(w["user_id"], f"Your withdraw {w['code']} is {'paid' if action == 'approve' else 'rejected. Money is back in your balance'}.")
        except Exception:
            pass


async def commands(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    cmd = update.message.text.split()[0].lower()
    args = context.args
    if cmd == "/admin" and is_admin(uid):
        await show_admin(update)
    elif cmd == "/admin_add" and is_admin(uid) and args:
        target = int(args[0])
        with db() as c:
            c.execute("INSERT OR IGNORE INTO admins(user_id) VALUES(?)", (target,))
        await update.message.reply_text(f"Admin added: {target}")
    elif cmd == "/admin_remove" and uid == ADMIN_ID and args:
        target = int(args[0])
        if target == ADMIN_ID:
            await update.message.reply_text("Main admin cannot be removed.")
        else:
            with db() as c:
                c.execute("DELETE FROM admins WHERE user_id=?", (target,))
            await update.message.reply_text(f"Admin removed: {target}")
    elif cmd == "/user" and is_admin(uid) and args:
        r = find_user(args[0])
        if not r:
            await update.message.reply_text("User not found.")
        else:
            await reply_card(update.message, *user_view(r, "profile"))
    elif cmd == "/activity_add" and is_admin(uid) and args:
        _, reply = await add_activity_channel(context, update.message, args[0])
        await update.message.reply_text(reply)
    elif cmd == "/activity_remove" and is_admin(uid) and args:
        with db() as c:
            c.execute("DELETE FROM activity_channels WHERE chat_id=?", (args[0],))
        set_setting("link_activity", "")
        await update.message.reply_text("Activity channel removed.")
    elif cmd == "/force_add" and is_admin(uid) and args:
        _, reply = await add_force_channel(context, update.message)
        await update.message.reply_text(reply)
    elif cmd == "/force_toggle" and is_admin(uid):
        set_setting("force_enabled", "0" if setting("force_enabled") == "1" else "1")
        await update.message.reply_text("Force join: " + setting("force_enabled"))
    elif cmd == "/reply" and is_admin(uid) and len(args) >= 2:
        tid = int(args[0])
        ticket = open_ticket(tid)
        if not ticket:
            await update.message.reply_text("Open ticket not found.")
        else:
            textmsg = update.message.text.split(maxsplit=2)[2]
            await context.bot.send_message(ticket["user_id"], f"{pe('support')} <b>Support reply (Ticket #{tid}):</b>\n{html.escape(textmsg)}", parse_mode=ParseMode.HTML)
            with db() as c:
                c.execute("INSERT INTO ticket_messages(ticket_id,sender_id,message,created_at) VALUES(?,?,?,?)", (tid, uid, textmsg, now()))
            await update.message.reply_text("Reply sent.")
    elif cmd == "/close" and is_admin(uid) and args:
        await update.message.reply_text(await close_ticket(context, int(args[0])))
    elif cmd == "/method_add" and is_admin(uid) and "|" in " ".join(args):
        name, details = (p.strip() for p in " ".join(args).split("|", 1))
        with db() as c:
            c.execute("INSERT INTO payment_methods(name,details) VALUES(?,?)", (name, details))
        await update.message.reply_text(f"Payment method added: {name}")
    elif cmd == "/emojis" and is_admin(uid):
        lines = [f"{key}: {'OK' if emoji_id(key) else 'missing - use /setemoji ' + key}" for key in FALLBACK]
        await update.message.reply_text("Premium emoji\n" + "\n".join(lines))
    elif cmd == "/setemoji" and is_admin(uid) and args:
        key = args[0].lower()
        ids = [e.custom_emoji_id for e in update.message.entities if e.type == "custom_emoji"]
        if key not in FALLBACK or not ids:
            await update.message.reply_text("Usage: /setemoji balance <premium emoji>\nKeys: " + ", ".join(FALLBACK))
            return
        set_setting(f"emoji_{key}", ids[0])
        await update.message.reply_text(f"Saved: {key}. Send /start to refresh.")
    elif cmd == "/emojipack" and is_admin(uid) and args:
        try:
            pack = await context.bot.get_sticker_set(args[0].rstrip("/").split("/")[-1])
        except TelegramError as e:
            await update.message.reply_text(f"Pack not loaded: {e}")
            return
        found = {}
        for st in pack.stickers:
            if st.custom_emoji_id and st.emoji:
                found.setdefault(st.emoji.replace("\ufe0f", ""), st.custom_emoji_id)
        count = 0
        for key, base in FALLBACK.items():
            if base.replace("\ufe0f", "") in found:
                set_setting(f"emoji_{key}", found[base.replace("\ufe0f", "")])
                count += 1
        await update.message.reply_text(f"{count}/{len(FALLBACK)} emoji saved. Send /start to refresh.")
    else:
        await update.message.reply_text("Command unavailable or missing arguments.")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    msg = (update.message.text or "").strip()
    if msg in LABELS.values():
        context.user_data.clear()
    button_key = next((k for k, label in LABELS.items() if label == msg), None)
    if button_key in USER_BUTTONS and not button_enabled(button_key):
        await update.message.reply_text("This feature is currently disabled by the admin.")
        return
    flow = context.user_data.get("flow")

    if is_banned(uid):
        await update.message.reply_text("Your account is blocked.")
        return

    if flow and is_admin(uid) and not flow.startswith(("dep_", "mn_")):
        if await admin_input(update, context, flow):
            return
        if not msg and flow != "support_message":
            await update.message.reply_text("Please send text.")
            return
        if flow in ("ref_fixed", "ref_percent"):
            try:
                value = float(msg)
            except ValueError:
                await update.message.reply_text("Enter a valid number.")
                return
            if not math.isfinite(value) or value < 0 or (flow == "ref_percent" and value > 100):
                await update.message.reply_text("Enter 0 or more (percent: 0 to 100).")
                return
            set_setting("commission_value" if flow == "ref_fixed" else "commission_percent", value)
            context.user_data.pop("flow", None)
            await update.message.reply_text(f"Commission saved: {value}")
            return
        if flow == "usd_rate":
            try:
                value = float(msg)
            except ValueError:
                await update.message.reply_text("Enter a valid exchange rate.")
                return
            set_setting("usd_rate", value)
            context.user_data.pop("flow", None)
            await update.message.reply_text(f"Rate saved: 1 USD = {value} BDT")
            return
        if flow in ("admin_add", "admin_remove"):
            target = int(msg)
            with db() as c:
                if flow == "admin_add":
                    c.execute("INSERT OR IGNORE INTO admins(user_id) VALUES(?)", (target,))
                elif target != ADMIN_ID:
                    c.execute("DELETE FROM admins WHERE user_id=?", (target,))
            context.user_data.pop("flow", None)
            await update.message.reply_text("Admin list updated.")
            return
        if flow in ("activity_add", "activity_remove"):
            if flow == "activity_add":
                ok, reply = await add_activity_channel(context, update.message, msg)
            else:
                ref = str(parse_chat(msg)[0] or msg)
                with db() as c:
                    ok = c.execute("DELETE FROM activity_channels WHERE chat_id IN (?,?)", (msg, ref)).rowcount > 0
                if ok:
                    set_setting("link_activity", "")
                reply = "Removed." if ok else "Not found. Send it exactly as shown in the list."
            if ok:
                context.user_data.pop("flow", None)
            await update.message.reply_text(reply)
            return

    if not await force_join_ok(uid, context):
        await force_join_prompt(update.message, context)
        return

    await finish_join(context, update.effective_user)

    if flow and flow.startswith("mn_"):
        await mining_text(update, context, flow)
        return
    if flow and flow.startswith("dep_"):
        await deposit_text(update, context, flow)
        return

    if flow == "support_message":
        await user_ticket_message(update, context)
        return

    if not msg:
        await update.message.reply_text("Tap a button below.", reply_markup=user_keyboard(uid))
        return

    if flow == "withdraw_amount":
        try:
            amount = float(msg)
        except ValueError:
            await update.message.reply_text("Enter a valid amount.")
            return
        with db() as c:
            user = c.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
            methods = c.execute("SELECT * FROM payment_methods WHERE enabled=1").fetchall()
        if not math.isfinite(amount) or amount <= 0 or amount > user["balance"] or amount < withdraw_min():
            await update.message.reply_text(f"Wrong amount. Minimum: {money_s(withdraw_min())} | "
                                            f"Your balance: {money_s(user['balance'])}")
            return
        context.user_data["withdraw_amount"] = amount
        context.user_data["flow"] = "withdraw_method"
        kb = InlineKeyboardMarkup([[method_button(m)] for m in methods])
        await update.message.reply_text("Choose payment method:", reply_markup=kb)
        return
    if flow == "withdraw_method":
        await update.message.reply_text("Tap a payment method button.")
        return
    if flow == "withdraw_account":
        amount = context.user_data["withdraw_amount"]
        method = context.user_data["withdraw_method"]
        if not one_rows("SELECT id FROM payment_methods WHERE name=? AND enabled=1", (method,)):
            context.user_data.clear()
            await update.message.reply_text("এই wallet টি এখন বন্ধ আছে। আবার Withdraw চাপুন।")
            return
        if not re.fullmatch(r"[0-9]{9,20}", msg):
            await update.message.reply_text("সঠিক number দিন (কমপক্ষে ৯ সংখ্যা, শুধু digit)।")
            return
        with db() as c:
            user = c.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
            if user["balance"] < amount:
                await update.message.reply_text("Not enough balance.")
                return
            c.execute("UPDATE users SET balance=balance-? WHERE user_id=?", (amount, uid))
            code = new_withdraw_code(c)
            cur = c.execute(
                "INSERT INTO withdrawals(user_id,amount,currency,method,account,created_at,code) VALUES(?,?,?,?,?,?,?)",
                (uid, amount, currency(), method, msg, now(), code),
            )
            wid = cur.lastrowid
        context.user_data.clear()
        await withdraw_card(context.bot, uid, code, f"{symbol()}{money(amount)}", method)
        await activity(context, activity_msg("request", code=code, uid=uid, amount=amount, method=method))
        await notify_withdraw_admins(context.bot, wid, code, uid, f"{symbol()}{money(amount)}", method, msg)
        return
    await user_panel(update, context)


# ---------- deposit system: SecurePay BD auto payment ----------
SECUREPAY_API_BASE = "https://pay.securepaybd.xyz"
def securepay_key() -> str:
    return (setting("securepay_api_key") or os.getenv("SECUREPAY_API_KEY", "")).strip()


def public_base_url() -> str:
    return (setting("securepay_base_url") or os.getenv("PUBLIC_BASE_URL", "")).strip().rstrip("/")


def usd_rate() -> float:
    return float(setting("usd_rate", "120")) or 120.0


def to_wallet(bdt: float) -> float:
    """BDT amount -> current wallet currency."""
    return round(bdt / usd_rate(), 4) if currency() == "USD" else round(bdt, 2)


def bdt(value) -> str:
    return f"BDT {float(value):,.2f}"


def parse_number(text: str):
    try:
        value = float(text.replace(",", "").replace("৳", "").replace("$", "").strip())
    except ValueError:
        return None
    return value if math.isfinite(value) and value >= 0 else None


async def say(bot, chat_id, text: str, markup=None):
    await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML, reply_markup=markup)


def get_deposit(dep_id=None, ref=None):
    with db() as c:
        if ref is not None:
            return c.execute("SELECT * FROM deposits WHERE reference=? AND provider='securepay'", (ref,)).fetchone()
        return c.execute("SELECT * FROM deposits WHERE id=?", (dep_id,)).fetchone()


def cancel_kb():
    return kb([("Cancel", "dep:cancel", "danger")])


def deposit_ready() -> bool:
    # without the webhook listener a paid invoice could never be credited
    return bool(securepay_key() and public_base_url() and os.getenv("PORT", "").strip())


async def show_deposit(message, context):
    context.user_data.clear()
    if not deposit_ready():
        await say(context.bot, message.chat_id, f"{pe('warn')} <b>DEPOSIT TEMPORARILY UNAVAILABLE</b>\n\n"
                  "অনুগ্রহ করে Support-এ যোগাযোগ করুন।")
        return
    context.user_data["flow"] = "dep_amount"
    await say(context.bot, message.chat_id,
              f"{pe('balance')} <b>DEPOSIT REQUEST</b>\n━━━━━━━━━━━━━━━━━━\n"
              f"প্রথমে কত Deposit করতে চান তা লিখুন।\n<b>Amount ({'USD $' if currency() == 'USD' else 'BDT ৳'}):</b>",
              cancel_kb())


async def securepay_request(endpoint: str, payload: dict) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(SECUREPAY_API_BASE + endpoint, json=payload,
                                     headers={"API-KEY": securepay_key()})
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Invalid response from SecurePay")
    return data


async def create_invoice(bot, user, amount: float, pay: int):
    base = public_base_url()
    if not securepay_key() or not base.startswith(("https://", "http://")):
        await say(bot, user.id, f"{pe('warn')} SecurePay এখনো সেট করা হয়নি। Admin-কে জানান।")
        return
    ref = "SP-" + secrets.token_hex(10).upper()
    try:
        result = await securepay_request("/api/create", {
            "amount": f"{pay:.2f}", "currency": "BDT", "cus_name": user.full_name[:80],
            "success_url": f"{base}/securepay/success/{ref}",
            "cancel_url": f"{base}/securepay/cancel/{ref}",
            "webhook_url": f"{base}/securepay/webhook/{ref}",
            "metadata": {"order_id": ref, "customer_id": str(user.id)},
        })
        url = str(result.get("payment_url", "")).strip()
        if str(result.get("status")) not in ("1", "True", "true") or not url.startswith("https://"):
            raise ValueError(str(result.get("message") or "Payment creation failed"))
    except (httpx.HTTPError, ValueError) as e:
        log.warning("SecurePay create failed: %s", e)
        await say(bot, user.id, f"{pe('warn')} Payment তৈরি করা যায়নি। কিছুক্ষণ পর আবার চেষ্টা করুন।")
        return
    with db() as c:
        dep_id = c.execute("INSERT INTO deposits(user_id,amount,paid,method,reference,status,provider,created_at) "
                           "VALUES(?,?,?,'SecurePay (Auto Payment)',?,'payment_pending','securepay',?)",
                           (user.id, amount, pay, ref, now())).lastrowid
    rows = [[_inline_btn("Pay Now", url=url, style="success")]]
    video = setting("deposit_help_video")
    if video:
        icon = emoji_id("video") or None  # set a premium one with /setemoji video
        rows.append([InlineKeyboardButton("Deposit Tutorial Video" if icon else "🎬 Deposit Tutorial Video",
                                          url=video, style="primary", icon_custom_emoji_id=icon)])
    rows.append([_inline_btn("Cancel", callback_data="dep:cancel", style="danger")])
    await say(bot, user.id,
              f"{pe('balance')} <b>SECUREPAY PAYMENT INVOICE</b>\n━━━━━━━━━━━━━━━━━━\n"
              f"Gateway: <b>SecurePay (Auto Payment)</b>\nReference: <code>{ref}</code>\nAmount: <b>{bdt(pay)}</b>\n\n"
              "পেমেন্ট সম্পন্ন করার পর Balance অটো যোগ হবে।", InlineKeyboardMarkup(rows))


async def recheck_deposits(bot):
    """Retry payments SecurePay has reported but that are not completed yet."""
    since = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    with db() as c:
        items = c.execute("SELECT * FROM deposits WHERE status='payment_pending' AND trx!='' AND created_at>=?",
                          (since,)).fetchall()
    for d in items:
        try:
            await securepay_settle(bot, d["trx"], d, True)
        except (httpx.HTTPError, ValueError) as e:
            log.warning("SecurePay recheck failed: %s", e)


async def deposit_loop(app):
    while True:
        try:
            await recheck_deposits(app.bot)
            expire_deposits()
        except Exception:
            log.exception("Deposit loop error")
        await asyncio.sleep(60)


def credit_deposit(dep_id: int, from_status: str, new_status: str, trx: str = ""):
    """Credit a deposit exactly once. Returns (row, wallet amount) or None."""
    rate_row = get_deposit(dep_id)
    if not rate_row:
        return None
    credit, cur = to_wallet(rate_row["amount"]), currency()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        d = c.execute("SELECT * FROM deposits WHERE id=? AND status=?", (dep_id, from_status)).fetchone()
        if not d or (trx and c.execute("SELECT 1 FROM deposits WHERE trx=? AND status='completed'", (trx,)).fetchone()):
            return None
        c.execute("UPDATE deposits SET status=?, trx=?, reviewed_at=? WHERE id=?", (new_status, trx, now(), dep_id))
        c.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (credit, d["user_id"]))
        c.execute("INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) VALUES(?,?,?,?,?,?)",
                  (d["user_id"], "deposit", credit, cur, f"DEP_{dep_id:04d} {d['method']}", now()))
    return d, credit


async def after_credit(bot, d, credit: float, trx: str):
    with db() as c:
        balance = c.execute("SELECT balance FROM users WHERE user_id=?", (d["user_id"],)).fetchone()["balance"]
    await send_card(bot, d["user_id"], table_card("Deposit Successful", "check", [
        ("Request", f"DEP_{d['id']:04d}"), ("Amount", f"{symbol()}{money(credit)}"),
        ("Gateway", "SecurePay (Auto Payment)"), ("Trx ID", f"<code>{html.escape(trx)}</code>"),
        ("New balance", f"{symbol()}{money(balance)}"),
    ]))
    context = SimpleNamespace(bot=bot)
    await pay_deposit_commission(context, d["user_id"], credit)
    await activity(context, activity_msg("deposit", uid=d["user_id"], amount=credit, gateway=d["method"], trx=trx, dep_id=d["id"]))


async def securepay_settle(bot, tid: str, d=None, trusted=False) -> str:
    """Verify with SecurePay, then credit once. trusted = deposit came from our own link."""
    tid = str(tid or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{4,80}", tid):
        return "invalid"
    result = await securepay_request("/api/verify", {"transaction_id": tid})
    status = str(result.get("status", "")).upper()
    meta = result.get("metadata") if isinstance(result.get("metadata"), dict) else {}
    meta_ref = str(meta.get("order_id") or "").strip()
    if d is None and meta_ref:
        d = get_deposit(ref=meta_ref)
    if d is None:
        return "unknown"
    if (meta_ref and meta_ref != d["reference"]) or (not meta_ref and not trusted):
        return "mismatch"
    d = get_deposit(d["id"])
    if d["status"] == "completed":
        return "already"
    if status in ("COMPLETED", "PENDING") and not d["trx"]:
        with db() as c:
            c.execute("UPDATE deposits SET trx=? WHERE id=?", (tid, d["id"]))
    if status == "PENDING":
        return "pending"
    if status != "COMPLETED":
        return "failed"
    try:
        paid = float(result.get("amount", 0))
    except (TypeError, ValueError):
        paid = 0.0
    if not paid + 0.01 >= d["amount"]:  # never credit a smaller payment
        return "amount"
    done = credit_deposit(d["id"], "payment_pending", "completed", tid)
    if not done:
        return "already" if get_deposit(d["id"])["status"] == "completed" else "mismatch"
    await after_credit(bot, done[0], done[1], tid)
    return "credited"


async def deposit_admin_menu(q):
    await q.edit_message_text(
        f"{pe('balance')} <b>DEPOSIT MANAGEMENT</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"Exchange Rate: <b>1 USD = {bdt(usd_rate())}</b>\n"
        f"Deposit Referral Commission: <b>{html.escape(setting('commission_percent', '0'))}%</b>\n"
        f"Tutorial Video: <b>{'Set' if setting('deposit_help_video') else 'Not set'}</b>\n"
        f"Api Connection: <b>{'Connected' if deposit_ready() else 'Not set'}</b>",
        parse_mode=ParseMode.HTML, reply_markup=kb(
            [("Set USD/BDT Rate", "usd_rate", "primary")],
            [("Set Referral Commission", "ref_percent", "primary")],
            [("Set Deposit Tutorial Video", "dep:set_video", "primary")],
            [("Api Connection", "dep:api", "success")],
            [("Admin Home", "adm_home", "danger")]))


async def api_menu(q):
    key = securepay_key()
    masked = key[:4] + "••••••" + key[-3:] if len(key) > 10 else ("Set" if key else "Not set")
    await q.edit_message_text(
        f"<b>API CONNECTION (SecurePay BD)</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"API Key: <code>{html.escape(masked)}</code>\n"
        f"Public Base URL: <code>{html.escape(public_base_url() or 'Not set')}</code>\n\n"
        "Public Base URL = এই bot server-এর public domain।",
        parse_mode=ParseMode.HTML, reply_markup=kb(
            [("Set API Key", "dep:api_key_set", "primary")],
            [("Set Public Base URL", "dep:api_url_set", "primary")],
            [("Remove API Key", "dep:api_key_off", "danger"), ("Remove URL", "dep:api_url_off", "danger")],
            [("Back", "dep:admin", "danger")]))


async def deposit_callback(q, context, data: str, uid: int):
    action = data.split(":")[1]
    flow_data = context.user_data
    if action == "cancel":
        flow_data.clear()
        await q.edit_message_text("Cancelled.")
    elif not is_admin(uid):
        return
    elif action == "admin":
        flow_data.clear()
        await deposit_admin_menu(q)
    elif action == "api":
        flow_data.clear()
        await api_menu(q)
    elif action in ("api_key_off", "api_url_off"):
        set_setting("securepay_api_key" if action == "api_key_off" else "securepay_base_url", "")
        await api_menu(q)
    elif action in ("api_key_set", "api_url_set", "set_video"):
        prompts = {"api_key_set": ("dep_admin_key", "SecurePay API Key পাঠান। (message টি delete করে দেওয়া হবে)"),
                   "api_url_set": ("dep_admin_url", "Public Base URL পাঠান (https://your-app.up.railway.app)"),
                   "set_video": ("dep_admin_video", "Tutorial video URL পাঠান। সরাতে OFF লিখুন।")}
        flow_data.clear()
        flow_data["flow"] = prompts[action][0]
        await say(context.bot, uid, prompts[action][1], cancel_kb())


async def deposit_text(update, context, flow: str):
    """All deposit inputs (user and admin)."""
    bot, uid = context.bot, update.effective_user.id
    msg = (update.message.text or "").strip()
    data = context.user_data

    async def reply(text, markup=None):
        await say(bot, uid, text, markup)

    if not msg:
        await reply("Please send text.")
    elif flow == "dep_amount":
        value = parse_number(msg)
        amount = round(value * usd_rate() if currency() == "USD" else value, 2) if value else 0
        if not 0 < amount <= 1_000_000:
            await reply(f"সঠিক Deposit Amount দিন ({currency()})।")
            return
        data.clear()
        await create_invoice(bot, update.effective_user, amount, math.ceil(amount - 1e-9))  # whole BDT
    elif not is_admin(uid):
        data.clear()
    elif flow == "dep_admin_key":
        try:
            await update.message.delete()  # don't leave the key in chat
        except TelegramError:
            pass
        if not 8 <= len(msg) <= 300 or any(ch.isspace() for ch in msg):
            await reply("Valid API key পাঠান (space ছাড়া)।")
            return
        set_setting("securepay_api_key", msg)
        data.clear()
        await reply("API key saved.")
    elif flow == "dep_admin_url":
        parsed = urlparse(msg)
        if parsed.scheme not in ("http", "https") or not parsed.netloc or len(msg) > 300:
            await reply("Valid URL পাঠান।")
            return
        set_setting("securepay_base_url", f"{parsed.scheme}://{parsed.netloc}")
        data.clear()
        await reply("Public Base URL saved.")
    elif flow == "dep_admin_video":
        if msg.lower() != "off" and not msg.startswith(("https://", "http://")):
            await reply("Valid video URL পাঠান অথবা OFF লিখুন।")
            return
        set_setting("deposit_help_video", "" if msg.lower() == "off" else msg[:500])
        data.clear()
        await reply("Saved.")


FREE_EARN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "free_earn.html")


async def show_free_earn(message, context):
    context.user_data.clear()
    base = public_base_url()
    ready = base.startswith("https://") and os.getenv("PORT", "").strip() and os.path.isfile(FREE_EARN_FILE)
    if not ready:
        await message.reply_text("Free Earn শীঘ্রই আসছে।")
        return
    await message.reply_text(f"{pe('star')} <b>Tap the button below to open Free Earn.</b>", parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup([[
        InlineKeyboardButton("Start Mining", web_app=WebAppInfo(url=f"{base}/freeearn"), style="primary")]]))


def start_webhook_server(app, loop):
    """SecurePay webhook / success redirect. Runs only when the PORT variable exists."""
    port = os.getenv("PORT", "").strip()
    if not port:
        log.warning("PORT is not set: SecurePay webhook listener is off")
        return None

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, text):
            body = text.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def handle_request(self, payload):
            url = urlparse(self.path)
            if url.path == "/mining/api" and self.command == "POST":
                try:
                    job = asyncio.run_coroutine_threadsafe(mining_api(app.bot, payload), loop)
                    return self.reply(200, json.dumps(job.result(timeout=30)))
                except Exception:
                    log.exception("Mining API error")
                    return self.reply(500, json.dumps({"ok": False, "message": "Server error"}))
            parts = url.path.strip("/").split("/")
            if len(parts) == 2 and parts[0] == "logo" and parts[1] in ("bkash.png", "nagad.png", "binance.png"):
                path = os.path.join(os.path.dirname(os.path.abspath(__file__)), parts[1])
                body = b""
                if os.path.isfile(path):
                    with open(path, "rb") as f:
                        body = f.read()
                self.send_response(200 if body else 404)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if parts == ["freeearn"] and os.path.isfile(FREE_EARN_FILE):
                with open(FREE_EARN_FILE, "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if len(parts) < 2 or parts[0] != "securepay":
                return self.reply(404, "not found")
            kind, ref = parts[1], parts[2] if len(parts) > 2 else ""
            if kind == "cancel":
                return self.reply(200, "Payment cancelled. No balance was added.")
            if kind not in ("webhook", "success"):
                return self.reply(404, "not found")
            query = parse_qs(url.query)
            tid = next((str(v) for n in ("transactionId", "transaction_id")
                        for v in (payload.get(n), query.get(n, [""])[0]) if v), "")
            d = get_deposit(ref=ref) if ref else None
            if ref and not d:
                return self.reply(404, "deposit not found")
            if tid:
                if d and re.fullmatch(r"[A-Za-z0-9_\-]{4,80}", tid):
                    with db() as c:
                        c.execute("UPDATE deposits SET trx=? WHERE id=? AND status='payment_pending'", (tid, d["id"]))
                    d = get_deposit(d["id"])
                job = asyncio.run_coroutine_threadsafe(securepay_settle(app.bot, tid, d, bool(ref)), loop)
                if kind == "webhook":
                    try:
                        job.result(timeout=60)
                    except Exception:
                        log.exception("SecurePay webhook error")
                        return self.reply(500, "error")
            elif kind == "webhook":
                return self.reply(400, "missing transaction id")
            self.reply(200, "Payment received. You can return to the bot.")

        def do_GET(self):
            self.handle_request({})

        def do_POST(self):
            try:
                length = max(0, min(int(self.headers.get("Content-Length") or 0), 65536))
                raw = self.rfile.read(length).decode("utf-8", "replace").strip()
                payload = json.loads(raw) if raw.startswith("{") else {k: v[0] for k, v in parse_qs(raw).items()}
            except ValueError:
                return self.reply(400, "bad request")
            self.handle_request(payload)

        def log_message(self, *args):
            pass

    try:
        server = ThreadingHTTPServer(("0.0.0.0", int(port)), Handler)
    except (OSError, ValueError) as e:
        log.error("Webhook listener could not start: %s", e)
        return None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


# ---------- Claud Coin mining (Free Earn mini app) ----------
MINING_DEFAULTS = {"mining_enabled": "0", "mining_free_usd": "0.0219", "mining_coin_rate": "1210",
                   "mining_min_claim": "0.10", "mining_cap_hours": "24"}
MINING_FIELDS = {"mining_free_usd": "Free per hour ($)", "mining_coin_rate": "Coin per $1",
                 "mining_min_claim": "Minimum claim ($)", "mining_cap_hours": "Max hours without claim (0 = no limit)"}
MINING_DEFAULTS.update(mining_tap_coin="1", mining_tap_speed="5", mining_tap_daily="0")
for _k in ("mining_free_usd", "mining_cap_hours", "mining_min_claim"):
    MINING_FIELDS.pop(_k, None)
MINING_FIELDS.update(mining_tap_coin="Free coin per tap", mining_tap_speed="Tap speed (max taps per second)",
                     mining_tap_daily="Daily tap limit (0 = no limit)")
MINING_DEFAULTS.update(mining_tap_enabled="1", mining_notice="")
MINING_FIELDS["mining_wd_min"] = "Minimum withdraw (wallet, 0 = method min)"
ROBOT_FIELDS = {"name": "Name", "multiplier": "Coin per tap", "price": "Price ($)", "days": "Days (0 = lifetime)"}


def init_mining():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS robots(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
          multiplier REAL NOT NULL, price REAL NOT NULL, days INTEGER NOT NULL, enabled INTEGER NOT NULL DEFAULT 1)""")
        c.execute("""CREATE TABLE IF NOT EXISTS miners(user_id INTEGER PRIMARY KEY, pending REAL NOT NULL DEFAULT 0,
          claimed REAL NOT NULL DEFAULT 0, seconds REAL NOT NULL DEFAULT 0, last_at REAL NOT NULL,
          robot TEXT NOT NULL DEFAULT '', multiplier REAL NOT NULL DEFAULT 1, robot_until REAL NOT NULL DEFAULT 0)""")
        for k, v in MINING_DEFAULTS.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        if not c.execute("SELECT 1 FROM settings WHERE key='tap_unlimited_set'").fetchone():
            c.execute("UPDATE settings SET value='0' WHERE key='mining_tap_daily'")
            c.execute("INSERT INTO settings(key,value) VALUES('tap_unlimited_set','1')")
        if "kind" not in {r[1] for r in c.execute("PRAGMA table_info(robots)")}:
            c.execute("ALTER TABLE robots ADD COLUMN kind TEXT NOT NULL DEFAULT 'booster'")
        have = {r[1] for r in c.execute("PRAGMA table_info(miners)")}
        for col, kind in (("tap_at", "REAL NOT NULL DEFAULT 0"), ("tap_day", "TEXT NOT NULL DEFAULT ''"),
                          ("tap_count", "INTEGER NOT NULL DEFAULT 0"), ("auto_name", "TEXT NOT NULL DEFAULT ''"),
                          ("auto_speed", "REAL NOT NULL DEFAULT 0"), ("auto_until", "REAL NOT NULL DEFAULT 0"), ("away", "REAL NOT NULL DEFAULT 0")):
            if col not in have:
                c.execute(f"ALTER TABLE miners ADD COLUMN {col} {kind}")
        if not c.execute("SELECT 1 FROM settings WHERE key='auto_per_second'").fetchone():
            c.execute("UPDATE robots SET multiplier=multiplier/60.0 WHERE kind='auto'")
            c.execute("UPDATE miners SET auto_speed=auto_speed/60.0")
            c.execute("INSERT INTO settings(key,value) VALUES('auto_per_second','1')")
        if not c.execute("SELECT 1 FROM settings WHERE key='robots_seeded'").fetchone():
            c.executemany("INSERT INTO robots(name,multiplier,price,days) VALUES(?,?,?,15)",
                          [("Basic Booster", 2, 3), ("Turbo Booster", 5, 12), ("Quantum Booster", 10, 25)])
            c.execute("INSERT INTO settings(key,value) VALUES('robots_seeded','1')")


def mining_num(key: str) -> float:
    return float(setting(key, MINING_DEFAULTS[key]))


def accrue(m: dict, at: float) -> dict:
    """Add earnings since last_at. Money is kept in USD."""
    elapsed = max(0.0, at - m["last_at"])
    if setting("mining_enabled", "0") != "1":
        elapsed = 0.0
    cap = mining_num("mining_cap_hours") * 3600
    if cap > 0:
        elapsed = min(elapsed, max(0.0, cap - m["seconds"]))
    boosted, mult, expired = 0.0, m["multiplier"], False
    if m["robot"]:
        end = m["robot_until"] or float("inf")  # 0 = lifetime
        boosted = max(0.0, min(m["last_at"] + elapsed, end) - m["last_at"])
        expired = at >= end
    if m["auto_name"]:
        stop = m["auto_until"] or float("inf")
        if setting("mining_enabled", "0") == "1":
            start = m["last_at"]
            auto = max(0.0, min(at, stop) - start)
            extra = max(0.0, min(at, stop, m["robot_until"] or float("inf")) - start) if m["robot"] else 0.0
            base = mining_num("mining_tap_coin")
            coins = m["auto_speed"] * (auto * base + extra * (m["multiplier"] - base))
            m["pending"] += coins / mining_num("mining_coin_rate")
            if at - m["last_at"] > 90:  # the page was closed
                m["away"] += coins
        if at >= stop:
            m.update(auto_name="", auto_speed=0, auto_until=0)
    m["seconds"] += elapsed
    m["last_at"] = at
    if expired:
        m.update(robot="", multiplier=1, robot_until=0)
    return m


def load_miner(c, uid: int) -> dict:
    """Current miner state, settled up to now. Call inside a transaction."""
    at = time.time()
    c.execute("INSERT OR IGNORE INTO miners(user_id,last_at) VALUES(?,?)", (uid, at))
    m = dict(c.execute("SELECT * FROM miners WHERE user_id=?", (uid,)).fetchone())
    accrue(m, at)
    save_miner(c, m)
    return m


def save_miner(c, m: dict):
    c.execute("UPDATE miners SET pending=?, claimed=?, seconds=?, last_at=?, robot=?, multiplier=?, robot_until=?, auto_name=?, auto_speed=?, auto_until=?, away=? "
              "WHERE user_id=?", (m["pending"], m["claimed"], m["seconds"], m["last_at"], m["robot"],
                                  m["multiplier"], m["robot_until"],
                                  m["auto_name"], m["auto_speed"], m["auto_until"], m["away"], m["user_id"]))


def settle_miners():
    """Run before rates change, so earlier time is paid at the earlier rate."""
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        for row in c.execute("SELECT user_id FROM miners").fetchall():
            load_miner(c, row["user_id"])


def auto_credit(uid: int):
    """Move tapped money straight to the main balance. The remainder below one paisa/cent waits."""
    rate = 1 if currency() == "USD" else usd_rate()
    places = 4 if currency() == "USD" else 2
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        m = load_miner(c, uid)
        amount = math.floor(m["pending"] * rate * 10 ** places + 1e-6) / 10 ** places
        if amount <= 0:
            return
        used = amount / rate
        m.update(pending=max(0.0, m["pending"] - used), claimed=m["claimed"] + used)
        save_miner(c, m)
        c.execute("UPDATE users SET balance=balance+?, total_earned=total_earned+? WHERE user_id=?", (amount, amount, uid))
        day = today_bd()
        if not c.execute("UPDATE transactions SET amount=amount+? WHERE user_id=? AND kind='tap_earn' AND note=? AND currency=?",
                         (amount, uid, day, currency())).rowcount:
            c.execute("INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) VALUES(?,?,?,?,?,?)",
                      (uid, "tap_earn", amount, currency(), day, now()))


def today_bd() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=6)).date().isoformat()


def tap_mining(uid: int, count: int):
    """The server enforces tap speed and the daily limit; the page is never trusted."""
    if setting("mining_enabled", "0") != "1" or setting("mining_tap_enabled", "1") != "1":
        return
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        m = load_miner(c, uid)
        at, speed, limit = time.time(), max(1.0, mining_num("mining_tap_speed")), int(mining_num("mining_tap_daily"))
        done = m["tap_count"] if m["tap_day"] == today_bd() else 0
        start = max(m["tap_at"], at - 5)
        n = max(0, min(count, int((at - start) * speed)))
        if limit:
            n = min(n, max(0, limit - done))
        per = m["multiplier"] if m["robot"] else mining_num("mining_tap_coin")
        c.execute("UPDATE miners SET pending=pending+?, tap_at=?, tap_day=?, tap_count=? WHERE user_id=?",
                  (n * per / mining_num("mining_coin_rate"), start + n / speed, today_bd(), done + n, uid))


def mining_state(uid: int, message: str = "") -> dict:
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        m = load_miner(c, uid)
        balance = c.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()["balance"]
        robots = [dict(r) for r in c.execute("SELECT id,name,multiplier,price,days,enabled,kind FROM robots ORDER BY price")]
        robots = [{**r, "off": not r["enabled"]} for r in robots]
        methods = [{"id": x["id"], "name": x["name"], "min": mining_wd_min(x), "on": bool(x["enabled"])} for x in
                   c.execute("SELECT * FROM payment_methods ORDER BY id").fetchall()]
        history = [dict(x) for x in c.execute("SELECT code,amount,method,status FROM withdrawals WHERE user_id=? ORDER BY id DESC LIMIT 5", (uid,))]
    cap = mining_num("mining_cap_hours") * 3600
    return {"ok": True, "message": message, "enabled": setting("mining_enabled", "0") == "1",
            "free": mining_num("mining_free_usd"), "coin": mining_num("mining_coin_rate"),
            "min_claim": mining_num("mining_min_claim"), "cap_left": max(0, cap - m["seconds"]) if cap else None,
            "pending": m["pending"], "claimed": m["claimed"], "balance_num": balance, "balance": f"{symbol()}{money(balance)}",
            "robot": m["robot"], "multiplier": m["multiplier"],
            "tap_coin": mining_num("mining_tap_coin"), "tap_speed": max(1.0, mining_num("mining_tap_speed")),
            "auto_name": m["auto_name"], "auto_speed": m["auto_speed"],
            "auto_left": max(0, m["auto_until"] - time.time()) if m["auto_until"] else 0,
            "tap_on": setting("mining_tap_enabled", "1") == "1", "notice": setting("mining_notice", ""), "away": m["away"],
            "tap_daily": int(mining_num("mining_tap_daily")),
            "taps_today": m["tap_count"] if m["tap_day"] == today_bd() else 0,
            "robot_left": max(0, m["robot_until"] - time.time()) if m["robot_until"] else 0, "robots": robots,
            "methods": methods, "history": history, "symbol": symbol(), "wd_on": setting("mining_wd_enabled", "1") == "1"}


def buy_robot(uid: int, robot_id: int):
    """Returns (ok, message)."""
    rate = 1 if currency() == "USD" else usd_rate()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT * FROM robots WHERE id=? AND enabled=1", (robot_id,)).fetchone()
        if not r or setting("mining_enabled", "0") != "1":
            return False, "Robot is not available."
        m = load_miner(c, uid)
        auto = r["kind"] == "auto"
        if m["auto_name" if auto else "robot"]:
            return False, f"একটি {'Robot' if auto else 'Booster'} এখনো চালু আছে।"
        cost = round(r["price"] * rate, 2)
        if not c.execute("UPDATE users SET balance=balance-? WHERE user_id=? AND balance>=?", (cost, uid, cost)).rowcount:
            return False, f"Balance কম। দরকার {symbol()}{money(cost)}। আগে Deposit করুন।"
        until = time.time() + r["days"] * 86400 if r["days"] else 0
        if auto:
            m.update(auto_name=r["name"], auto_speed=r["multiplier"], auto_until=until)
        else:
            m.update(robot=r["name"], multiplier=r["multiplier"], robot_until=until)
        save_miner(c, m)
        c.execute("INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) VALUES(?,?,?,?,?,?)",
                  (uid, "robot_buy", -cost, currency(), r["name"], now()))
    return True, f"{r['name']} চালু হয়েছে।"


def claim_mining(uid: int):
    """Move mined money to the bot balance. Returns (ok, message)."""
    rate = 1 if currency() == "USD" else usd_rate()
    places = 4 if currency() == "USD" else 2
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        m = load_miner(c, uid)
        amount = math.floor(m["pending"] * rate * 10 ** places) / 10 ** places
        if m["pending"] < mining_num("mining_min_claim") or amount <= 0:
            return False, f"Minimum claim ${mining_num('mining_min_claim'):g}"
        used = amount / rate
        m.update(pending=max(0.0, m["pending"] - used), claimed=m["claimed"] + used, seconds=0)
        save_miner(c, m)
        c.execute("UPDATE users SET balance=balance+?, total_earned=total_earned+? WHERE user_id=?", (amount, amount, uid))
        c.execute("INSERT INTO transactions(user_id,kind,amount,currency,note,created_at) VALUES(?,?,?,?,?,?)",
                  (uid, "mining", amount, currency(), "Claud Coin claim", now()))
    return True, f"{symbol()}{money(amount)} আপনার Balance এ যোগ হয়েছে।"


def webapp_user(init_data: str):
    """User id from Telegram's signed initData, or None. Never trust an id sent by the page."""
    try:
        data = dict(parse_qsl(init_data, keep_blank_values=True))
        given = data.pop("hash")
        secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        check = "\n".join(f"{k}={data[k]}" for k in sorted(data))
        if not hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), given):
            return None
        if time.time() - int(data["auth_date"]) > 86400:
            return None
        return int(json.loads(data["user"])["id"])
    except (KeyError, ValueError, TypeError):
        return None


def earn_report(uid: int) -> str:
    """For admins: where this user's money came from."""
    with db() as c:
        rows = c.execute("SELECT kind, COUNT(*) n, SUM(amount) t FROM transactions WHERE user_id=? GROUP BY kind", (uid,)).fetchall()
    lines = [f"• {r['kind']}: {symbol()}{money(r['t'])} ({r['n']} বার)" for r in rows]
    return "\n\nEarning details:\n" + ("\n".join(lines) or "কোনো record নেই")


async def withdraw_card(bot, uid: int, code, value: str, method: str):
    card = table_card("Withdraw Request", "withdraw", [("ID", f"<code>{code}</code>"), ("Amount", f"<code>{value}</code>"),
                      ("Method", html.escape(method)), ("Status", "Pending")])
    try:
        await _rich(bot, "sendRichMessage", {"chat_id": uid}, card, None)
    except TelegramError as e:
        log.warning("Withdraw card failed: %s", e)


def mining_wd_min(method) -> float:
    return float(setting("mining_wd_min", "0") or 0) or method_min(method)


def expire_deposits():
    cutoff = datetime.fromtimestamp(time.time() - 1200, timezone.utc).isoformat()
    with db() as c:
        c.execute("UPDATE deposits SET status='closed' WHERE status IN ('pending','payment_pending') AND created_at<?", (cutoff,))


def reset_emoji_once():
    """Drop saved overrides once, so the new wallet emoji (and a plain balance icon) show."""
    if setting("wallet_emoji_v2") == "1":
        return
    with db() as c:
        for key in ("balance", "bkash", "nagad", "rocket", "binance", "gateway"):
            c.execute("DELETE FROM settings WHERE key=?", (f"emoji_{key}",))
    set_setting("wallet_emoji_v2", "1")


def withdraw_prompt() -> str:
    example = "5" if currency() == "USD" else "500"
    return (f"{pe('withdraw')} কত withdraw করতে চান?\nAmount <b>{currency()} ({symbol()})</b> তে লিখুন।\n"
            f"ex: <code>{example}</code>")


def profile_mining_rows(uid: int) -> list:
    auto_credit(uid)
    with db() as c:
        m = dict(c.execute("SELECT * FROM miners WHERE user_id=?", (uid,)).fetchone())
    usd = m["claimed"] + m["pending"]
    rate = 1 if currency() == "USD" else usd_rate()

    def active(name, until):
        if not name or (until and until <= time.time()):
            return "নেই"
        return html.escape(name) + (f" ({math.ceil((until - time.time()) / 86400)} days left)" if until else " (Lifetime)")

    return [(f"{pe('earned')} Mining coin", f"{int(usd * mining_num('mining_coin_rate') + 1e-6):,}"),
            (f"{pe('earned')} Mining earned", f"{symbol()}{money(usd * rate)}"),
            (f"{pe('rev_plan')} Robot", active(m["auto_name"], m["auto_until"])),
            (f"{pe('plan_hour')} Booster", active(m["robot"], m["robot_until"]))]


async def notify_withdraw_admins(bot, wid, code, uid: int, amount: str, method: str, account: str):
    text = (f"{pe('withdraw')} <b>Withdrawal</b> <code>{code}</code>\n"
            f"{pe('user_id')} User: <code>{uid}</code>\n"
            f"{pe('balance')} Amount: <code>{amount}</code>\n"
            f"{pe(wallet_key(method))} Method: {html.escape(method)}\n"
            f"{pe('username')} Account: <code>{html.escape(account)}</code>" + html.escape(earn_report(uid)))
    keys = InlineKeyboardMarkup([
        [InlineKeyboardButton("Copy Account", copy_text=CopyTextButton(account)),
         InlineKeyboardButton("Copy Amount", copy_text=CopyTextButton(amount))],
        [InlineKeyboardButton("Copy UID", copy_text=CopyTextButton(str(uid)))],
        [_inline_btn("Approve", callback_data=f"wd_approve_{wid}", style="success"),
         _inline_btn("Reject", callback_data=f"wd_reject_{wid}", style="danger")]])
    for aid in admin_ids():
        try:
            await bot.send_message(aid, text, parse_mode=ParseMode.HTML, reply_markup=keys)
        except TelegramError as e:
            log.warning("Withdraw notice to admin failed: %s", e)


def seed_wallet_methods():
    """Add bKash, Nagad and Binance UID once, so later admin removals stick."""
    if setting("wallet_methods_seeded") == "1":
        return
    with db() as c:
        names = [r["name"].lower() for r in c.execute("SELECT name FROM payment_methods").fetchall()]
        for name in ("bKash", "Nagad", "Binance UID"):
            if not any(name.split()[0].lower() in n for n in names):
                c.execute("INSERT INTO payment_methods(name,details,enabled,min_amount) VALUES(?,?,1,0)", (name, ""))
    set_setting("wallet_methods_seeded", "1")


async def webapp_withdraw(bot, uid: int, payload: dict):
    """Returns (ok, message)."""
    if setting("mining_wd_enabled", "1") != "1":
        return False, "Withdraw: Opening Soon"
    if not await force_join_ok(uid, SimpleNamespace(bot=bot)):
        return False, "আগে bot এ গিয়ে channel এ join করুন।"
    amount = round(float(payload.get("amount", 0)), 4 if currency() == "USD" else 2)
    account = str(payload.get("account", "")).strip()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        m = c.execute("SELECT * FROM payment_methods WHERE id=? AND enabled=1",
                      (int(payload.get("method", 0)),)).fetchone()
        if not m:
            return False, "Payment method বেছে নিন।"
        if not math.isfinite(amount) or amount <= 0 or amount < mining_wd_min(m):
            return False, f"Minimum withdraw {symbol()}{money(mining_wd_min(m))}"
        kind = m["name"].lower()
        pattern = (r"01[0-9]{9}" if "bkash" in kind or "nagad" in kind
                   else r"[0-9]{9,20}")
        if not re.fullmatch(pattern, account):
            return False, "Account number / UID সঠিক নয়।"
        if not c.execute("UPDATE users SET balance=balance-? WHERE user_id=? AND balance>=?",
                         (amount, uid, amount)).rowcount:
            return False, "Balance যথেষ্ট নয়।"
        code = new_withdraw_code(c)
        wid = c.execute(
            "INSERT INTO withdrawals(user_id,amount,currency,method,account,created_at,code) VALUES(?,?,?,?,?,?,?)",
            (uid, amount, currency(), m["name"], account, now(), code)).lastrowid
    value = f"{symbol()}{money(amount)}"
    await activity(SimpleNamespace(bot=bot), activity_msg("request", code=code, uid=uid, amount=amount, method=m["name"]))
    await notify_withdraw_admins(bot, wid, code, uid, value, m["name"], account)
    await withdraw_card(bot, uid, code, value, m["name"])
    return True, f"Withdraw request পাঠানো হয়েছে। ID: {code} | {value} | {m['name']}"


async def mining_api(bot, payload: dict) -> dict:
    uid = webapp_user(str(payload.get("initData", "")))
    with db() as c:
        user = c.execute("SELECT banned FROM users WHERE user_id=?", (uid,)).fetchone() if uid else None
    if not user or user["banned"]:
        return {"ok": False, "message": "Bot থেকে Free Earn আবার খুলুন।"}
    action, message, ok = payload.get("action"), "", False
    if action == "tap":
        try:
            tap_mining(uid, min(1000, int(payload.get("count", 0))))
        except (ValueError, TypeError, OverflowError):
            pass
    if action in ("buy", "claim", "withdraw"):
        before = mining_state(uid)
        try:
            if action == "withdraw":
                ok, message = await webapp_withdraw(bot, uid, payload)
            elif action == "buy":
                ok, message = buy_robot(uid, int(payload.get("robot", 0)))
            else:
                ok, message = claim_mining(uid)
        except (ValueError, TypeError, OverflowError):
            ok, message = False, "Invalid request."
        if ok and action != "withdraw":
            try:
                await bot.send_message(uid, message)
            except TelegramError as e:
                log.warning("Inbox notice failed: %s", e)
            usd = (mining_state(uid)["claimed"] - before["claimed"] if action == "claim" else
                   next((r["price"] for r in before["robots"] if r.get("id") == int(payload.get("robot", 0))), 0))
            title = "💸 <b>Mining claim</b>" if action == "claim" else "🤖 <b>Robot buy</b>"
            await activity(SimpleNamespace(bot=bot), activity_msg("mining", uid=uid, claim=action == "claim", usd=usd))
    auto_credit(uid)
    result = {**mining_state(uid, message), "done": ok}
    if payload.get("open"):
        with db() as c:
            c.execute("UPDATE miners SET away=0 WHERE user_id=?", (uid,))
    return result


async def mining_admin_menu(q):
    with db() as c:
        t = c.execute("SELECT COUNT(*) n, COALESCE(SUM(pending),0) p, COALESCE(SUM(claimed),0) d, "
                      "COALESCE(SUM(robot!='' AND (robot_until=0 OR robot_until>?)),0) r FROM miners", (time.time(),)).fetchone()
    on = setting("mining_enabled", "0") == "1"
    rows = [[("Turn Mining OFF" if on else "Turn Mining ON", "mn:toggle", "danger" if on else "success")]]
    rows += [[(f"Set {label.split(' (')[0]}", f"mn:set:{key}", "primary")] for key, label in MINING_FIELDS.items()]
    wd = setting("mining_wd_enabled", "1") == "1"
    rows += [[("Turn Withdraw OFF" if wd else "Turn Withdraw ON", "mn:wdtoggle", "danger" if wd else "success")]]
    tap = setting("mining_tap_enabled", "1") == "1"
    rows += [[("Turn Manual Tap OFF" if tap else "Turn Manual Tap ON", "mn:taptoggle", "danger" if tap else "success")]]
    rows += [[("Set Popup Notice", "mn:notice", "primary"), ("Remove Notice", "mn:nonotice", "danger")]]
    rows += [[("Robot Plans", "mn:robots", "success"), ("Booster Plans", "mn:boosters", "success")], [("Admin Home", "adm_home", "danger")]]
    free = mining_num("mining_free_usd")
    await q.edit_message_text(
        f"<b>MINING MANAGEMENT</b>\n━━━━━━━━━━━━━━━━━━\nStatus: <b>{'ON' if on else 'OFF'}</b>\nWithdraw: <b>{'ON' if wd else 'OFF'}</b> | Min: <b>{symbol()}{float(setting('mining_wd_min', '0') or 0):g}</b>\n"
        f"Coin rate: <b>{mining_num('mining_coin_rate'):g} CLAUD = $1</b>\n"
        f"Coin per tap: <b>{mining_num('mining_tap_coin'):g}</b> | Tap speed: <b>{mining_num('mining_tap_speed'):g}/s</b>\n"
        f"Daily tap limit: <b>{int(mining_num('mining_tap_daily')) or 'Unlimited'}</b>\n\n"
        f"Miners: <b>{t['n']}</b> | Active boosters: <b>{t['r']}</b>\n"
        f"Total earned: <b>${t['d'] + t['p']:.2f}</b>",
        parse_mode=ParseMode.HTML, reply_markup=kb(*rows))


async def mining_callback(q, context, data: str, uid: int):
    if not is_admin(uid):
        return
    parts = data.split(":")
    action, arg = parts[1], (parts[2] if len(parts) > 2 else "")
    context.user_data.clear()
    if action == "toggle":
        settle_miners()
        set_setting("mining_enabled", "0" if setting("mining_enabled", "0") == "1" else "1")
    if action == "wdtoggle":
        set_setting("mining_wd_enabled", "0" if setting("mining_wd_enabled", "1") == "1" else "1")
    if action == "taptoggle":
        set_setting("mining_tap_enabled", "0" if setting("mining_tap_enabled", "1") == "1" else "1")
    if action == "nonotice":
        set_setting("mining_notice", "")
    if action == "notice":
        context.user_data["flow"] = "mn_notice"
        await say(context.bot, uid, "Web popup এ যে notice দেখাবে সেটা লিখে পাঠান:", kb([("Cancel", "mn:home", "danger")]))
        return
    if action in ("home", "toggle", "wdtoggle", "taptoggle", "nonotice"):
        await mining_admin_menu(q)
        return
    if action == "set" and arg in MINING_FIELDS:
        context.user_data.update(flow="mn_set", mn_key=arg)
        await say(context.bot, uid, f"Send {MINING_FIELDS[arg]}:", kb([("Cancel", "mn:home", "danger")]))
        return
    if action == "add":
        context.user_data.update(flow="mn_add", mn_kind=arg)
        what = "Auto taps per second" if arg == "auto" else "Coin per tap"
        example = "Mini Robot | 0.001 | 3 | 15" if arg == "auto" else "Silver Booster | 2 | 3 | 15"
        await say(context.bot, uid, f"এভাবে পাঠান:\n<code>Name | {what} | Price$ | Days</code>\nযেমন: <code>{example}</code>",
                  kb([("Cancel", "mn:home", "danger")]))
        return
    kind = "auto" if action == "robots" else "booster"
    if action == "edit" and parts[3] in ROBOT_FIELDS:
        context.user_data.update(flow="mn_edit", mn_id=int(arg), mn_field=parts[3])
        await say(context.bot, uid, f"Send new {ROBOT_FIELDS[parts[3]]}:", kb([("Cancel", "mn:robots", "danger")]))
        return
    with db() as c:
        if action == "onoff":
            c.execute("UPDATE robots SET enabled=1-enabled WHERE id=?", (int(arg),))
        elif action == "remove":
            c.execute("DELETE FROM robots WHERE id=?", (int(arg),))
        robot = c.execute("SELECT * FROM robots WHERE id=?", (int(arg or 0),)).fetchone() if action in ("robot", "onoff") else None
        if robot:
            kind = robot["kind"]
        robots = c.execute("SELECT * FROM robots WHERE kind=? ORDER BY price", (kind,)).fetchall()
    unit = "taps/sec" if kind == "auto" else "coin/tap"
    listing = "mn:robots" if kind == "auto" else "mn:boosters"
    if robot:
        rows = [[(f"Edit {label.split(' (')[0]}", f"mn:edit:{robot['id']}:{f}", "primary")] for f, label in {**ROBOT_FIELDS, "multiplier": "Auto taps per second" if kind == "auto" else "Coin per tap"}.items()]
        rows += [[("Disable" if robot["enabled"] else "Enable", f"mn:onoff:{robot['id']}", "success")],
                 [("Remove", f"mn:remove:{robot['id']}", "danger")], [("Back", listing, "primary")]]
        text = (f"<b>{html.escape(robot['name'])}</b>\n{robot['multiplier']:g} {unit}\nPrice: ${robot['price']:g}\n"
                f"Days: {robot['days'] or 'Lifetime'}\nStatus: {'ON' if robot['enabled'] else 'OFF'}")
    else:
        rows = [[(f"{r['name']} · {r['multiplier']:g} {unit} · ${r['price']:g}", f"mn:robot:{r['id']}",
                  "success" if r["enabled"] else "danger")] for r in robots]
        rows += [[("Add Robot" if kind == "auto" else "Add Booster", f"mn:add:{kind}", "success")], [("Back", "mn:home", "primary")]]
        text = "<b>ROBOT PLANS</b>" if kind == "auto" else "<b>BOOSTER PLANS</b>"
    await q.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=kb(*rows))


def robot_value(field: str, raw: str):
    """Validated robot value, or None."""
    raw = raw.strip()
    if field == "name":
        return raw if 0 < len(raw) <= 30 else None
    value = parse_number(raw)
    if value is None or (field == "multiplier" and not 0.00001 <= value <= 1000) or (field == "price" and value <= 0):
        return None
    if field == "days":
        return int(value) if value == int(value) and value <= 3650 else None
    return value


async def mining_text(update, context, flow: str):
    uid, msg, data = update.effective_user.id, (update.message.text or "").strip(), context.user_data
    if not is_admin(uid):
        data.clear()
        return
    back = kb([("Mining Management", "mn:home", "success"), ("Robot Plans", "mn:robots", "primary")])
    if flow == "mn_notice":
        if not msg or len(msg) > 500:
            await say(context.bot, uid, "১ থেকে ৫০০ অক্ষরের মধ্যে লিখুন।")
            return
        set_setting("mining_notice", msg)
    elif flow == "mn_set":
        key, value = data["mn_key"], parse_number(msg)
        if value is None or (key == "mining_coin_rate" and value <= 0):
            await say(context.bot, uid, "সঠিক সংখ্যা পাঠান।")
            return
        settle_miners()
        set_setting(key, f"{value:.10g}")
    elif flow == "mn_add":
        parts = msg.split("|")
        values = [robot_value(f, p) for f, p in zip(ROBOT_FIELDS, parts)]
        if len(parts) != 4 or any(v is None for v in values):
            await say(context.bot, uid, "Format: <code>Name | Coin per tap | Price$ | Days</code>")
            return
        with db() as c:
            c.execute("INSERT INTO robots(name,multiplier,price,days,kind) VALUES(?,?,?,?,?)",
                      (*values, "auto" if data.get("mn_kind") == "auto" else "booster"))
    else:
        field = data["mn_field"]
        value = robot_value(field, msg)
        if value is None:
            await say(context.bot, uid, f"Valid {ROBOT_FIELDS[field]} পাঠান।")
            return
        with db() as c:  # field is one of ROBOT_FIELDS
            c.execute(f"UPDATE robots SET {field}=? WHERE id=?", (value, data["mn_id"]))
    data.clear()
    await say(context.bot, uid, f"{pe('check')} Saved.", back)


async def error_handler(update, context):
    log.exception("Unhandled error", exc_info=context.error)


def main():
    if not TOKEN:
        raise SystemExit("BOT_TOKEN environment variable is missing.")
    init_db()
    app = Application.builder().bot(PremiumBot(TOKEN)).post_init(on_startup).post_stop(on_stop).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("lang", language_command))
    app.add_handler(CommandHandler(
        ["admin", "admin_add", "admin_remove", "user", "activity_add", "activity_remove", "force_add", "force_toggle", "reply", "close", "method_add", "setemoji", "emojipack", "emojis"],
        commands,
    ))
    app.add_handler(CallbackQueryHandler(callbacks))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, text_handler))
    app.add_error_handler(error_handler)
    log.info("Bot starting; database=%s", DB_PATH)
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
