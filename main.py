
import os
import json
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import Application, TypeHandler

# ======================================================
# CAPTAIN'S PERSONAL SECRETARY
# ======================================================

TOKEN = os.getenv("BOT_TOKEN", "").strip()
CAPTAIN_ID = int(os.getenv("CAPTAIN_ID", "0"))
CAPTAIN_USERNAME = os.getenv("CAPTAIN_USERNAME", "").strip().lstrip("@")
BOT_USERNAME = os.getenv("BOT_USERNAME", "").strip().lstrip("@")

TZ = ZoneInfo("Asia/Kolkata")
COOLDOWN_SECONDS = 600
REPORT_TIMEOUT_MINUTES = 15
MAX_HISTORY = 500

STATE_FILE = "secretary_state.json"
HISTORY_FILE = "secretary_history.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger(__name__)


# ======================================================
# STORAGE
# ======================================================

def load_json(filename, default):
    try:
        with open(filename, "r", encoding="utf-8") as file:
            data = json.load(file)
        if isinstance(data, type(default)):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return default.copy()


def save_json(filename, data):
    temporary = filename + ".tmp"
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)
    os.replace(temporary, filename)


STATE = load_json(STATE_FILE, {
    "online": True,
    "notifications": True,
    "auto_reply": True,
    "last_offline_time": None,
    "business_connections": {},
})

HISTORY = load_json(HISTORY_FILE, [])
LAST_REPLY = {}
PENDING_REPORTS = {}


def save_state():
    save_json(STATE_FILE, STATE)


def save_history():
    save_json(HISTORY_FILE, HISTORY[-MAX_HISTORY:])


def now():
    return datetime.now(TZ)


def timestamp():
    return now().strftime("%d-%m-%Y %I:%M:%S %p")


def is_captain(user_id):
    return user_id == CAPTAIN_ID


# ======================================================
# DASHBOARD
# ======================================================

def dashboard_keyboard():
    online_label = (
        "🔴 Go Offline" if STATE["online"] else "🟢 Go Online"
    )
    notification_label = (
        "🔔 Notifications ON"
        if STATE["notifications"]
        else "🔕 Notifications OFF"
    )
    auto_label = (
        "⚙️ Auto Reply ON"
        if STATE["auto_reply"]
        else "⚙️ Auto Reply OFF"
    )

    return InlineKeyboardMarkup([
        [InlineKeyboardButton(
            online_label,
            callback_data="toggle_online",
        )],
        [InlineKeyboardButton(
            notification_label,
            callback_data="toggle_notifications",
        )],
        [InlineKeyboardButton(
            auto_label,
            callback_data="toggle_auto",
        )],
        [InlineKeyboardButton(
            "📜 Recent Chat History",
            callback_data="history",
        )],
        [InlineKeyboardButton(
            "🔄 Refresh",
            callback_data="dashboard",
        )],
    ])


def dashboard_text():
    return (
        "👑 CAPTAIN'S PERSONAL SECRETARY\n\n"
        f"🕒 Current time: {timestamp()}\n\n"
        f"Account status: "
        f"{'🟢 ONLINE' if STATE['online'] else '🔴 OFFLINE'}\n"
        f"Automatic reply: "
        f"{'ON' if STATE['auto_reply'] else 'OFF'}\n"
        f"Notifications: "
        f"{'ON' if STATE['notifications'] else 'OFF'}\n"
        f"Messages stored: {len(HISTORY)}\n"
        f"Last offline time: "
        f"{STATE.get('last_offline_time') or 'Not recorded'}\n\n"
        "Choose a control below."
    )


# ======================================================
# CUSTOMER BUTTONS
# ======================================================

def customer_keyboard():
    buttons = []

    if CAPTAIN_USERNAME:
        buttons.append([
            InlineKeyboardButton(
                "💬 Message My Captain",
                url=f"https://t.me/{CAPTAIN_USERNAME}",
            )
        ])

    if BOT_USERNAME:
        buttons.append([
            InlineKeyboardButton(
                "📝 Report to My Captain",
                url=f"https://t.me/{BOT_USERNAME}?start=report",
            )
        ])

    return InlineKeyboardMarkup(buttons) if buttons else None


# ======================================================
# HISTORY
# ======================================================

def record_message(message):
    user = message.from_user

    HISTORY.append({
        "name": user.full_name if user else "Unknown",
        "username": user.username if user else None,
        "user_id": user.id if user else None,
        "chat_id": message.chat.id,
        "text": message.text or message.caption or "[Media message]",
        "time": timestamp(),
    })

    if len(HISTORY) > MAX_HISTORY:
        del HISTORY[:-MAX_HISTORY]

    save_history()


# ======================================================
# REPORT SYSTEM
# ======================================================

async def start_report(message):
    PENDING_REPORTS[message.from_user.id] = (
        now() + timedelta(minutes=REPORT_TIMEOUT_MINUTES)
    )

    await message.reply_text(
        "📝 REPORT TO CAPTAIN\n\n"
        "Send your report in your next message.\n"
        "You have 15 minutes.\n\n"
        "Send /cancel to cancel."
    )


async def receive_report(message, context):
    user = message.from_user
    user_id = user.id

    if user_id not in PENDING_REPORTS:
        return False

    if message.text and message.text.split()[0].split("@")[0] == "/cancel":
        PENDING_REPORTS.pop(user_id, None)
        await message.reply_text("❌ Report cancelled.")
        return True

    expiry = PENDING_REPORTS[user_id]

    if now() > expiry:
        PENDING_REPORTS.pop(user_id, None)
        await message.reply_text(
            "⌛ Report session expired. "
            "Send /start report to begin again."
        )
        return True

    PENDING_REPORTS.pop(user_id, None)

    report_text = message.text or message.caption or "[Media report]"

    try:
        await context.bot.send_message(
            chat_id=CAPTAIN_ID,
            text=(
                "📝 NEW REPORT\n\n"
                f"👤 Name: {user.full_name}\n"
                f"🆔 ID: {user.id}\n"
                f"Username: @{user.username or 'Not available'}\n"
                f"🕒 Time: {timestamp()}\n\n"
                f"📄 Report:\n{report_text[:3000]}"
            ),
        )

        if message.photo:
            await context.bot.send_photo(
                chat_id=CAPTAIN_ID,
                photo=message.photo[-1].file_id,
            )
        elif message.document:
            await context.bot.send_document(
                chat_id=CAPTAIN_ID,
                document=message.document.file_id,
            )
        elif message.video:
            await context.bot.send_video(
                chat_id=CAPTAIN_ID,
                video=message.video.file_id,
            )
        elif message.audio:
            await context.bot.send_audio(
                chat_id=CAPTAIN_ID,
                audio=message.audio.file_id,
            )
        elif message.voice:
            await context.bot.send_voice(
                chat_id=CAPTAIN_ID,
                voice=message.voice.file_id,
            )

        await message.reply_text(
            "✅ Your report has been delivered to the Captain."
        )

    except Exception:
        log.exception("Report delivery failed")
        await message.reply_text(
            "⚠️ Report delivery failed. Please try again later."
        )

    return True


# ======================================================
# BUSINESS CONNECTION
# ======================================================

async def handle_business_connection(update):
    connection = update.business_connection

    STATE.setdefault("business_connections", {})[connection.id] = {
        "enabled": connection.is_enabled,
        "updated": timestamp(),
    }

    save_state()

    log.info(
        "Business connection update: enabled=%s",
        connection.is_enabled,
    )


# ======================================================
# BUSINESS INCOMING MESSAGE
# ======================================================

async def handle_business_message(message, context):
    if message.chat.type != "private":
        return

    user = message.from_user

    if not user or user.id == CAPTAIN_ID:
        return

    connection_id = message.business_connection_id
    chat_id = message.chat.id
    message_time = timestamp()

    record_message(message)

    message_content = (
        message.text or message.caption or "[Media message]"
    )

    # Send private notification to Captain
    if STATE["notifications"]:
        try:
            await context.bot.send_message(
                chat_id=CAPTAIN_ID,
                text=(
                    "📩 NEW BUSINESS MESSAGE\n\n"
                    f"👤 Name: {user.full_name}\n"
                    f"🆔 Telegram ID: {user.id}\n"
                    f"Username: @{user.username or 'Not available'}\n"
                    f"🕒 Time: {message_time}\n\n"
                    f"💬 Message:\n{message_content[:2500]}"
                ),
            )
        except Exception:
            log.exception("Captain notification failed")

    # Online mode: no offline reply
    if STATE["online"]:
        return

    if not STATE["auto_reply"]:
        return

    previous = LAST_REPLY.get(str(chat_id))

    if previous and (now() - previous).total_seconds() < COOLDOWN_SECONDS:
        return

    offline_time = STATE.get("last_offline_time") or message_time

    reply = (
        "🔴 CAPTAIN IS CURRENTLY OFFLINE\n\n"
        "Your message has been received.\n\n"
        f"👤 Sender: {user.full_name}\n"
        f"🆔 Telegram ID: {user.id}\n"
        f"🕒 Your message time: {message_time}\n"
        f"🌙 Captain went offline: {offline_time}\n\n"
        "The Captain will get back to you when available."
    )

    try:
        await context.bot.send_message(
            chat_id=chat_id,
            text=reply,
            reply_markup=customer_keyboard(),
            business_connection_id=connection_id,
        )

        LAST_REPLY[str(chat_id)] = now()

    except Exception:
        log.exception("Business auto-reply failed")


# ======================================================
# DASHBOARD BUTTONS
# ======================================================

async def handle_callback(query, context):
    user_id = query.from_user.id
    data = query.data or ""

    if not is_captain(user_id):
        await query.answer("Captain only.", show_alert=True)
        return

    await query.answer()

    if data == "dashboard":
        await query.edit_message_text(
            dashboard_text(),
            reply_markup=dashboard_keyboard(),
        )
        return

    if data == "toggle_online":
        STATE["online"] = not STATE["online"]

        if not STATE["online"]:
            STATE["last_offline_time"] = timestamp()

        save_state()

        await query.edit_message_text(
            dashboard_text(),
            reply_markup=dashboard_keyboard(),
        )
        return

    if data == "toggle_notifications":
        STATE["notifications"] = not STATE["notifications"]
        save_state()

        await query.edit_message_text(
            dashboard_text(),
            reply_markup=dashboard_keyboard(),
        )
        return

    if data == "toggle_auto":
        STATE["auto_reply"] = not STATE["auto_reply"]
        save_state()

        await query.edit_message_text(
            dashboard_text(),
            reply_markup=dashboard_keyboard(),
        )
        return

    if data == "history":
        recent = HISTORY[-10:]

        if not recent:
            text = "📜 No messages recorded yet."
        else:
            entries = []

            for item in reversed(recent):
                entries.append(
                    f"👤 {item.get('name', 'Unknown')}\n"
                    f"🆔 {item.get('user_id', 'Unknown')}\n"
                    f"🕒 {item.get('time', 'Unknown')}\n"
                    f"💬 {item.get('text', '')[:220]}\n"
                )

            text = "📜 RECENT CHAT HISTORY\n\n" + "\n".join(entries)

        await query.edit_message_text(
            text[:4000],
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ Dashboard",
                        callback_data="dashboard",
                    )
                ]
            ]),
        )


# ======================================================
# NORMAL BOT COMMANDS
# ======================================================

async def handle_normal_message(message, context):
    user = message.from_user

    if not user:
        return

    user_id = user.id
    text = (message.text or "").strip()
    command = text.split()[0].split("@")[0].lower() if text else ""

    if command == "/start":
        args = text.split()[1:]

        if args and args[0].lower() == "report":
            await start_report(message)
        else:
            await message.reply_text(
                "👋 Welcome to the Captain's Personal Secretary.\n\n"
                "Commands:\n"
                "/start report - Submit a report\n"
                "/cancel - Cancel a report\n"
                "/id - Show your Telegram ID\n"
                "/dashboard - Captain dashboard"
            )
        return

    if command == "/cancel":
        PENDING_REPORTS.pop(user_id, None)
        await message.reply_text("❌ Cancelled.")
        return

    if command == "/id":
        await message.reply_text(
            f"🆔 Your Telegram ID: {user_id}"
        )
        return

    if command == "/dashboard":
        if not is_captain(user_id):
            await message.reply_text("⛔ Captain only.")
            return

        await message.reply_text(
            dashboard_text(),
            reply_markup=dashboard_keyboard(),
        )
        return


# ======================================================
# UPDATE ROUTER
# ======================================================

async def route_update(update, context):
    try:
        if update.callback_query:
            await handle_callback(update.callback_query, context)
            return

        if update.business_connection:
            await handle_business_connection(update)
            return

        if update.business_message:
            await handle_business_message(
                update.business_message,
                context,
            )
            return

        message = update.message

        if not message or not message.from_user:
            return

        user_id = message.from_user.id
        text = (message.text or "").strip()
        command = text.split()[0].split("@")[0].lower() if text else ""

        # Process /cancel before report content
        if command == "/cancel" and user_id in PENDING_REPORTS:
            PENDING_REPORTS.pop(user_id, None)
            await message.reply_text("❌ Report cancelled.")
            return

        # Report replies
        if user_id in PENDING_REPORTS:
            if await receive_report(message, context):
                return

        # Commands
        if text.startswith("/"):
            await handle_normal_message(message, context)
            return

    except Exception:
        log.exception("Update processing failed")


# ======================================================
# STARTUP
# ======================================================

def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing from GitHub Secrets.")

    if CAPTAIN_ID == 0:
        raise RuntimeError("CAPTAIN_ID is missing or invalid.")

    application = Application.builder().token(TOKEN).build()

    application.add_handler(
        TypeHandler(Update, route_update)
    )

    log.info("Captain's Personal Secretary starting...")

    application.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False,
    )


if __name__ == "__main__":
    main()
