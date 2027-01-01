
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
from telegram.ext import Application, TypeHandler

# ==========================================
# CONFIGURATION
# ==========================================

TOKEN = os.getenv("BOT_TOKEN")
CAPTAIN_ID = int(os.getenv("CAPTAIN_ID", "0"))

TZ = ZoneInfo("Asia/Kolkata")
COOLDOWN = 600
REPORT_TIMEOUT = 900

STATE_FILE = "secretary_state.json"
CONTACTS_FILE = "business_contacts.json"

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)


def now():
    return datetime.now(TZ)


def stamp(value=None):
    return (value or now()).strftime("%d %b %Y, %I:%M:%S %p")


def load_json(filename, default):
    try:
        with open(filename, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, type(default)):
                return data
    except (OSError, ValueError):
        pass
    return default


def save_json(filename, data):
    try:
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError:
        log.exception("Could not save %s", filename)


# ==========================================
# STATE
# ==========================================

STATE = load_json(STATE_FILE, {
    "online": False,
    "offline_since": None,
    "online_since": None,
    "notifications": True,
    "business_connection_id": None
})

HISTORY = defaultdict(list)
LAST_REPLY = {}
PENDING_REPORTS = {}
REPORTS = []

BUSINESS_CHATS = load_json(CONTACTS_FILE, {})
PENDING_BROADCAST = {}


def save_state():
    save_json(STATE_FILE, STATE)


def save_contacts():
    save_json(CONTACTS_FILE, BUSINESS_CHATS)


# ==========================================
# HISTORY AND NOTIFICATIONS
# ==========================================

def add_history(user, chat_id, content, when):
    HISTORY[user.id].append({
        "name": user.full_name,
        "username": user.username,
        "id": user.id,
        "chat_id": chat_id,
        "text": content,
        "time": when
    })

    HISTORY[user.id] = HISTORY[user.id][-100:]


async def notify(context, text):
    if not STATE["notifications"]:
        return

    try:
        await context.bot.send_message(
            chat_id=CAPTAIN_ID,
            text=text
        )
    except Exception:
        log.exception("Notification failed")


async def visitor_keyboard(context):
    info = await context.bot.get_me()

    return InlineKeyboardMarkup([[
        InlineKeyboardButton(
            "🚩 Report to Bot",
            url=f"https://t.me/{info.username}?start=report"
        )
    ]])


# ==========================================
# DASHBOARD
# ==========================================

def dashboard_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🌙 Offline",
                callback_data="offline"
            ),
            InlineKeyboardButton(
                "🟢 Online",
                callback_data="online"
            )
        ],
        [
            InlineKeyboardButton(
                "⚙️ Automation",
                callback_data="automation"
            )
        ],
        [
            InlineKeyboardButton(
                "📢 Business Messages",
                callback_data="broadcast"
            )
        ],
        [
            InlineKeyboardButton(
                "🔔 Notifications: " +
                ("ON" if STATE["notifications"] else "OFF"),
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
                "🚩 Reports",
                callback_data="reports"
            )
        ],
        [
            InlineKeyboardButton("ℹ️ About", callback_data="about"),
            InlineKeyboardButton("⚙️ How it works", callback_data="how")
        ]
    ])


def dashboard_text():
    return (
        "⚓ CAPTAIN'S SECRETARY\n\n"
        f"Status: {'🟢 ONLINE' if STATE['online'] else '🌙 OFFLINE'}\n"
        f"Notifications: {'ON 🔔' if STATE['notifications'] else 'OFF 🔕'}\n"
        f"Offline since: {STATE['offline_since'] or 'Not set'}\n"
        f"Online since: {STATE['online_since'] or 'Not set'}\n"
        f"Chats stored this run: {len(HISTORY)}\n"
        f"Saved Business conversations: {len(BUSINESS_CHATS)}\n\n"
        "Choose an option below."
    )


async def show_dashboard(update, context):
    user = update.effective_user

    if not user or user.id != CAPTAIN_ID:
        await update.effective_message.reply_text(
            "⛔ This dashboard is private to the captain."
        )
        return

    await update.effective_message.reply_text(
        dashboard_text(),
        reply_markup=dashboard_keyboard()
    )


# ==========================================
# BUSINESS CONNECTION
# ==========================================

async def handle_business_connection(update):
    connection = update.business_connection

    if not connection or connection.user.id != CAPTAIN_ID:
        return

    connection_id = (
        connection.id if connection.is_enabled else None
    )

    STATE["business_connection_id"] = connection_id
    save_state()

    # Refresh saved contacts when the connection changes.
    for contact in BUSINESS_CHATS.values():
        if connection_id:
            contact["business_connection_id"] = connection_id

    save_contacts()

    log.info(
        "Business connection update: enabled=%s",
        connection.is_enabled
    )


async def handle_business(update, context):
    message = update.business_message

    if not message or message.chat.type != "private":
        return

    user = message.from_user

    if not user or user.is_bot or user.id == CAPTAIN_ID:
        return

    connection_id = message.business_connection_id

    if not connection_id:
        log.warning("Business message has no connection ID.")
        return

    # Save the contact and its actual connection ID.
    BUSINESS_CHATS[str(user.id)] = {
        "user_id": user.id,
        "chat_id": message.chat_id,
        "name": user.full_name,
        "username": user.username,
        "business_connection_id": connection_id
    }

    save_contacts()

    STATE["business_connection_id"] = connection_id
    save_state()

    received = stamp(message.date.astimezone(TZ))

    content = (
        message.text
        or message.caption
        or "[Media or other message]"
    )

    add_history(
        user,
        message.chat_id,
        content,
        received
    )

    await notify(
        context,
        "🔔 SECRETARY ALERT\n\n"
        f"Sender: {user.full_name}\n"
        f"Username: @{user.username or 'Unavailable'}\n"
        f"Telegram ID: {user.id}\n"
        f"Time: {received}\n\n"
        f"Message:\n{content}"
    )

    if STATE["online"]:
        return

    previous = LAST_REPLY.get(user.id)

    if previous and (
        now() - previous
    ).total_seconds() < COOLDOWN:
        return

    reply = (
        "👋 Hello! My captain is currently offline.\n\n"
        "🌙 Your message has been received by the secretary.\n\n"
        f"Offline since: {STATE['offline_since'] or 'Not set'}\n"
        f"Message received: {received}\n\n"
        "⚓ Your message is waiting for the captain's attention.\n\n"
        "You can leave a private report using the button below.\n\n"
        "Thank you for your patience! 🏴‍☠️"
    )

    try:
        keyboard = await visitor_keyboard(context)

        await context.bot.send_message(
            chat_id=message.chat_id,
            text=reply,
            reply_markup=keyboard,
            business_connection_id=connection_id
        )

        LAST_REPLY[user.id] = now()

    except Exception:
        log.exception("Business auto-reply failed")


# ==========================================
# BUSINESS MESSAGE PANEL
# ==========================================

def broadcast_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "➕ Add User",
                callback_data="add_user"
            )
        ],
        [
            InlineKeyboardButton(
                "👥 View Added Users",
                callback_data="view_users"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel_broadcast"
            )
        ]
    ])


async def show_broadcast_panel(message):
    PENDING_BROADCAST.pop(CAPTAIN_ID, None)

    await message.reply_text(
        "📢 BUSINESS MESSAGE PANEL\n\n"
        "➕ Add User — find a saved Business conversation.\n"
        "👥 View Added Users — view saved conversations.\n\n"
        "Messages are sent through your connected personal "
        "Telegram Business account, not from the bot.\n\n"
        "Telegram must make the conversation available "
        "to your Business connection.",
        reply_markup=broadcast_keyboard()
    )


async def begin_add_user(message):
    PENDING_BROADCAST[CAPTAIN_ID] = {
        "stage": "target"
    }

    await message.reply_text(
        "➕ ADD USER\n\n"
        "Enter the Telegram ID or @username of a person "
        "in your saved Business conversations.\n\n"
        "Send /cancel to stop."
    )


def find_business_contact(raw):
    raw = raw.strip()

    if raw.startswith("@"):
        username = raw[1:].casefold()

        for contact in BUSINESS_CHATS.values():
            saved_username = contact.get("username")

            if (
                saved_username
                and saved_username.casefold() == username
            ):
                return contact

        return None

    if raw.isdigit():
        return BUSINESS_CHATS.get(str(int(raw)))

    return None


async def show_business_users(message):
    if not BUSINESS_CHATS:
        await message.reply_text(
            "👥 No saved Business conversations yet.\n\n"
            "A conversation is saved after a person sends "
            "a message to your connected personal account."
        )
        return

    buttons = []

    for key, contact in list(BUSINESS_CHATS.items())[-40:]:
        name = contact.get("name") or "Unknown user"
        username = contact.get("username")

        label = name[:30]

        if username:
            label += f" (@{username})"

        buttons.append([
            InlineKeyboardButton(
                label[:60],
                callback_data=f"select_user:{key}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            "⬅️ Back",
            callback_data="broadcast"
        )
    ])

    await message.reply_text(
        "👥 SAVED BUSINESS CONVERSATIONS\n\n"
        "Select a recipient:",
        reply_markup=InlineKeyboardMarkup(buttons)
    )


async def select_broadcast_user(message, contact):
    PENDING_BROADCAST[CAPTAIN_ID] = {
        "stage": "content",
        "target": str(contact["user_id"])
    }

    await message.reply_text(
        "📨 RECIPIENT SELECTED\n\n"
        f"Name: {contact.get('name', 'Unknown')}\n"
        f"Username: @{contact.get('username') or 'Unavailable'}\n"
        f"Telegram ID: {contact['user_id']}\n\n"
        "Now send the content you want to deliver.\n\n"
        "Supported content:\n"
        "• Text\n"
        "• Photo\n"
        "• Video\n"
        "• Audio\n"
        "• Voice message\n"
        "• Sticker\n"
        "• Document\n\n"
        "It will be sent once through your connected "
        "Business account.\n\n"
        "Send /cancel to stop."
    )


async def handle_broadcast_input(update, context):
    message = update.effective_message
    user = update.effective_user

    if not user or user.id != CAPTAIN_ID:
        return False

    session = PENDING_BROADCAST.get(CAPTAIN_ID)

    if not session:
        return False

    command = (
        (message.text or "").split(maxsplit=1)[0].lower()
        if message.text else ""
    )

    if command == "/cancel":
        PENDING_BROADCAST.pop(CAPTAIN_ID, None)

        await message.reply_text(
            "❌ Message setup cancelled."
        )
        return True

    # --------------------------------------
    # Recipient entry
    # --------------------------------------

    if session["stage"] == "target":
        contact = find_business_contact(message.text or "")

        if not contact:
            await message.reply_text(
                "⚠️ This username or ID was not found "
                "in saved Business conversations.\n\n"
                "Telegram does not let the bot open a new "
                "private conversation using only a username "
                "or ID.\n\n"
                "Try a saved username or Telegram ID."
            )
            return True

        await select_broadcast_user(message, contact)
        return True

    # --------------------------------------
    # Message delivery
    # --------------------------------------

    if session["stage"] == "content":
        target_id = session.get("target")
        contact = BUSINESS_CHATS.get(str(target_id))

        if not contact:
            PENDING_BROADCAST.pop(CAPTAIN_ID, None)

            await message.reply_text(
                "⚠️ Recipient is no longer saved. "
                "Please select the user again."
            )
            return True

        connection_id = contact.get("business_connection_id")

        if not connection_id:
            PENDING_BROADCAST.pop(CAPTAIN_ID, None)

            await message.reply_text(
                "⚠️ No Business connection ID is saved "
                "for this recipient.\n\n"
                "Wait for a new Business message from them, "
                "then select them again."
            )
            return True

        try:
            await context.bot.copy_message(
                chat_id=contact["chat_id"],
                from_chat_id=message.chat_id,
                message_id=message.message_id,
                business_connection_id=connection_id
            )

            await message.reply_text(
                "✅ Telegram accepted the message.\n\n"
                "Sent through your connected Business account.\n"
                f"Recipient: {contact.get('name', 'Unknown')}\n"
                f"ID: {contact['user_id']}"
            )

        except Exception as e:
            log.exception("Business message delivery failed")

            error_type = type(e).__name__
            error_text = str(e) or "No additional error details."

            await message.reply_text(
                "⚠️ BUSINESS DELIVERY ERROR\n\n"
                f"Error type: {error_type}\n\n"
                f"Telegram response:\n{error_text[:1800]}\n\n"
                "This is the actual error returned by the "
                "Python library or Telegram API."
            )

        PENDING_BROADCAST.pop(CAPTAIN_ID, None)
        return True

    return False


# ==========================================
# REPORTS
# ==========================================

async def start_report(update, context):
    user = update.effective_user

    PENDING_REPORTS[user.id] = {
        "started": now()
    }

    await update.effective_message.reply_text(
        "📝 Please type your report below.\n\n"
        "Your report will be sent privately to the captain.\n"
        "You have 15 minutes.\n\n"
        "Send /cancel to cancel."
    )


async def receive_report(update, context):
    user = update.effective_user
    message = update.effective_message

    pending = PENDING_REPORTS.get(user.id)

    if not pending:
        return False

    command = (
        message.text.split(maxsplit=1)[0].lower()
        if message.text else ""
    )

    if command == "/cancel":
        PENDING_REPORTS.pop(user.id, None)

        await message.reply_text(
            "❌ Report cancelled."
        )
        return True

    if (
        now() - pending["started"]
    ).total_seconds() > REPORT_TIMEOUT:
        PENDING_REPORTS.pop(user.id, None)

        await message.reply_text(
            "⌛ Report session expired. Tap Report to Bot again."
        )
        return True

    content = message.text or message.caption or ""

    if not content:
        await message.reply_text(
            "Please send your report as text."
        )
        return True

    report = (
        "🚩 NEW REPORT\n\n"
        f"Sender: {user.full_name}\n"
        f"Username: @{user.username or 'Unavailable'}\n"
        f"Telegram ID: {user.id}\n"
        f"Time: {stamp()}\n\n"
        f"{content}"
    )

    try:
        await context.bot.send_message(
            chat_id=CAPTAIN_ID,
            text=report
        )

        REPORTS.append(report)

        await message.reply_text(
            "✅ Your report has been sent to the captain."
        )

    except Exception:
        log.exception("Report delivery failed")

        await message.reply_text(
            "⚠️ Report delivery failed. Please try again later."
        )

    PENDING_REPORTS.pop(user.id, None)
    return True


# ==========================================
# CALLBACKS
# ==========================================

async def handle_callback(update, context):
    query = update.callback_query
    user = query.from_user
    action = query.data

    if user.id != CAPTAIN_ID:
        await query.answer(
            "Captain only.",
            show_alert=True
        )
        return

    await query.answer()

    if action == "offline":
        STATE["online"] = False
        STATE["offline_since"] = stamp()
        save_state()

    elif action == "online":
        STATE["online"] = True
        STATE["online_since"] = stamp()
        save_state()

    elif action == "notifications":
        STATE["notifications"] = not STATE["notifications"]
        save_state()

    elif action == "broadcast":
        await show_broadcast_panel(query.message)
        return

    elif action == "add_user":
        await begin_add_user(query.message)
        return

    elif action == "view_users":
        await show_business_users(query.message)
        return

    elif action == "cancel_broadcast":
        PENDING_BROADCAST.pop(CAPTAIN_ID, None)

        await query.message.reply_text(
            "❌ Message setup cancelled."
        )
        return

    elif action.startswith("select_user:"):
        key = action.split(":", 1)[1]
        contact = BUSINESS_CHATS.get(key)

        if not contact:
            await query.message.reply_text(
                "⚠️ Saved conversation unavailable."
            )
            return

        await select_broadcast_user(
            query.message,
            contact
        )
        return

    elif action == "automation":
        await query.message.reply_text(
            "⚙️ AUTOMATION\n\n"
            "Online: automatic replies are disabled.\n"
            "Offline: automatic replies are enabled.\n\n"
            "Use the Online and Offline buttons on the dashboard."
        )
        return

    elif action == "history":
        if not HISTORY:
            await query.message.reply_text(
                "No temporary chat history."
            )
            return

        buttons = []

        for uid, items in list(HISTORY.items())[-20:]:
            buttons.append([
                InlineKeyboardButton(
                    f"{items[-1]['name']} ({uid})",
                    callback_data=f"chat:{uid}"
                )
            ])

        await query.message.reply_text(
            "📨 Select a conversation:",
            reply_markup=InlineKeyboardMarkup(buttons)
        )
        return

    elif action.startswith("chat:"):
        try:
            uid = int(action.split(":")[1])
        except ValueError:
            return

        items = HISTORY.get(uid, [])

        if not items:
            await query.message.reply_text(
                "Conversation unavailable."
            )
            return

        lines = [
            "📨 CHAT HISTORY",
            f"Telegram ID: {uid}",
            ""
        ]

        for item in items[-15:]:
            lines.append(
                f"[{item['time']}] {item['name']}: {item['text']}"
            )

        await query.message.reply_text(
            "\n".join(lines)
        )
        return

    elif action == "reports":
        await query.message.reply_text(
            "🚩 REPORTS\n\n"
            + (
                "\n\n".join(REPORTS[-10:])
                if REPORTS else "No reports."
            )
        )
        return

    elif action == "about":
        await query.message.reply_text(
            "Captain's Personal Secretary\n\n"
            "Business automation, notifications, "
            "private reports and controlled messaging."
        )
        return

    elif action == "how":
        await query.message.reply_text(
            "1. Set your account to Offline.\n"
            "2. Business chats receive an automatic reply.\n"
            "3. Notifications are sent privately to the captain.\n"
            "4. Anyone can submit a private report.\n"
            "5. Select a saved Business conversation to send "
            "a message through your connected personal account."
        )
        return

    await query.message.edit_text(
        dashboard_text(),
        reply_markup=dashboard_keyboard()
    )


# ==========================================
# ID COMMAND
# ==========================================

async def show_id(update, context):
    await update.effective_message.reply_text(
        f"Your Telegram ID: {update.effective_user.id}"
    )


# ==========================================
# MAIN ROUTER
# ==========================================

async def route_update(update, context):

    if update.business_connection:
        await handle_business_connection(update)
        return

    if update.callback_query:
        await handle_callback(update, context)
        return

    if update.business_message:
        await handle_business(update, context)
        return

    message = update.message

    if not message:
        return

    user = update.effective_user

    if user and user.is_bot:
        return

    if message.chat.type != "private":
        return

    command = (
        message.text.split(maxsplit=1)[0].split("@")[0].lower()
        if message.text and message.text.startswith("/")
        else ""
    )

    argument = (
        message.text.split(maxsplit=1)[1].strip()
        if message.text and len(message.text.split(maxsplit=1)) > 1
        else ""
    )

    if command == "/start":
        if argument == "report":
            await start_report(update, context)

        elif user and user.id == CAPTAIN_ID:
            await show_dashboard(update, context)

        else:
            await message.reply_text(
                "Welcome! This is Captain's Personal Secretary Bot.\n\n"
                "You can send a private report using the button below.",
                reply_markup=await visitor_keyboard(context)
            )

        return

    if command == "/id":
        await show_id(update, context)
        return

    if await receive_report(update, context):
        return

    if user and user.id == CAPTAIN_ID:

        if command == "/dashboard":
            await show_dashboard(update, context)
            return

        if command == "/broadcast":
            await show_broadcast_panel(message)
            return

        if await handle_broadcast_input(update, context):
            return

        return

    if user and user.id != CAPTAIN_ID:
        if STATE["online"]:
            await message.reply_text(
                "The captain is currently online."
            )
        else:
            await message.reply_text(
                "Hello! My captain is currently offline.\n\n"
                "You can leave a report below.",
                reply_markup=await visitor_keyboard(context)
            )


# ==========================================
# START
# ==========================================

def main():

    if not TOKEN:
        raise ValueError(
            "BOT_TOKEN secret is missing."
        )

    if not CAPTAIN_ID:
        raise ValueError(
            "CAPTAIN_ID secret is missing."
        )

    app = Application.builder().token(TOKEN).build()

    app.add_handler(
        TypeHandler(Update, route_update)
    )

    log.info("Captain's Secretary started.")

    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False
    )


if __name__ == "__main__":
    main()
