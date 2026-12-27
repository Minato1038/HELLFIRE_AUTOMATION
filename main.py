
import os
import json
import time
import random
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    TypeHandler,
    ContextTypes,
)

# ==========================================
# CONFIGURATION
# ==========================================

TOKEN = os.getenv("BOT_TOKEN")
CAPTAIN_ID = int(os.getenv("CAPTAIN_ID", "0"))
CAPTAIN_USERNAME = os.getenv("CAPTAIN_USERNAME", "").lstrip("@").lower()

TIMEZONE = ZoneInfo("Asia/Kolkata")
COOLDOWN_SECONDS = 600
REPORT_WAIT_SECONDS = 900
STATE_FILE = "secretary_state.json"

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ==========================================
# STATE
# ==========================================

def load_state():
    default = {
        "online": False,
        "offline_since": datetime.now(TIMEZONE).strftime("%d-%m-%Y %H:%M:%S"),
        "online_since": None,
        "notifications": True,
    }

    try:
        with open(STATE_FILE, "r") as f:
            saved = json.load(f)
            default.update(saved)
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    return default


STATE = load_state()

CHAT_HISTORY = []
LAST_REPLY = {}
PENDING_REPORTS = {}
SPY_GAMES = {}

SPY_WORDS = [
    "Naruto", "Sasuke", "Sakura", "Kakashi",
    "Itachi", "Madara", "Obito", "Minato",
    "Ramen", "Sharingan", "Rinnegan", "Hokage",
    "Akatsuki", "Konoha", "Kurama", "Jiraiya",
    "Gaara", "Shikamaru", "Rock Lee", "Hinata",
]

def save_state():
    with open(STATE_FILE, "w") as f:
        json.dump(STATE, f, indent=2)


def now():
    return datetime.now(TIMEZONE).strftime("%d-%m-%Y %H:%M:%S")


def user_name(user):
    return user.full_name if user else "Unknown"


def user_details(user):
    username = f"@{user.username}" if user.username else "Not available"
    return (
        f"Name: {user.full_name}\n"
        f"Username: {username}\n"
        f"Telegram ID: {user.id}"
    )


async def captain_notify(context, text, force=False):
    if STATE["notifications"] or force:
        try:
            await context.bot.send_message(
                chat_id=CAPTAIN_ID,
                text=text,
            )
        except Exception:
            logger.exception("Captain notification failed")


# ==========================================
# SECRETARY DASHBOARD
# ==========================================

def dashboard_keyboard():
    status = "🟢 ONLINE" if STATE["online"] else "🔴 OFFLINE"
    notifications = "🔔 Notifications ON" if STATE["notifications"] else "🔕 Notifications OFF"

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                status,
                callback_data="toggle_status",
            )
        ],
        [
            InlineKeyboardButton(
                notifications,
                callback_data="toggle_notifications",
            )
        ],
        [
            InlineKeyboardButton("📜 Chat History", callback_data="history"),
            InlineKeyboardButton("ℹ️ About", callback_data="about"),
        ],
        [
            InlineKeyboardButton("❓ How It Works", callback_data="how"),
        ],
    ])


def dashboard_text():
    status = "ONLINE 🟢" if STATE["online"] else "OFFLINE 🔴"

    return (
        "🤖 CAPTAIN'S PERSONAL SECRETARY\n\n"
        f"Status: {status}\n"
        f"Notifications: {'ON' if STATE['notifications'] else 'OFF'}\n\n"
        "Use the buttons below to manage the secretary."
    )


async def show_dashboard(update, context):
    await update.message.reply_text(
        dashboard_text(),
        reply_markup=dashboard_keyboard(),
    )


# ==========================================
# PRIVATE COMMANDS
# ==========================================

async def private_start(update, context):
    user = update.effective_user

    if context.args and context.args[0] == "report":
        PENDING_REPORTS[user.id] = time.time() + REPORT_WAIT_SECONDS

        await update.message.reply_text(
            "📝 Please type your report below.\n\n"
            "Your report will be sent privately to the captain.\n\n"
            "You have 15 minutes to submit it.\n\n"
            "Send /cancel to cancel."
        )
        return

    if user.id == CAPTAIN_ID:
        await show_dashboard(update, context)
    else:
        await update.message.reply_text(
            "Welcome to Captain's Personal Secretary.\n\n"
            "Use /id to see your Telegram ID.\n"
            "Use /cancel to cancel a pending report."
        )


async def private_id(update, context):
    await update.message.reply_text(
        f"Your Telegram ID: {update.effective_user.id}"
    )


async def private_cancel(update, context):
    user_id = update.effective_user.id

    if user_id in PENDING_REPORTS:
        del PENDING_REPORTS[user_id]
        await update.message.reply_text("❌ Your report submission was cancelled.")
    else:
        await update.message.reply_text("You have no pending report.")


async def receive_report(update, context):
    user = update.effective_user

    if user.id not in PENDING_REPORTS:
        return False

    if time.time() > PENDING_REPORTS[user.id]:
        del PENDING_REPORTS[user.id]
        await update.message.reply_text(
            "⌛ Your report session expired. Please start again."
        )
        return True

    if not update.message.text:
        await update.message.reply_text("Please send your report as text.")
        return True

    del PENDING_REPORTS[user.id]

    report = (
        "🚩 NEW PRIVATE REPORT\n\n"
        f"{user_details(user)}\n"
        f"Time: {now()}\n\n"
        "Report:\n"
        f"{update.message.text}"
    )

    await captain_notify(context, report, force=True)

    await update.message.reply_text(
        "✅ Your report has been sent privately to the captain."
    )

    return True


# ==========================================
# TELEGRAM BUSINESS MESSAGES
# ==========================================

async def handle_business_message(update, context):
    message = update.business_message

    if not message or not message.from_user:
        return

    if message.from_user.id == CAPTAIN_ID:
        return

    user = message.from_user
    connection_id = message.business_connection_id

    CHAT_HISTORY.append({
        "name": user.full_name,
        "id": user.id,
        "text": message.text or "[Non-text message]",
        "time": now(),
    })

    if len(CHAT_HISTORY) > 100:
        CHAT_HISTORY.pop(0)

    notification = (
        "📩 NEW PRIVATE MESSAGE\n\n"
        f"{user_details(user)}\n"
        f"Time: {now()}\n\n"
        f"Message: {message.text or '[Non-text message]'}"
    )

    await captain_notify(context, notification)

    if STATE["online"]:
        return

    current_time = time.time()
    last_time = LAST_REPLY.get(user.id, 0)

    if current_time - last_time < COOLDOWN_SECONDS:
        return

    LAST_REPLY[user.id] = current_time

    bot_username = (await context.bot.get_me()).username

    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton(
            "🚩 Report to Bot",
            url=f"https://t.me/{bot_username}?start=report",
        )
    ]])

    try:
        await context.bot.send_message(
            chat_id=message.chat_id,
            business_connection_id=connection_id,
            text=(
                "Hello! My captain is currently offline. "
                "You can wait or message him later."
            ),
            reply_markup=keyboard,
        )
    except Exception:
        logger.exception("Business offline reply failed")


# ==========================================
# GROUP MENTIONS
# ==========================================

async def handle_group_message(update, context):
    message = update.message

    if not message or not message.from_user:
        return

    if message.from_user.id == CAPTAIN_ID:
        return

    # Start Spy Game
    if message.text:
        command = message.text.split()[0].split("@")[0].lower()

        if command == "/spygame":
            await start_spy_lobby(update, context)
            return

    # Detect reply to captain
    mentioned = False

    if message.reply_to_message:
        replied_user = message.reply_to_message.from_user

        if replied_user and replied_user.id == CAPTAIN_ID:
            mentioned = True

    # Detect username mention
    if CAPTAIN_USERNAME and message.text:
        if f"@{CAPTAIN_USERNAME}" in message.text.lower():
            mentioned = True

    if not mentioned:
        return

    await captain_notify(
        context,
        "👥 GROUP MESSAGE\n\n"
        f"Group: {message.chat.title or message.chat.id}\n"
        f"Sender: {user_name(message.from_user)}\n"
        f"Sender ID: {message.from_user.id}\n"
        f"Time: {now()}\n\n"
        f"Message: {message.text or '[Non-text message]'}",
    )

    if STATE["online"]:
        return

    key = (message.chat_id, message.from_user.id)
    current_time = time.time()

    if current_time - LAST_REPLY.get(key, 0) < COOLDOWN_SECONDS:
        return

    LAST_REPLY[key] = current_time

    await message.reply_text(
        "My master is currently offline. Please message him later."
    )


# ==========================================
# SPY GAME
# ==========================================

def spy_lobby_text(game):
    players = game["players"]

    player_list = "\n".join(
        f"{i + 1}. {players[uid]['name']}"
        for i, uid in enumerate(players)
    )

    return (
        "🕵️ SECRET WORD SPY GAME\n\n"
        f"Host: {game['host_name']}\n"
        f"Players: {len(players)}/9\n\n"
        f"{player_list or 'No players yet'}\n\n"
        "Minimum players: 3\n"
        "Maximum players: 9\n\n"
        "Everyone must start the bot privately before joining."
    )


def spy_lobby_keyboard(game):
    buttons = [
        [InlineKeyboardButton("➕ Join Game", callback_data=f"spy:join:{game['id']}")],
        [InlineKeyboardButton("▶️ Start Game", callback_data=f"spy:start:{game['id']}")],
        [InlineKeyboardButton("❌ Cancel Game", callback_data=f"spy:cancel:{game['id']}")],
    ]

    return InlineKeyboardMarkup(buttons)


async def start_spy_lobby(update, context):
    message = update.message
    chat_id = message.chat_id
    host = message.from_user

    if chat_id in SPY_GAMES:
        await message.reply_text("A Spy Game is already active in this group.")
        return

    game_id = str(random.randint(100000, 999999))

    game = {
        "id": game_id,
        "host": host.id,
        "host_name": host.full_name,
        "chat_id": chat_id,
        "message_id": None,
        "phase": "lobby",
        "players": {
            host.id: {
                "name": host.full_name,
                "username": host.username,
            }
        },
        "votes": {},
        "spy_id": None,
        "word": None,
    }

    sent = await message.reply_text(
        spy_lobby_text(game),
        reply_markup=spy_lobby_keyboard(game),
    )

    game["message_id"] = sent.message_id
    SPY_GAMES[chat_id] = game


async def update_spy_lobby(context, game):
    await context.bot.edit_message_text(
        chat_id=game["chat_id"],
        message_id=game["message_id"],
        text=spy_lobby_text(game),
        reply_markup=spy_lobby_keyboard(game),
    )


def voting_keyboard(game):
    buttons = []

    for uid, player in game["players"].items():
        buttons.append([
            InlineKeyboardButton(
                player["name"],
                callback_data=f"spy:vote:{game['id']}:{uid}",
            )
        ])

    return InlineKeyboardMarkup(buttons)


async def begin_spy_game(context, game):
    players = list(game["players"].keys())

    if len(players) < 3:
        return False, "At least 3 players are required."

    game["spy_id"] = random.choice(players)
    game["word"] = random.choice(SPY_WORDS)

    # Send each player their secret privately
    for uid in players:
        if uid == game["spy_id"]:
            secret = "🕵️ YOU ARE THE SPY!\n\nTry to discover the secret word."
        else:
            secret = f"🤫 YOUR SECRET WORD:\n\n{game['word']}"

        try:
            await context.bot.send_message(
                chat_id=uid,
                text=secret,
            )
        except Exception:
            return False, (
                f"Could not send a private message to "
                f"{game['players'][uid]['name']}.\n\n"
                "That player must open the bot and press Start first."
            )

    game["phase"] = "voting"

    await context.bot.edit_message_text(
        chat_id=game["chat_id"],
        message_id=game["message_id"],
        text=(
            "🗳️ SPY GAME — VOTING\n\n"
            "Discuss and vote for who you think is the Spy.\n\n"
            f"Votes: 0/{len(players)}\n\n"
            "Each player can vote once.\n"
            "You cannot vote for yourself."
        ),
        reply_markup=voting_keyboard(game),
    )

    return True, "Game started."


async def finish_spy_game(context, game):
    counts = {}

    for target in game["votes"].values():
        counts[target] = counts.get(target, 0) + 1

    highest = max(counts.values())
    winners = [
        uid for uid, count in counts.items()
        if count == highest
    ]

    if len(winners) > 1:
        vote_result = "⚖️ The voting ended in a TIE!"
    else:
        winner = winners[0]
        vote_result = (
            "🗳️ Most voted player: "
            f"{game['players'][winner]['name']}"
        )

    spy = game["spy_id"]
    spy_name = game["players"][spy]["name"]

    results = (
        "🏁 SPY GAME FINISHED!\n\n"
        f"{vote_result}\n\n"
        f"🕵️ REAL SPY: {spy_name}\n"
        f"🤫 SECRET WORD: {game['word']}\n\n"
        "The Spy was selected randomly at the beginning."
    )

    await context.bot.edit_message_text(
        chat_id=game["chat_id"],
        message_id=game["message_id"],
        text=results,
    )

    SPY_GAMES.pop(game["chat_id"], None)


async def handle_spy_callback(query, context):
    data = query.data.split(":")
    action = data[1]
    game_id = data[2]

    game = None

    for current in SPY_GAMES.values():
        if current["id"] == game_id:
            game = current
            break

    if not game:
        await query.answer("This game no longer exists.", show_alert=True)
        return

    user = query.from_user
    chat_id = game["chat_id"]

    if action == "join":
        if game["phase"] != "lobby":
            await query.answer("The game has already started.", show_alert=True)
            return

        if user.id in game["players"]:
            await query.answer("You already joined.")
            return

        if len(game["players"]) >= 9:
            await query.answer("The game is full.", show_alert=True)
            return

        game["players"][user.id] = {
            "name": user.full_name,
            "username": user.username,
        }

        await update_spy_lobby(context, game)
        await query.answer("You joined the game!")

    elif action == "start":
        if user.id != game["host"]:
            await query.answer("Only the host can start the game.", show_alert=True)
            return

        if game["phase"] != "lobby":
            await query.answer("Game already started.", show_alert=True)
            return

        if len(game["players"]) < 3:
            await query.answer("You need at least 3 players.", show_alert=True)
            return

        game["phase"] = "starting"
        await query.answer("Starting game...")

        success, result = await begin_spy_game(context, game)

        if not success:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=game["message_id"],
                text=f"❌ GAME CANCELLED\n\n{result}",
            )
            SPY_GAMES.pop(chat_id, None)

    elif action == "cancel":
        if user.id != game["host"]:
            await query.answer("Only the host can cancel.", show_alert=True)
            return

        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=game["message_id"],
            text="❌ Spy Game cancelled by the host.",
        )

        SPY_GAMES.pop(chat_id, None)
        await query.answer("Game cancelled.")

    elif action == "vote":
        if game["phase"] != "voting":
            await query.answer("Voting is not active.", show_alert=True)
            return

        if user.id not in game["players"]:
            await query.answer("You are not a player.", show_alert=True)
            return

        target_id = int(data[3])

        if target_id not in game["players"]:
            await query.answer("Invalid player.", show_alert=True)
            return

        if target_id == user.id:
            await query.answer("You cannot vote for yourself.", show_alert=True)
            return

        if user.id in game["votes"]:
            await query.answer("You already voted.", show_alert=True)
            return

        game["votes"][user.id] = target_id

        await query.answer("Your vote has been recorded.")

        total = len(game["players"])
        received = len(game["votes"])

        if received == total:
            await finish_spy_game(context, game)
        else:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=game["message_id"],
                text=(
                    "🗳️ SPY GAME — VOTING\n\n"
                    "Votes have been recorded.\n\n"
                    f"Votes: {received}/{total}\n\n"
                    "Waiting for the remaining players..."
                ),
                reply_markup=voting_keyboard(game),
            )


# ==========================================
# BUTTON HANDLER
# ==========================================

async def handle_buttons(update, context):
    query = update.callback_query
    data = query.data

    if data.startswith("spy:"):
        await handle_spy_callback(query, context)
        return

    if query.from_user.id != CAPTAIN_ID:
        await query.answer("This dashboard belongs to the captain.", show_alert=True)
        return

    if data == "toggle_status":
        STATE["online"] = not STATE["online"]

        if STATE["online"]:
            STATE["online_since"] = now()
        else:
            STATE["offline_since"] = now()

        save_state()

        await query.answer("Status updated.")
        await query.edit_message_text(
            dashboard_text(),
            reply_markup=dashboard_keyboard(),
        )

    elif data == "toggle_notifications":
        STATE["notifications"] = not STATE["notifications"]
        save_state()

        await query.answer("Notifications updated.")
        await query.edit_message_text(
            dashboard_text(),
            reply_markup=dashboard_keyboard(),
        )

    elif data == "history":
        if not CHAT_HISTORY:
            text = "📜 No recent chat history."
        else:
            text = "📜 RECENT CHAT HISTORY\n\n"

            for item in CHAT_HISTORY[-10:]:
                text += (
                    f"👤 {item['name']}\n"
                    f"ID: {item['id']}\n"
                    f"Time: {item['time']}\n"
                    f"Message: {item['text']}\n\n"
                )

        await query.answer()
        await query.message.reply_text(text)

    elif data == "about":
        await query.answer()
        await query.message.reply_text(
            "🤖 Captain's Personal Secretary\n\n"
            "A Telegram assistant for managing messages, "
            "offline replies, reports and group interactions."
        )

    elif data == "how":
        await query.answer()
        await query.message.reply_text(
            "❓ HOW IT WORKS\n\n"
            "• The captain controls online/offline status.\n"
            "• Offline messages receive an automatic reply.\n"
            "• The captain can receive private notifications.\n"
            "• Visitors can submit private reports.\n"
            "• Groups can use /spygame to start a Spy Game."
        )


# ==========================================
# UPDATE ROUTER
# ==========================================

async def route_update(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if update.business_message:
        await handle_business_message(update, context)
        return

    if update.callback_query:
        await handle_buttons(update, context)
        return

    message = update.message

    if not message:
        return

    if message.chat.type == "private":
        if message.text:
            command = message.text.split()[0].split("@")[0].lower()

            if command == "/start":
                await private_start(update, context)
                return

            if command == "/id":
                await private_id(update, context)
                return

            if command == "/cancel":
                await private_cancel(update, context)
                return

        if await receive_report(update, context):
            return

    elif message.chat.type in ("group", "supergroup"):
        await handle_group_message(update, context)


# ==========================================
# START BOT
# ==========================================

def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing.")

    if not CAPTAIN_ID:
        raise RuntimeError("CAPTAIN_ID is missing.")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(TypeHandler(Update, route_update))

    logger.info("Captain Secretary Bot is starting...")

    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False,
    )


if __name__ == "__main__":
    main()
