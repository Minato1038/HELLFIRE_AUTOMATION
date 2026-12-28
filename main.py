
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
from telegram.constants import ChatMemberStatus

# ==========================================
# CONFIGURATION
# ==========================================

TOKEN = os.getenv("BOT_TOKEN")
CAPTAIN_ID = int(os.getenv("CAPTAIN_ID", "0"))

TZ = ZoneInfo("Asia/Kolkata")
COOLDOWN = 600
REPORT_TIMEOUT = 900

STATE_FILE = "secretary_state.json"
GROUP_FILE = "group_settings.json"

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)


def now():
    return datetime.now(TZ)


def stamp(value=None):
    return (value or now()).strftime("%d %b %Y, %I:%M:%S %p")


# ==========================================
# SECRETARY STATE
# ==========================================

def load_state():
    default = {
        "online": False,
        "offline_since": None,
        "online_since": None,
        "notifications": True,
        "business_connection_id": None
    }

    try:
        with open(STATE_FILE, "r") as f:
            default.update(json.load(f))
    except (OSError, ValueError):
        pass

    return default


STATE = load_state()
HISTORY = defaultdict(list)
LAST_REPLY = {}
PENDING_REPORTS = {}
REPORTS = []


def save_state():
    try:
        with open(STATE_FILE, "w") as f:
            json.dump(STATE, f)
    except OSError:
        log.exception("Could not save secretary state")


# ==========================================
# GROUP SETTINGS
# ==========================================

def load_groups():
    try:
        with open(GROUP_FILE, "r") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


GROUPS = load_groups()


def save_groups():
    try:
        with open(GROUP_FILE, "w") as f:
            json.dump(GROUPS, f, indent=2)
    except OSError:
        log.exception("Could not save group settings")


def group_config(chat_id):
    key = str(chat_id)

    if key not in GROUPS:
        GROUPS[key] = {
            "welcome_enabled": True,
            "left_enabled": True,
            "welcome_text": (
                "👋 Welcome {name} to {chat}!\n"
                "Please follow the group rules."
            ),
            "left_text": "👋 {name} has left the group.",
            "filters": {},
            "auto_approve": True
        }
        save_groups()

    return GROUPS[key]


# ==========================================
# GENERAL HELPERS
# ==========================================

def add_history(user, chat_id, text, when):
    HISTORY[user.id].append({
        "name": user.full_name,
        "username": user.username,
        "id": user.id,
        "chat_id": chat_id,
        "text": text,
        "time": when
    })
    HISTORY[user.id] = HISTORY[user.id][-100:]


async def notify(context, text):
    if not STATE["notifications"]:
        return

    try:
        await context.bot.send_message(CAPTAIN_ID, text)
    except Exception:
        log.exception("Captain notification failed")


async def send_report(context, text):
    try:
        await context.bot.send_message(CAPTAIN_ID, text)
        return True
    except Exception:
        log.exception("Report delivery failed")
        return False


async def visitor_keyboard(context):
    info = await context.bot.get_me()

    return InlineKeyboardMarkup([[
        InlineKeyboardButton(
            "🚩 Report to Bot",
            url=f"https://t.me/{info.username}?start=report"
        )
    ]])


async def is_group_admin(update, context):
    user = update.effective_user
    chat = update.effective_chat

    if not user or not chat:
        return False

    if user.id == CAPTAIN_ID:
        return True

    try:
        member = await context.bot.get_chat_member(
            chat.id,
            user.id
        )
        return member.status in (
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.OWNER
        )
    except Exception:
        log.exception("Could not check group admin")
        return False


async def admin_required(update, context):
    if await is_group_admin(update, context):
        return True

    await update.effective_message.reply_text(
        "⛔ Only group administrators can use this command."
    )
    return False


def command_parts(message):
    text = message.text or ""

    if not text.startswith("/"):
        return "", ""

    parts = text.split(maxsplit=1)
    command = parts[0].split("@")[0].lower()
    argument = parts[1].strip() if len(parts) > 1 else ""

    return command, argument


# ==========================================
# SECRETARY DASHBOARD
# ==========================================

def dashboard_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🌙 Offline", callback_data="offline"),
            InlineKeyboardButton("🟢 Online", callback_data="online")
        ],
        [
            InlineKeyboardButton(
                "🔔 Notifications: " +
                ("ON" if STATE["notifications"] else "OFF"),
                callback_data="notifications"
            )
        ],
        [InlineKeyboardButton("📨 Chat History", callback_data="history")],
        [InlineKeyboardButton("📋 Dashboard", callback_data="dashboard")],
        [
            InlineKeyboardButton("ℹ️ About", callback_data="about"),
            InlineKeyboardButton("⚙️ How it works", callback_data="how")
        ],
        [InlineKeyboardButton("🚩 Reports", callback_data="reports")]
    ])


def dashboard_text():
    return (
        "⚙️ CAPTAIN'S SECRETARY DASHBOARD\n\n"
        f"Status: {'🟢 ONLINE' if STATE['online'] else '🌙 OFFLINE'}\n"
        f"Notifications: {'ON 🔔' if STATE['notifications'] else 'OFF 🔕'}\n"
        f"Offline since: {STATE['offline_since'] or 'Not set'}\n"
        f"Online since: {STATE['online_since'] or 'Not set'}\n"
        f"Chats stored: {len(HISTORY)}\n\n"
        "Choose an action."
    )


async def show_dashboard(update, context):
    if update.effective_user.id != CAPTAIN_ID:
        await update.effective_message.reply_text(
            "This control panel is private to the captain."
        )
        return

    await update.effective_message.reply_text(
        dashboard_text(),
        reply_markup=dashboard_keyboard()
    )


# ==========================================
# BUSINESS ACCOUNT AUTOMATION
# ==========================================

async def handle_business_connection(update):
    connection = update.business_connection

    if not connection or connection.user.id != CAPTAIN_ID:
        return

    STATE["business_connection_id"] = (
        connection.id if connection.is_enabled else None
    )
    save_state()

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
        return

    received = stamp(message.date.astimezone(TZ))
    content = message.text or message.caption or "[Media or other message]"

    add_history(user, message.chat_id, content, received)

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

    if previous and (now() - previous).total_seconds() < COOLDOWN:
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
# REPORT SYSTEM — AVAILABLE TO EVERYONE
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

    text = (message.text or message.caption or "").strip()
    command, _ = command_parts(message)

    if command == "/cancel":
        PENDING_REPORTS.pop(user.id, None)
        await message.reply_text("❌ Report cancelled.")
        return True

    if (now() - pending["started"]).total_seconds() > REPORT_TIMEOUT:
        PENDING_REPORTS.pop(user.id, None)

        await message.reply_text(
            "⌛ Report session expired. Tap Report to Bot again."
        )
        return True

    if not text:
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
        f"{text}"
    )

    delivered = await send_report(context, report)
    PENDING_REPORTS.pop(user.id, None)

    if delivered:
        REPORTS.append(report)

        await message.reply_text(
            "✅ Your report has been sent to the captain."
        )
    else:
        await message.reply_text(
            "⚠️ Report delivery failed. Please try again later."
        )

    return True


# ==========================================
# GROUP MANAGEMENT INLINE MENU
# ==========================================

def group_menu_keyboard(chat_id):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("👋 Welcome", callback_data=f"gm:welcome:{chat_id}"),
            InlineKeyboardButton("🚪 Left Message", callback_data=f"gm:left:{chat_id}")
        ],
        [
            InlineKeyboardButton("🧹 Filters", callback_data=f"gm:filters:{chat_id}"),
            InlineKeyboardButton("📋 Commands", callback_data=f"gm:commands:{chat_id}")
        ],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=f"gm:menu:{chat_id}")
        ]
    ])


def group_menu_text(chat_id):
    cfg = group_config(chat_id)

    return (
        "🛡️ GROUP MANAGEMENT PANEL\n\n"
        f"Welcome messages: {'ON' if cfg['welcome_enabled'] else 'OFF'}\n"
        f"Left messages: {'ON' if cfg['left_enabled'] else 'OFF'}\n"
        f"Word filters: {len(cfg['filters'])}\n"
        "Automatic join approval: ON\n\n"
        "Choose a section below."
    )


async def show_group_menu(update, context):
    message = update.effective_message

    if not await admin_required(update, context):
        return

    chat_id = update.effective_chat.id

    await message.reply_text(
        group_menu_text(chat_id),
        reply_markup=group_menu_keyboard(chat_id)
    )


# ==========================================
# GROUP MODERATION COMMANDS
# ==========================================

async def kick_member(update, context):
    message = update.effective_message

    if not await admin_required(update, context):
        return

    if not message.reply_to_message:
        await message.reply_text(
            "Reply to the member's message with /kick."
        )
        return

    target = message.reply_to_message.from_user

    if not target or target.is_bot:
        await message.reply_text("Cannot kick this user.")
        return

    try:
        await context.bot.ban_chat_member(
            update.effective_chat.id,
            target.id
        )
        await context.bot.unban_chat_member(
            update.effective_chat.id,
            target.id,
            only_if_banned=True
        )

        await message.reply_text(
            f"👢 {target.full_name} has been removed."
        )

    except Exception:
        log.exception("Kick failed")
        await message.reply_text(
            "⚠️ Could not remove the member. Check the bot's admin permissions."
        )


async def ban_member(update, context):
    message = update.effective_message

    if not await admin_required(update, context):
        return

    if not message.reply_to_message:
        await message.reply_text(
            "Reply to the member's message with /ban."
        )
        return

    target = message.reply_to_message.from_user

    if not target or target.is_bot:
        await message.reply_text("Cannot ban this user.")
        return

    try:
        await context.bot.ban_chat_member(
            update.effective_chat.id,
            target.id
        )

        await message.reply_text(
            f"🚫 {target.full_name} has been banned."
        )

    except Exception:
        log.exception("Ban failed")
        await message.reply_text(
            "⚠️ Ban failed. Check the bot's admin permissions."
        )


async def unban_member(update, context, argument):
    message = update.effective_message

    if not await admin_required(update, context):
        return

    if not argument.isdigit():
        await message.reply_text(
            "Usage: /unban USER_ID"
        )
        return

    try:
        await context.bot.unban_chat_member(
            update.effective_chat.id,
            int(argument),
            only_if_banned=True
        )

        await message.reply_text("✅ User unbanned.")

    except Exception:
        log.exception("Unban failed")
        await message.reply_text(
            "⚠️ Could not unban this user."
        )


async def pin_message(update, context):
    message = update.effective_message

    if not await admin_required(update, context):
        return

    if not message.reply_to_message:
        await message.reply_text(
            "Reply to a message with /pin."
        )
        return

    try:
        await context.bot.pin_chat_message(
            chat_id=message.chat_id,
            message_id=message.reply_to_message.message_id
        )

        await message.reply_text("📌 Message pinned.")

    except Exception:
        log.exception("Pin failed")
        await message.reply_text(
            "⚠️ Could not pin. Check the bot's pin permission."
        )


async def unpin_message(update, context):
    message = update.effective_message

    if not await admin_required(update, context):
        return

    try:
        if message.reply_to_message:
            await context.bot.unpin_chat_message(
                chat_id=message.chat_id,
                message_id=message.reply_to_message.message_id
            )
        else:
            await context.bot.unpin_chat_message(
                chat_id=message.chat_id
            )

        await message.reply_text("📌 Message unpinned.")

    except Exception:
        log.exception("Unpin failed")
        await message.reply_text(
            "⚠️ Could not unpin the message."
        )


# ==========================================
# WORD AND PHRASE FILTERS
# ==========================================

async def add_filter(update, context, argument):
    message = update.effective_message

    if not await admin_required(update, context):
        return

    if "|" not in argument:
        await message.reply_text(
            "Usage:\n"
            "/filter word or phrase | warning message\n\n"
            "Example:\n"
            "/filter badword | Please follow the group rules."
        )
        return

    word, response = argument.split("|", 1)
    word = word.strip().lower()
    response = response.strip()

    if not word or not response:
        await message.reply_text("Both the phrase and response are required.")
        return

    if len(word) > 100 or len(response) > 500:
        await message.reply_text("The filter or response is too long.")
        return

    cfg = group_config(update.effective_chat.id)
    cfg["filters"][word] = response
    save_groups()

    await message.reply_text(
        f"✅ Filter added for: {word}"
    )


async def remove_filter(update, context, argument):
    message = update.effective_message

    if not await admin_required(update, context):
        return

    word = argument.strip().lower()

    if not word:
        await message.reply_text(
            "Usage: /stop word or phrase"
        )
        return

    cfg = group_config(update.effective_chat.id)

    if word not in cfg["filters"]:
        await message.reply_text("Filter not found.")
        return

    del cfg["filters"][word]
    save_groups()

    await message.reply_text(
        f"✅ Filter removed: {word}"
    )


async def list_filters(update, context):
    message = update.effective_message

    if not await admin_required(update, context):
        return

    cfg = group_config(update.effective_chat.id)

    if not cfg["filters"]:
        await message.reply_text("No active filters.")
        return

    lines = [
        f"• {word} → {response}"
        for word, response in cfg["filters"].items()
    ]

    await message.reply_text(
        "🧹 ACTIVE FILTERS\n\n" + "\n".join(lines)
    )


async def check_filters(update, context):
    message = update.effective_message

    if not message or not message.text:
        return

    if message.from_user and message.from_user.is_bot:
        return

    cfg = group_config(message.chat_id)
    content = message.text.lower()

    for word, response in cfg["filters"].items():
        if word in content:
            try:
                await message.delete()
                await context.bot.send_message(
                    message.chat_id,
                    response
                )
            except Exception:
                log.exception("Filter action failed")

            return


# ==========================================
# WELCOME AND LEFT MESSAGES
# ==========================================

async def welcome_new_members(update, context):
    message = update.message

    if not message or not message.new_chat_members:
        return

    cfg = group_config(message.chat_id)

    if not cfg["welcome_enabled"]:
        return

    for member in message.new_chat_members:
        if member.is_bot:
            continue

        text = cfg["welcome_text"].format(
            name=member.full_name,
            chat=message.chat.title or "the group"
        )

        try:
            await message.reply_text(text)
        except Exception:
            log.exception("Welcome message failed")


async def left_member(update, context):
    message = update.message

    if not message or not message.left_chat_member:
        return

    member = message.left_chat_member

    if member.is_bot:
        return

    cfg = group_config(message.chat_id)

    if not cfg["left_enabled"]:
        return

    text = cfg["left_text"].format(
        name=member.full_name,
        chat=message.chat.title or "the group"
    )

    try:
        await message.reply_text(text)
    except Exception:
        log.exception("Left message failed")


# ==========================================
# AUTOMATIC JOIN APPROVAL
# ==========================================

async def approve_join_request(update, context):
    request = update.chat_join_request

    if not request:
        return

    cfg = group_config(request.chat.id)

    if not cfg.get("auto_approve", True):
        return

    try:
        await context.bot.approve_chat_join_request(
            chat_id=request.chat.id,
            user_id=request.from_user.id
        )

        log.info(
            "JOIN REQUEST APPROVED: chat=%s user=%s",
            request.chat.id,
            request.from_user.id
        )

    except Exception:
        log.exception(
            "Could not approve join request for %s",
            request.from_user.id
        )


# ==========================================
# GROUP INLINE CALLBACKS
# ==========================================

async def handle_group_callback(update, context):
    query = update.callback_query
    data = query.data

    try:
        _, action, raw_chat_id = data.split(":", 2)
        chat_id = int(raw_chat_id)
    except (ValueError, AttributeError):
        await query.answer("Invalid menu.")
        return

    if query.message.chat.id != chat_id:
        await query.answer("This menu belongs to another chat.")
        return

    try:
        member = await context.bot.get_chat_member(
            chat_id,
            query.from_user.id
        )

        allowed = (
            query.from_user.id == CAPTAIN_ID
            or member.status in (
                ChatMemberStatus.ADMINISTRATOR,
                ChatMemberStatus.OWNER
            )
        )

    except Exception:
        allowed = False

    if not allowed:
        await query.answer(
            "Only group administrators can use this menu.",
            show_alert=True
        )
        return

    cfg = group_config(chat_id)

    if action == "welcome":
        cfg["welcome_enabled"] = not cfg["welcome_enabled"]
        save_groups()

        await query.answer(
            "Welcome messages " +
            ("enabled." if cfg["welcome_enabled"] else "disabled.")
        )

    elif action == "left":
        cfg["left_enabled"] = not cfg["left_enabled"]
        save_groups()

        await query.answer(
            "Left messages " +
            ("enabled." if cfg["left_enabled"] else "disabled.")
        )

    elif action == "filters":
        await query.answer()

        if cfg["filters"]:
            details = "\n".join(
                f"• {word}" for word in cfg["filters"]
            )
        else:
            details = "No filters added."

        await query.message.reply_text(
            "🧹 FILTER MANAGEMENT\n\n"
            f"{details}\n\n"
            "Add: /filter phrase | warning\n"
            "Remove: /stop phrase\n"
            "View: /filters"
        )
        return

    elif action == "commands":
        await query.answer()

        await query.message.reply_text(
            "🛡️ GROUP COMMANDS\n\n"
            "/manage - Open management panel\n"
            "/kick - Reply to a member's message\n"
            "/ban - Reply to a member's message\n"
            "/unban USER_ID - Unban a user\n"
            "/pin - Reply to a message\n"
            "/unpin - Unpin a message\n"
            "/filter phrase | warning - Add filter\n"
            "/stop phrase - Remove filter\n"
            "/filters - List filters\n"
            "/welcome ON/OFF - Toggle welcome\n"
            "/left ON/OFF - Toggle left message\n"
            "/id - Show your Telegram ID"
        )
        return

    await query.message.edit_text(
        group_menu_text(chat_id),
        reply_markup=group_menu_keyboard(chat_id)
    )


# ==========================================
# SECRETARY CALLBACKS
# ==========================================

async def handle_callback(update, context):
    query = update.callback_query
    user = query.from_user
    action = query.data

    if action.startswith("gm:"):
        await handle_group_callback(update, context)
        return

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

    elif action == "history":
        if not HISTORY:
            await query.message.reply_text(
                "No temporary chat history."
            )
            return

        buttons = [
            [
                InlineKeyboardButton(
                    f"{items[-1]['name']} ({uid})",
                    callback_data=f"chat:{uid}"
                )
            ]
            for uid, items in list(HISTORY.items())[-20:]
        ]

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

        await query.message.reply_text("\n".join(lines))
        return

    elif action == "reports":
        await query.message.reply_text(
            "🚩 REPORTS\n\n"
            + ("\n\n".join(REPORTS[-10:]) if REPORTS else "No reports.")
        )
        return

    elif action == "about":
        await query.message.reply_text(
            "Captain's Personal Secretary\n\n"
            "Private Business automation, notifications, "
            "reports and group management."
        )
        return

    elif action == "how":
        await query.message.reply_text(
            "1. Set your account status to Offline.\n"
            "2. Business chats receive an automatic reply.\n"
            "3. Notifications are sent privately to the captain.\n"
            "4. Anyone can submit a private report.\n"
            "5. Group admins can use the group management commands.\n"
            "6. Join requests are approved automatically."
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

    # Business connection updates
    if update.business_connection:
        await handle_business_connection(update)
        return

    # Join requests are approved automatically
    if update.chat_join_request:
        await approve_join_request(update, context)
        return

    # Inline buttons
    if update.callback_query:
        await handle_callback(update, context)
        return

    # Private Business account messages
    if update.business_message:
        await handle_business(update, context)
        return

    message = update.message

    if not message:
        return

    user = message.from_user

    if user and user.is_bot:
        return

    # ======================================
    # PRIVATE CHAT
    # ======================================

    if message.chat.type == "private":

        text = message.text or ""
        command, argument = command_parts(message)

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

        # Account automation controls are captain-only.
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

            return

        if user and user.id == CAPTAIN_ID:
            if command == "/dashboard":
                await show_dashboard(update, context)
                return

        return

    # ======================================
    # GROUPS
    # ======================================

    if message.chat.type in ("group", "supergroup"):

        command, argument = command_parts(message)

        # Group menu
        if command == "/manage":
            await show_group_menu(update, context)
            return

        # Moderation
        if command == "/kick":
            await kick_member(update, context)
            return

        if command == "/ban":
            await ban_member(update, context)
            return

        if command == "/unban":
            await unban_member(update, context, argument)
            return

        if command == "/pin":
            await pin_message(update, context)
            return

        if command == "/unpin":
            await unpin_message(update, context)
            return

        # Filters
        if command == "/filter":
            await add_filter(update, context, argument)
            return

        if command == "/stop":
            await remove_filter(update, context, argument)
            return

        if command == "/filters":
            await list_filters(update, context)
            return

        # Welcome toggle
        if command == "/welcome":
            if not await admin_required(update, context):
                return

            cfg = group_config(message.chat_id)

            if argument.upper() not in ("ON", "OFF"):
                await message.reply_text(
                    "Usage: /welcome ON or /welcome OFF"
                )
                return

            cfg["welcome_enabled"] = argument.upper() == "ON"
            save_groups()

            await message.reply_text(
                "👋 Welcome messages " +
                ("enabled." if cfg["welcome_enabled"] else "disabled.")
            )
            return

        # Left message toggle
        if command == "/left":
            if not await admin_required(update, context):
                return

            cfg = group_config(message.chat_id)

            if argument.upper() not in ("ON", "OFF"):
                await message.reply_text(
                    "Usage: /left ON or /left OFF"
                )
                return

            cfg["left_enabled"] = argument.upper() == "ON"
            save_groups()

            await message.reply_text(
                "🚪 Left messages " +
                ("enabled." if cfg["left_enabled"] else "disabled.")
            )
            return

        if command == "/id":
            await show_id(update, context)
            return

        # New member and leaving member messages
        if message.new_chat_members:
            await welcome_new_members(update, context)
            return

        if message.left_chat_member:
            await left_member(update, context)
            return

        # Automatic word filter checking
        if message.text:
            await check_filters(update, context)

        # No group mention replies or group mention notifications.
        return


# ==========================================
# START BOT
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

    log.info("Captain's Secretary and Group Manager started.")

    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False
    )


if __name__ == "__main__":
    main()
