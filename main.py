import os
import json
import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from collections import defaultdict

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    TypeHandler,
)

# ==========================================
# CAPTAIN'S PERSONAL SECRETARY
# ==========================================

TOKEN = os.getenv("BOT_TOKEN")
CAPTAIN_ID = int(os.getenv("CAPTAIN_ID", "0"))
CAPTAIN_USERNAME = os.getenv("CAPTAIN_USERNAME", "").lstrip("@")

TIMEZONE = ZoneInfo("Asia/Kolkata")
COOLDOWN_SECONDS = 600
REPORT_WAIT_SECONDS = 900
STATE_FILE = "secretary_state.json"

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)


# ==========================================
# SETTINGS
# ==========================================

def load_state():
    try:
        with open(STATE_FILE, "r") as file:
            return json.load(file)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {
            "online": False,
            "offline_since": None,
            "online_since": None,
            "notifications": True,
            "business_connection_id": None,
        }


STATE = load_state()

def save_state():
    with open(STATE_FILE, "w") as file:
        json.dump(STATE, file)


# Temporary data: resets after restart.
CHAT_HISTORY = defaultdict(list)
LAST_REPLY = {}
REPORTS = []

# People currently writing a report.
PENDING_REPORTS = {}


# ==========================================
# TIME
# ==========================================

def current_time():
    return datetime.now(TIMEZONE)


def format_time(value=None):
    value = value or current_time()
    return value.strftime("%d %b %Y, %I:%M:%S %p")


def get_message_time(message):
    return message.date.astimezone(TIMEZONE).strftime(
        "%d %b %Y, %I:%M:%S %p"
    )


# ==========================================
# KEYBOARDS
# ==========================================

def dashboard_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🌙 I'm offline",
                callback_data="offline"
            ),
            InlineKeyboardButton(
                "🟢 I'm online",
                callback_data="online"
            )
        ],
        [
            InlineKeyboardButton(
                "🔔 Notifications: "
                + ("ON" if STATE["notifications"] else "OFF"),
                callback_data="notifications"
            )
        ],
        [
            InlineKeyboardButton(
                "📨 Chat History",
                callback_data="history"
            )
        ],
        [
            InlineKeyboardButton(
                "📋 Dashboard",
                callback_data="dashboard"
            )
        ],
        [
            InlineKeyboardButton(
                "ℹ️ About This Bot",
                callback_data="about"
            ),
            InlineKeyboardButton(
                "⚙️ How It Works",
                callback_data="how"
            )
        ],
        [
            InlineKeyboardButton(
                "🚩 Report Master",
                callback_data="reports"
            )
        ]
    ])


def dashboard_text():
    status = "🟢 ONLINE" if STATE["online"] else "🌙 OFFLINE"

    return (
        "⚙️ SECRETARY DASHBOARD\n\n"
        f"Status: {status}\n"
        f"Notifications: "
        f"{'ON 🔔' if STATE['notifications'] else 'OFF 🔕'}\n"
        f"Waiting chats: {len(CHAT_HISTORY)}\n"
        f"Offline since: {STATE['offline_since'] or 'Not set'}\n"
        f"Online since: {STATE['online_since'] or 'Not set'}\n\n"
        "Choose an action below."
    )


def visitor_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📩 Send a Report to Bot",
                callback_data="send_report"
            )
        ]
    ])


# ==========================================
# PRIVATE NOTIFICATION
# ==========================================

async def notify_captain(context, text):
    if not STATE["notifications"]:
        return

    try:
        await context.bot.send_message(
            chat_id=CAPTAIN_ID,
            text=text
        )
    except Exception:
        logger.exception("Captain notification failed.")


async def send_report_to_captain(context, text):
    # Reports are delivered even if ordinary notifications are OFF.
    try:
        await context.bot.send_message(
            chat_id=CAPTAIN_ID,
            text=text
        )
        return True
    except Exception:
        logger.exception("Report delivery failed.")
        return False


# ==========================================
# MESSAGE STORAGE
# ==========================================

def save_chat_message(user, chat_id, text, received):
    CHAT_HISTORY[user.id].append({
        "name": user.full_name,
        "id": user.id,
        "chat_id": chat_id,
        "text": text,
        "time": received
    })

    CHAT_HISTORY[user.id] = CHAT_HISTORY[user.id][-100:]


# ==========================================
# BUSINESS PRIVATE MESSAGES
# ==========================================

async def handle_business_message(update, context):
    message = update.business_message

    if not message:
        return

    if message.chat.type != "private":
        return

    user = message.from_user

    if not user or user.is_bot or user.id == CAPTAIN_ID:
        return

    connection_id = message.business_connection_id

    if not connection_id:
        return

    received = get_message_time(message)

    content = (
        message.text
        or message.caption
        or "[Media or other message]"
    )

    save_chat_message(
        user,
        message.chat_id,
        content,
        received
    )

    # ======================================
    # CHECK WHETHER THIS IS A REPORT
    # ======================================

    pending = PENDING_REPORTS.get(user.id)

    if pending:
        elapsed = (
            current_time() - pending["started"]
        ).total_seconds()

        if elapsed <= REPORT_WAIT_SECONDS:
            PENDING_REPORTS.pop(user.id, None)

            report = (
                "📩 NEW REPORT RECEIVED\n\n"
                f"👤 Sender: {user.full_name}\n"
                f"🆔 Telegram ID: {user.id}\n"
                f"🕒 Report time: {received}\n\n"
                f"📝 Report:\n{content}"
            )

            REPORTS.append(report)

            delivered = await send_report_to_captain(
                context,
                report
            )

            confirmation = (
                "✅ Your report has been sent successfully."
                if delivered
                else "⚠️ Your report could not be delivered. "
                     "Please try again later."
            )

            try:
                await context.bot.send_message(
                    chat_id=message.chat_id,
                    text=confirmation,
                    business_connection_id=connection_id
                )
            except Exception:
                logger.exception("Report confirmation failed.")

            return

        else:
            PENDING_REPORTS.pop(user.id, None)

    # ======================================
    # NORMAL MESSAGE NOTIFICATION
    # ======================================

    notification = (
        "🔔 SECRETARY ALERT\n\n"
        f"👤 Sender: {user.full_name}\n"
        f"🆔 Telegram ID: {user.id}\n"
        f"🕒 Message time: {received}\n"
        f"🌙 Captain offline since: "
        f"{STATE['offline_since'] or 'Not set'}\n\n"
        f"💬 Message:\n{content}"
    )

    await notify_captain(context, notification)

    if STATE["online"]:
        return

    now = current_time()
    previous = LAST_REPLY.get(user.id)

    if previous:
        elapsed = (now - previous).total_seconds()

        if elapsed < COOLDOWN_SECONDS:
            return

    LAST_REPLY[user.id] = now

    reply = (
        "Hello! My captain is currently offline. "
        "You can wait or message him later.\n\n"
        f"🌙 Captain went offline: "
        f"{STATE['offline_since'] or 'Not set'}\n"
        f"🕒 Your message received: {received}\n"
        f"🆔 Your Telegram ID: {user.id}\n\n"
        "Please choose an option below."
    )

    try:
        await context.bot.send_message(
            chat_id=message.chat_id,
            text=reply,
            reply_markup=visitor_keyboard(),
            business_connection_id=connection_id
        )
    except Exception:
        logger.exception("Business auto-reply failed.")


# ==========================================
# GROUP MENTION DETECTION
# ==========================================

def captain_was_mentioned(message):
    if not message:
        return False

    if (
        message.reply_to_message
        and message.reply_to_message.from_user
        and message.reply_to_message.from_user.id == CAPTAIN_ID
    ):
        return True

    text = message.text or message.caption or ""
    entities = message.entities or message.caption_entities or []

    for entity in entities:
        if entity.type == "text_mention":
            if entity.user and entity.user.id == CAPTAIN_ID:
                return True

        elif entity.type == "mention" and CAPTAIN_USERNAME:
            mentioned = text[
                entity.offset:entity.offset + entity.length
            ].lower()

            if mentioned == "@" + CAPTAIN_USERNAME.lower():
                return True

    return False


async def handle_group_message(update, context):
    message = update.message

    if not message or message.chat.type not in (
        "group", "supergroup"
    ):
        return

    user = message.from_user

    if not user or user.is_bot or user.id == CAPTAIN_ID:
        return

    if not captain_was_mentioned(message):
        return

    received = get_message_time(message)

    content = (
        message.text
        or message.caption
        or "[Media or other message]"
    )

    save_chat_message(
        user,
        message.chat_id,
        content,
        received
    )

    notification = (
        "📢 CAPTAIN MENTIONED IN A GROUP\n\n"
        f"👤 Sender: {user.full_name}\n"
        f"🆔 Sender ID: {user.id}\n"
        f"👥 Group: {message.chat.title}\n"
        f"🕒 Time: {received}\n\n"
        f"💬 Message:\n{content}"
    )

    await notify_captain(context, notification)

    if STATE["online"]:
        return

    now = current_time()
    previous = LAST_REPLY.get(user.id)

    if previous:
        if (now - previous).total_seconds() < COOLDOWN_SECONDS:
            return

    LAST_REPLY[user.id] = now

    # This response is sent by the bot account.
    await message.reply_text(
        "🌙 My master is currently offline. "
        "Please message him later.",
        do_quote=True
    )


# ==========================================
# BUSINESS CONNECTION
# ==========================================

async def handle_connection(update):
    connection = update.business_connection

    if not connection:
        return

    if connection.user.id != CAPTAIN_ID:
        return

    if connection.is_enabled:
        STATE["business_connection_id"] = connection.id
        logger.info("Business connection enabled.")
    else:
        STATE["business_connection_id"] = None
        logger.info("Business connection disabled.")

    save_state()


# ==========================================
# DASHBOARD
# ==========================================

async def show_dashboard(update, context):
    user = update.effective_user

    if not user or user.id != CAPTAIN_ID:
        await update.effective_message.reply_text(
            "This is Captain's private control panel."
        )
        return

    await update.effective_message.reply_text(
        dashboard_text(),
        reply_markup=dashboard_keyboard()
    )


async def show_id(update, context):
    await update.effective_message.reply_text(
        f"Your Telegram ID: {update.effective_user.id}"
    )


# ==========================================
# BUTTON HANDLER
# ==========================================

async def handle_buttons(update, context):
    query = update.callback_query
    user = query.from_user
    action = query.data

    # ======================================
    # VISITOR REPORT BUTTON
    # ======================================

    if action == "send_report":
        visitor_message = query.message

        connection_id = getattr(
            visitor_message,
            "business_connection_id",
            None
        )

        if not connection_id:
            await query.answer(
                "Unable to start a report. Please try again.",
                show_alert=True
            )
            return

        PENDING_REPORTS[user.id] = {
            "started": current_time(),
            "chat_id": visitor_message.chat_id,
            "connection_id": connection_id,
        }

        await query.answer()

        try:
            await context.bot.send_message(
                chat_id=visitor_message.chat_id,
                text=(
                    "📝 Please type your report below.\n\n"
                    "Your report will be sent privately to "
                    "the captain.\n\n"
                    "You have 15 minutes to submit it."
                ),
                business_connection_id=connection_id
            )
        except Exception:
            PENDING_REPORTS.pop(user.id, None)
            logger.exception("Report prompt failed.")

        return

    # ======================================
    # CAPTAIN-ONLY BUTTONS
    # ======================================

    if user.id != CAPTAIN_ID:
        await query.answer(
            "This control panel belongs to the captain.",
            show_alert=True
        )
        return

    await query.answer()

    if action == "offline":
        STATE["online"] = False
        STATE["offline_since"] = format_time()
        save_state()

    elif action == "online":
        STATE["online"] = True
        STATE["online_since"] = format_time()
        save_state()

    elif action == "notifications":
        STATE["notifications"] = not STATE["notifications"]
        save_state()

    elif action == "dashboard":
        pass

    elif action == "history":
        if not CHAT_HISTORY:
            await query.message.reply_text(
                "📨 No temporary chat history available."
            )
            return

        keyboard = []

        for sender_id, messages in list(CHAT_HISTORY.items())[-20:]:
            name = messages[-1]["name"]

            keyboard.append([
                InlineKeyboardButton(
                    f"👤 {name} ({sender_id})",
                    callback_data=f"chat:{sender_id}"
                )
            ])

        await query.message.reply_text(
            "📨 CHAT HISTORY\n\nSelect a conversation:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    elif action.startswith("chat:"):
        try:
            sender_id = int(action.split(":")[1])
        except ValueError:
            return

        messages = CHAT_HISTORY.get(sender_id, [])

        if not messages:
            await query.message.reply_text(
                "This temporary conversation is unavailable."
            )
            return

        lines = [
            "📨 CONVERSATION HISTORY",
            f"Telegram ID: {sender_id}",
            ""
        ]

        for item in messages[-15:]:
            lines.append(
                f"[{item['time']}] {item['name']}: {item['text']}"
            )

        await query.message.reply_text(
            "\n".join(lines)
        )
        return

    elif action == "reports":
        if not REPORTS:
            await query.message.reply_text("🚩 No reports yet.")
        else:
            await query.message.reply_text(
                "🚩 REPORT MASTER\n\n"
                + "\n\n".join(REPORTS[-10:])
            )
        return

    elif action == "about":
        await query.message.reply_text(
            "🤖 CAPTAIN'S PERSONAL SECRETARY\n\n"
            "Personal Telegram Business assistant with "
            "manual availability, automatic replies, "
            "group mention responses and temporary history."
        )
        return

    elif action == "how":
        await query.message.reply_text(
            "⚙️ HOW IT WORKS\n\n"
            "1. Use the OFFLINE button.\n"
            "2. Private incoming messages receive an automatic reply.\n"
            "3. The captain receives private notifications.\n"
            "4. Group mentions receive an offline response from the bot.\n"
            "5. Repeated replies are limited to once per 10 minutes "
            "per sender.\n"
            "6. Visitors can submit reports using Send a Report to Bot.\n"
            "7. History clears when the program restarts."
        )
        return

    await query.message.edit_text(
        dashboard_text(),
        reply_markup=dashboard_keyboard()
    )


# ==========================================
# ROUTER
# ==========================================

async def route_update(update, context):
    if update.business_connection:
        await handle_connection(update)
        return

    if update.callback_query:
        await handle_buttons(update, context)
        return

    if update.message:
        if update.message.chat.type == "private":
            if update.message.text == "/start":
                await show_dashboard(update, context)

            elif update.message.text == "/id":
                await show_id(update, context)

        elif update.message.chat.type in ("group", "supergroup"):
            await handle_group_message(update, context)

        return

    if update.business_message:
        await handle_business_message(update, context)


# ==========================================
# START
# ==========================================

def main():
    if not TOKEN:
        raise ValueError("BOT_TOKEN secret is missing.")

    if not CAPTAIN_ID:
        raise ValueError("CAPTAIN_ID secret is missing.")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(
        TypeHandler(Update, route_update)
    )

    logger.info("Captain's Personal Secretary started.")

    app.run_polling(
        allowed_updates=Update.ALL_TYPES
    )


if __name__ == "__main__":
    main()
