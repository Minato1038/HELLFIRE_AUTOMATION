
import os
import json
import logging
import random
from datetime import datetime
from zoneinfo import ZoneInfo
from collections import defaultdict

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, TypeHandler

TOKEN = os.getenv("BOT_TOKEN")
CAPTAIN_ID = int(os.getenv("CAPTAIN_ID", "0"))
CAPTAIN_USERNAME = os.getenv("CAPTAIN_USERNAME", "").lstrip("@")

TZ = ZoneInfo("Asia/Kolkata")
COOLDOWN = 600
REPORT_TIMEOUT = 900
STATE_FILE = "secretary_state.json"

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)


def now():
    return datetime.now(TZ)


def stamp(value=None):
    return (value or now()).strftime("%d %b %Y, %I:%M:%S %p")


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
            saved = json.load(f)
        default.update(saved)
    except (OSError, ValueError):
        pass
    return default


STATE = load_state()
HISTORY = defaultdict(list)
LAST_REPLY = {}
PENDING_REPORTS = {}
REPORTS = []
GAMES = {}

WORDS = [
    "Monkey D. Luffy", "Roronoa Zoro", "Nami", "Usopp",
    "Sanji", "Tony Tony Chopper", "Nico Robin", "Franky",
    "Brook", "Jinbe", "Portgas D. Ace", "Sabo", "Shanks",
    "Dracule Mihawk", "Buggy", "Trafalgar Law", "Eustass Kid",
    "Killer", "Boa Hancock", "Silvers Rayleigh", "Gol D. Roger",
    "Edward Newgate", "Marco", "Yamato", "Kozuki Oden",
    "Kinemon", "Kiku", "Raizo", "Inuarashi", "Nekomamushi",
    "Carrot", "Perona", "Gecko Moria", "Doflamingo",
    "Bartholomew Kuma", "Jewelry Bonney", "Koby", "Helmeppo",
    "Smoker", "Tashigi", "Monkey D. Garp", "Monkey D. Dragon",
    "Sengoku", "Akainu", "Aokiji", "Kizaru", "Fujitora",
    "Ryokugyu", "Rob Lucci", "Kaku", "Enel", "Vivi",
    "Crocodile", "Bon Clay", "Arlong", "Hatchan", "Kuro",
    "Don Krieg", "Bellamy", "Foxy", "Iceburg", "Wapol",
    "Shirahoshi", "Hody Jones", "Caesar Clown", "Vergo",
    "Monet", "Bartolomeo", "Cavendish", "Rebecca", "Kyros",
    "Charlotte Linlin", "Katakuri", "Smoothie", "Cracker",
    "Pudding", "Perospero", "King", "Queen", "Jack",
    "Black Maria", "Ulti", "Page One", "Kaido", "Vegapunk",
    "Lilith", "Edison", "Atlas", "York", "Bepo", "Shachi",
    "Penguin", "Benn Beckman", "Lucky Roux", "Yasopp",
    "Dorry", "Brogy", "Loki", "Saul", "Imu",
    "Saint Saturn", "Saint Mars", "Saint Warcury",
    "Saint Ju Peter", "Kurozumi Orochi", "Kanjuro",
    "Don Chinjao", "Leo", "Hajrudin", "Sai", "Viola",
    "Senor Pink", "Sugar", "Baby 5", "Pica", "Diamante",
    "Trebol", "X Drake", "Basil Hawkins", "Capone Bege",
    "Urouge", "Scratchmen Apoo", "Jango", "Hina",
    "Dr. Kureha", "Dr. Hiriluk", "Nefertari Cobra",
    "Fisher Tiger", "Queen Otohime", "Vander Decken",
    "Sentomaru", "S-Snake", "S-Hawk", "S-Bear", "S-Shark"
]


def save_state():
    try:
        with open(STATE_FILE, "w") as f:
            json.dump(STATE, f)
    except OSError:
        log.exception("Could not save state")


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
        f"Chats stored: {len(HISTORY)}\n\nChoose an action."
    )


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


# ==========================================
# BUSINESS MESSAGES
# ==========================================

async def handle_business(update, context):
    message = update.business_message
    if not message or message.chat.type != "private":
        return

    user = message.from_user
    if not user or user.is_bot or user.id == CAPTAIN_ID:
        return

    connection_id = message.business_connection_id
    if not connection_id:
        log.error("Business message has no connection ID")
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
        f"Time: {received}\n\nMessage:\n{content}"
    )

    if STATE["online"]:
        return

    previous = LAST_REPLY.get(user.id)
    if previous and (now() - previous).total_seconds() < COOLDOWN:
        return

    reply = (
        "👋 Hello! My captain is currently offline.\n\n"
        "🌙 The captain may be away, but your message "
        "has been received by the secretary.\n\n"
        f"🌙 Offline since: {STATE['offline_since'] or 'Not set'}\n"
        f"🕒 Message received: {received}\n\n"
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
        log.info("BUSINESS AUTO-REPLY SENT to %s", user.id)

    except Exception:
        log.exception("BUSINESS AUTO-REPLY FAILED for %s", user.id)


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


# ==========================================
# REPORTS
# ==========================================

async def start_report(update, context):
    user = update.effective_user
    PENDING_REPORTS[user.id] = {"started": now()}

    await update.effective_message.reply_text(
        "📝 Please type your report below.\n\n"
        "Your report will be sent privately to the captain.\n"
        "You have 15 minutes.\n\nSend /cancel to cancel."
    )


async def receive_report(update, context):
    user = update.effective_user
    message = update.effective_message
    pending = PENDING_REPORTS.get(user.id)

    if not pending:
        return False

    text = (message.text or message.caption or "").strip()
    command = text.split(maxsplit=1)[0].split("@")[0].lower() if text else ""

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
        await message.reply_text("Please send your report as text.")
        return True

    report = (
        "🚩 NEW REPORT\n\n"
        f"Sender: {user.full_name}\n"
        f"Username: @{user.username or 'Unavailable'}\n"
        f"Telegram ID: {user.id}\n"
        f"Time: {stamp()}\n\n{text}"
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
# GROUP MENTIONS
# ==========================================

def captain_mentioned(message):
    if (
        message.reply_to_message
        and message.reply_to_message.from_user
        and message.reply_to_message.from_user.id == CAPTAIN_ID
    ):
        return True

    text = message.text or message.caption or ""
    entities = message.entities or message.caption_entities or []

    for entity in entities:
        if entity.type == "text_mention" and entity.user:
            if entity.user.id == CAPTAIN_ID:
                return True

        if entity.type == "mention" and CAPTAIN_USERNAME:
            mention = text[entity.offset:entity.offset + entity.length]
            if mention.lower() == "@" + CAPTAIN_USERNAME.lower():
                return True

    return False


async def handle_group_message(update, context):
    message = update.message
    if not message or message.chat.type not in ("group", "supergroup"):
        return

    user = message.from_user
    if not user or user.is_bot or user.id == CAPTAIN_ID:
        return

    if not captain_mentioned(message):
        return

    content = message.text or message.caption or "[Media or other message]"
    received = stamp(message.date.astimezone(TZ))
    add_history(user, message.chat_id, content, received)

    await notify(
        context,
        "📢 CAPTAIN MENTIONED IN GROUP\n\n"
        f"Sender: {user.full_name}\n"
        f"Group: {message.chat.title}\n"
        f"Time: {received}\n\n{content}"
    )

    if not STATE["online"]:
        await message.reply_text(
            "🌙 My master is currently offline. Please message him later."
        )


# ==========================================
# ONE PIECE SPY GAME
# ==========================================

def lobby_text(game):
    names = [
        f"{i}. {p['name']}"
        for i, p in enumerate(game["players"].values(), 1)
    ]

    return (
        "🏴‍☠️ ONE PIECE SPY GAME\n\n"
        f"Players: {len(game['players'])}/9\n\n"
        + ("\n".join(names) if names else "No players yet.")
        + "\n\nAt least 3 players are required."
    )


def lobby_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Join Game", callback_data="spy:join")],
        [
            InlineKeyboardButton(
                "▶️ Start Game",
                callback_data="spy:start"
            ),
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="spy:cancel"
            )
        ]
    ])


async def create_lobby(update, context):
    message = update.message
    host = message.from_user
    chat_id = message.chat_id

    if chat_id in GAMES:
        await message.reply_text("⚠️ A game is already active here.")
        return

    try:
        await context.bot.send_message(
            host.id,
            "You created a Spy Game. Your role will arrive when it starts."
        )
    except Exception:
        await message.reply_text(
            "Open the bot privately and press Start before creating a game."
        )
        return

    game = {
        "host": host.id,
        "chat": chat_id,
        "players": {host.id: {"name": host.full_name}},
        "phase": "lobby",
        "votes": {},
        "word": None,
        "spy": None,
        "message_id": None
    }

    sent = await message.reply_text(
        lobby_text(game),
        reply_markup=lobby_keyboard()
    )

    game["message_id"] = sent.message_id
    GAMES[chat_id] = game

    log.info("SPY GAME CREATED: chat=%s host=%s", chat_id, host.id)


async def edit_game(context, game, text, keyboard=None):
    await context.bot.edit_message_text(
        chat_id=game["chat"],
        message_id=game["message_id"],
        text=text,
        reply_markup=keyboard
    )


def vote_counts(game):
    counts = {pid: 0 for pid in game["players"]}

    for target in game["votes"].values():
        if target in counts:
            counts[target] += 1

    return counts


def voting_text(game):
    counts = vote_counts(game)

    lines = [
        f"👤 {p['name']}: {counts[pid]} vote(s)"
        for pid, p in game["players"].items()
    ]

    return (
        "🗳️ ONE PIECE SPY GAME — VOTING\n\n"
        f"Votes: {len(game['votes'])}/{len(game['players'])}\n\n"
        + "\n".join(lines)
        + "\n\nSelect a player below. You cannot vote for yourself."
    )


def voting_keyboard(game):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🗳️ " + player["name"],
                callback_data=f"spy:vote:{pid}"
            )
        ]
        for pid, player in game["players"].items()
    ])


async def begin_game(context, game):
    players = game["players"]

    if len(players) < 3:
        return

    ids = list(players)
    spy = random.choice(ids)
    word = random.choice(WORDS)

    # Verify that every player has opened the bot.
    for pid in ids:
        try:
            await context.bot.send_chat_action(pid, "typing")
        except Exception:
            await edit_game(
                context,
                game,
                "⚠️ GAME CANCELLED\n\n"
                "Every player must open the bot privately and press Start."
            )
            GAMES.pop(game["chat"], None)
            return

    game["spy"] = spy
    game["word"] = word

    try:
        for pid, player in players.items():
            if pid == spy:
                role_text = (
                    "🕵️ YOU ARE THE SPY!\n\n"
                    "You do not know the secret character. "
                    "Listen to the clues and try to identify the character."
                )
            else:
                role_text = (
                    "🏴‍☠️ ONE PIECE SPY GAME\n\n"
                    f"🔐 SECRET CHARACTER: {word}\n\n"
                    "You are NOT the Spy. Give clues without saying the name."
                )

            await context.bot.send_message(pid, role_text)

    except Exception:
        log.exception("Could not send all player roles")
        await edit_game(
            context,
            game,
            "⚠️ Game cancelled: a role message failed."
        )
        GAMES.pop(game["chat"], None)
        return

    game["phase"] = "discussion"

    await edit_game(
        context,
        game,
        "🎭 DISCUSSION PHASE\n\n"
        "Everyone has received their role.\n"
        "Discuss and give clues without revealing the character.\n\n"
        "When ready, the host sends /vote to begin voting."
    )

    log.info(
        "DISCUSSION STARTED: chat=%s players=%s",
        game["chat"],
        len(players)
    )


# ==========================================
# FIXED VOTING START FUNCTION
# ==========================================

async def start_vote(update, context):
    chat_id = update.effective_chat.id
    message = update.effective_message
    user = update.effective_user

    game = GAMES.get(chat_id)

    log.info(
        "VOTE REQUEST: chat=%s user=%s game_exists=%s phase=%s",
        chat_id,
        user.id,
        bool(game),
        game.get("phase") if game else "no game"
    )

    if not game:
        await message.reply_text(
            "⚠️ No active Spy Game found in this group.\n\n"
            "Start a new game using /spygame."
        )
        return

    if user.id != game["host"]:
        await message.reply_text(
            "⚠️ Only the game host can start voting."
        )
        return

    phase = game.get("phase", "unknown")

    if phase == "lobby":
        await message.reply_text(
            "⚠️ The game has not started yet!\n"
            "Press ▶️ Start Game and wait for the discussion phase."
        )
        return

    if phase == "voting":
        await message.reply_text(
            "🗳️ Voting is already active!"
        )
        return

    if phase != "discussion":
        await message.reply_text(
            f"⚠️ Unexpected game phase: {phase}\n"
            "Please cancel and create a new game."
        )
        return

    game["phase"] = "voting"
    game["votes"] = {}

    try:
        await edit_game(
            context,
            game,
            voting_text(game),
            voting_keyboard(game)
        )
        log.info(
            "VOTING STARTED: chat=%s host=%s players=%s",
            chat_id,
            user.id,
            len(game["players"])
        )
    except Exception:
        game["phase"] = "discussion"
        log.exception("Could not update voting message")
        await message.reply_text(
            "⚠️ I couldn't update the game message. "
            "Please check the bot's group permissions and try again."
        )


async def finish_game(context, game):
    counts = vote_counts(game)
    highest = max(counts.values())
    leaders = [
        pid for pid, count in counts.items()
        if count == highest
    ]

    result = "🏁 SPY GAME FINISHED\n\n"

    if len(leaders) == 1:
        result += (
            f"Most votes: {game['players'][leaders[0]]['name']}\n\n"
        )
    else:
        result += "🤝 Voting ended in a tie!\n\n"

    result += (
        f"🕵️ Actual Spy: {game['players'][game['spy']]['name']}\n"
        f"🔐 Secret character: {game['word']}\n\n"
    )

    if len(leaders) == 1 and leaders[0] == game["spy"]:
        result += "🎉 The players found the Spy!"
    else:
        result += "The players did not identify the Spy."

    await edit_game(context, game, result)
    GAMES.pop(game["chat"], None)


async def spy_callback(update, context):
    query = update.callback_query
    user = query.from_user

    game = (
        GAMES.get(query.message.chat_id)
        if query.message else None
    )

    if not game:
        await query.answer(
            "Game unavailable. It may have ended or restarted.",
            show_alert=True
        )
        return

    data = query.data

    if data == "spy:join":
        if game["phase"] != "lobby":
            await query.answer(
                "Game already started.",
                show_alert=True
            )
            return

        if user.id in game["players"]:
            await query.answer(
                "You already joined.",
                show_alert=True
            )
            return

        if len(game["players"]) >= 9:
            await query.answer(
                "Game is full.",
                show_alert=True
            )
            return

        try:
            await context.bot.send_message(
                user.id,
                "You joined the One Piece Spy Game. Wait for the host to start."
            )
        except Exception:
            await query.answer(
                "Open the bot privately and press Start first.",
                show_alert=True
            )
            return

        game["players"][user.id] = {"name": user.full_name}
        await query.answer("Joined!")

        await edit_game(
            context,
            game,
            lobby_text(game),
            lobby_keyboard()
        )
        return

    if data == "spy:start":
        if user.id != game["host"]:
            await query.answer(
                "Only the host can start.",
                show_alert=True
            )
            return

        if game["phase"] != "lobby":
            await query.answer("Game already started.")
            return

        if len(game["players"]) < 3:
            await query.answer(
                "At least 3 players are needed.",
                show_alert=True
            )
            return

        await query.answer("Starting game...")
        await begin_game(context, game)
        return

    if data == "spy:cancel":
        if user.id != game["host"]:
            await query.answer(
                "Only the host can cancel.",
                show_alert=True
            )
            return

        GAMES.pop(game["chat"], None)
        await query.answer("Cancelled.")

        await edit_game(
            context,
            game,
            "❌ Spy Game cancelled."
        )
        return

    if data.startswith("spy:vote:"):
        log.info(
            "VOTE BUTTON: chat=%s user=%s phase=%s data=%s",
            game["chat"],
            user.id,
            game.get("phase"),
            data
        )

        if game["phase"] != "voting":
            await query.answer(
                "Voting is not active.",
                show_alert=True
            )
            return

        if user.id not in game["players"]:
            await query.answer(
                "Only players can vote.",
                show_alert=True
            )
            return

        if user.id in game["votes"]:
            await query.answer(
                "You already voted.",
                show_alert=True
            )
            return

        try:
            target = int(data.split(":")[2])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid vote.",
                show_alert=True
            )
            return

        if target not in game["players"] or target == user.id:
            await query.answer(
                "You cannot vote for yourself.",
                show_alert=True
            )
            return

        game["votes"][user.id] = target
        await query.answer("Vote recorded!")

        if len(game["votes"]) == len(game["players"]):
            await finish_game(context, game)
        else:
            await edit_game(
                context,
                game,
                voting_text(game),
                voting_keyboard(game)
            )


# ==========================================
# DASHBOARD AND CALLBACKS
# ==========================================

async def show_dashboard(update, context):
    if update.effective_user.id != CAPTAIN_ID:
        await update.effective_message.reply_text(
            "Private captain control panel."
        )
        return

    await update.effective_message.reply_text(
        dashboard_text(),
        reply_markup=dashboard_keyboard()
    )


async def handle_callback(update, context):
    query = update.callback_query
    user = query.from_user
    action = query.data

    if action.startswith("spy:"):
        await spy_callback(update, context)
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
            "Business auto-replies, notifications, reports, "
            "group mentions and One Piece Spy Game."
        )
        return

    elif action == "how":
        await query.message.reply_text(
            "1. Set your status to Offline.\n"
            "2. Business chats receive an automatic reply.\n"
            "3. Notifications are sent privately to the captain.\n"
            "4. Visitors can report using the inline button.\n"
            "5. Use /spygame in a group to create a game.\n"
            "6. The host uses /vote after discussion."
        )
        return

    await query.message.edit_text(
        dashboard_text(),
        reply_markup=dashboard_keyboard()
    )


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

    user = message.from_user
    if not user or user.is_bot:
        return

    if message.chat.type == "private":
        text = message.text or ""

        if text.startswith("/start"):
            parts = text.split(maxsplit=1)
            payload = parts[1].strip() if len(parts) > 1 else ""

            if payload == "report":
                await start_report(update, context)
            elif user.id == CAPTAIN_ID:
                await show_dashboard(update, context)
            else:
                await message.reply_text(
                    "Welcome! This is Captain's Personal Secretary Bot."
                )
            return

        command = (
            text.split(maxsplit=1)[0].split("@")[0].lower()
            if text else ""
        )

        if command == "/id":
            await show_id(update, context)
            return

        if await receive_report(update, context):
            return

        if user.id != CAPTAIN_ID:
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

    if message.chat.type in ("group", "supergroup"):
        text = message.text or ""
        command = (
            text.split(maxsplit=1)[0].split("@")[0].lower()
            if text else ""
        )

        if command == "/spygame":
            await create_lobby(update, context)
            return

        if command == "/vote":
            await start_vote(update, context)
            return

        await handle_group_message(update, context)


def main():
    if not TOKEN:
        raise ValueError("BOT_TOKEN secret is missing.")

    if not CAPTAIN_ID:
        raise ValueError("CAPTAIN_ID secret is missing.")

    app = Application.builder().token(TOKEN).build()
    app.add_handler(TypeHandler(Update, route_update))

    log.info("Captain's Personal Secretary started.")

    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False
    )


if __name__ == "__main__":
    main()
