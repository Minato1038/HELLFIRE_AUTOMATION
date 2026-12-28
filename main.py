
import os
import json
import logging
import random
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


CHAT_HISTORY = defaultdict(list)
LAST_REPLY = {}
REPORTS = []
PENDING_REPORTS = {}


# ==========================================
# ONE PIECE SPY GAME WORD BANK
# ==========================================

SPY_WORDS = [
    "Monkey D. Luffy", "Roronoa Zoro", "Nami",
    "Usopp", "Sanji", "Tony Tony Chopper",
    "Nico Robin", "Franky", "Brook", "Jinbe",
    "Portgas D. Ace", "Sabo", "Shanks",
    "Dracule Mihawk", "Buggy", "Trafalgar Law",
    "Eustass Kid", "Killer", "Boa Hancock",
    "Silvers Rayleigh", "Gol D. Roger",
    "Edward Newgate", "Marco", "Jozu",
    "Vista", "Yamato", "Kozuki Oden",
    "Kozuki Momonosuke", "Kinemon", "Kiku",
    "Raizo", "Denjiro", "Ashura Doji",
    "Inuarashi", "Nekomamushi", "Pedro",
    "Carrot", "Perona", "Gecko Moria",
    "Donquixote Doflamingo", "Corazon",
    "Bartholomew Kuma", "Jewelry Bonney",
    "Basil Hawkins", "X Drake", "Scratchmen Apoo",
    "Capone Bege", "Urouge", "Koby",
    "Helmeppo", "Smoker", "Tashigi",
    "Monkey D. Garp", "Monkey D. Dragon",
    "Sengoku", "Akainu", "Aokiji",
    "Kizaru", "Fujitora", "Ryokugyu",
    "Rob Lucci", "Kaku", "Stussy",
    "Spandam", "Kalifa", "Blueno",
    "Jabra", "Kumadori", "Fukuro",
    "Enel", "Wyper", "Gan Fall",
    "Vivi", "Nefertari Cobra", "Pell",
    "Chaka", "Crocodile", "Mr. 1",
    "Miss Doublefinger", "Bon Clay", "Daz Bones",
    "Mr. 3", "Miss Goldenweek", "Mr. 5",
    "Miss Valentine", "Hina", "Jango",
    "Fullbody", "Arlong", "Hatchan",
    "Kuro", "Don Krieg", "Gin",
    "Bellamy", "Sarquiss", "Foxy",
    "Iceburg", "Paulie", "Tom",
    "Kokoro", "Chimney", "Wapol",
    "Dalton", "Dr. Hiriluk", "Dr. Kureha",
    "Robson", "Calgara", "Noland",
    "Mont Blanc Cricket", "Shirahoshi",
    "Fukaboshi", "Neptune", "Fisher Tiger",
    "Queen Otohime", "Hody Jones", "Vander Decken",
    "Caesar Clown", "Vergo", "Monet",
    "Trebol", "Diamante", "Pica",
    "Sugar", "Baby 5", "Senor Pink",
    "Bartolomeo", "Cavendish", "Sai",
    "Leo", "Hajrudin", "Ideo",
    "Orlumbus", "Don Chinjao", "Rebecca",
    "Kyros", "Viola", "Riku Doldo",
    "Charlotte Linlin", "Charlotte Katakuri",
    "Charlotte Smoothie", "Charlotte Cracker",
    "Charlotte Pudding", "Charlotte Perospero",
    "Charlotte Brulee", "Charlotte Oven",
    "Charlotte Daifuku", "Charlotte Flampe",
    "King", "Queen", "Jack", "Who's-Who",
    "Black Maria", "Ulti", "Page One",
    "Sasaki", "Kaido", "Big Mom",
    "King Neptune", "Kanjuro", "Kurozumi Orochi",
    "Kurozumi Higurashi", "Kurozumi Semimaru",
    "Imu", "Figarland Garling", "Saint Saturn",
    "Saint Mars", "Saint Warcury", "Saint Ju Peter",
    "Saint Shepherd Sommers", "Saint Killingham",
    "Vegapunk", "Shaka", "Lilith", "Edison",
    "Pythagoras", "Atlas", "York",
    "Bonney", "Sentomaru", "S-Hawk",
    "S-Snake", "S-Bear", "S-Shark",
    "Kalgara", "Bepo", "Shachi",
    "Penguin", "Jean Bart", "Benn Beckman",
    "Lucky Roux", "Yasopp", "Hongo",
    "Building Snake", "Limejuice", "Bonk Punch",
    "Monster", "Dorry", "Brogy",
    "Gerd", "Road", "Goldberg", "Stansen",
    "Jarul", "Loki", "Saul", "Harald",
    "Ginny", "Clapp",
]


# ==========================================
# SPY GAME DATA
# ==========================================

SPY_GAMES = {}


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
# SECRETARY DASHBOARD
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


async def visitor_keyboard(bot):
    bot_info = await bot.get_me()

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🚩 Report to Bot",
                url=f"https://t.me/{bot_info.username}?start=report"
            )
        ]
    ])


# ==========================================
# NOTIFICATIONS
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
        "username": user.username,
        "id": user.id,
        "chat_id": chat_id,
        "text": text,
        "time": received
    })

    CHAT_HISTORY[user.id] = CHAT_HISTORY[user.id][-100:]


# ==========================================
# TELEGRAM BUSINESS MESSAGES
# ==========================================

async def handle_business_message(update, context):
    message = update.business_message

    if not message or message.chat.type != "private":
        return

    user = message.from_user

    if not user or user.is_bot or user.id == CAPTAIN_ID:
        return

    connection_id = message.business_connection_id

    if not connection_id:
        logger.error("Business message has no connection ID.")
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
        "🔔 SECRETARY ALERT\n\n"
        f"👤 Sender: {user.full_name}\n"
        f"🔗 Username: @{user.username if user.username else 'Not available'}\n"
        f"🆔 Telegram ID: {user.id}\n"
        f"🕒 Message time: {received}\n"
        f"🌙 Captain offline since: "
        f"{STATE['offline_since'] or 'Not set'}\n\n"
        f"💬 Message:\n{content}"
    )

    await notify_captain(context, notification)

    if STATE["online"]:
        return

    previous = LAST_REPLY.get(user.id)
    now = current_time()

    if previous and (
        now - previous
    ).total_seconds() < COOLDOWN_SECONDS:
        return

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
        keyboard = await visitor_keyboard(context.bot)

        # Reply through the original Business connection.
        await message.reply_text(
            reply,
            reply_markup=keyboard,
            business_connection_id=connection_id
        )

        # Apply cooldown only after successful delivery.
        LAST_REPLY[user.id] = now

        logger.info(
            "Business auto-reply sent successfully to %s",
            user.id
        )

    except Exception:
        logger.exception(
            "Business auto-reply failed for user %s",
            user.id
        )


# ==========================================
# REPORT SYSTEM
# ==========================================

async def start_report(update, context):
    user = update.effective_user
    message = update.effective_message

    if not user or user.is_bot:
        return

    PENDING_REPORTS[user.id] = {
        "started": current_time(),
        "name": user.full_name,
        "username": user.username,
        "id": user.id,
    }

    await message.reply_text(
        "📝 Please type your report below.\n\n"
        "Your report will be sent privately to the captain.\n\n"
        "You have 15 minutes to submit it.\n\n"
        "Send /cancel if you want to cancel."
    )


async def receive_report(update, context):
    message = update.effective_message
    user = update.effective_user

    if not message or not user:
        return False

    pending = PENDING_REPORTS.get(user.id)

    if not pending:
        return False

    if (
        message.text
        and message.text.strip().split()[0].split("@")[0] == "/cancel"
    ):
        PENDING_REPORTS.pop(user.id, None)
        await message.reply_text(
            "❌ Your report has been cancelled."
        )
        return True

    elapsed = (
        current_time() - pending["started"]
    ).total_seconds()

    if elapsed > REPORT_WAIT_SECONDS:
        PENDING_REPORTS.pop(user.id, None)

        await message.reply_text(
            "⌛ Your report session has expired.\n\n"
            "Tap Report to Bot again to start a new report."
        )
        return True

    report_text = (
        message.text
        or message.caption
        or ""
    ).strip()

    if not report_text:
        await message.reply_text(
            "Please send your report as text."
        )
        return True

    received = get_message_time(message)

    username = (
        "@" + user.username
        if user.username
        else "Not available"
    )

    report = (
        "🚩 NEW REPORT RECEIVED\n\n"
        f"👤 Sender: {user.full_name}\n"
        f"🔗 Username: {username}\n"
        f"🆔 Telegram ID: {user.id}\n"
        f"🕒 Report time: {received}\n\n"
        f"📝 Report:\n{report_text}"
    )

    delivered = await send_report_to_captain(
        context,
        report
    )

    PENDING_REPORTS.pop(user.id, None)

    if delivered:
        REPORTS.append(report)
        await message.reply_text(
            "✅ Your report has been sent successfully.\n\n"
            "Thank you for contacting us."
        )
    else:
        await message.reply_text(
            "⚠️ Sorry, your report could not be delivered.\n"
            "Please try again later."
        )

    return True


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
        "group",
        "supergroup"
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
        f"🔗 Username: @{user.username if user.username else 'Not available'}\n"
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

    if previous and (
        now - previous
    ).total_seconds() < COOLDOWN_SECONDS:
        return

    LAST_REPLY[user.id] = now

    await message.reply_text(
        "🌙 My master is currently offline. Please message him later.",
        do_quote=True
    )


# ==========================================
# BUSINESS CONNECTION
# ==========================================

async def handle_connection(update):
    connection = update.business_connection

    if not connection or connection.user.id != CAPTAIN_ID:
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
# SPY GAME LOBBY
# ==========================================

def spy_lobby_text(game):
    player_lines = [
        f"{index}. {player['name']}"
        for index, player in enumerate(
            game["players"].values(),
            start=1
        )
    ]

    player_list = (
        "\n".join(player_lines)
        if player_lines
        else "No players yet."
    )

    return (
        "🏴‍☠️ ONE PIECE SPY GAME\n\n"
        f"👥 Players: {len(game['players'])}/9\n\n"
        f"{player_list}\n\n"
        "Join using the button below.\n"
        "At least 3 players are required."
    )


def spy_lobby_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "➕ Join Game",
                callback_data="spy:join"
            )
        ],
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


async def start_spy_lobby(update, context):
    message = update.message
    host = message.from_user
    chat_id = message.chat_id

    if chat_id in SPY_GAMES:
        await message.reply_text(
            "⚠️ A Spy Game is already active in this group."
        )
        return

    game = {
        "host_id": host.id,
        "chat_id": chat_id,
        "players": {},
        "votes": {},
        "phase": "lobby",
        "word": None,
        "spy_id": None,
        "message_id": None,
    }

    # Host must be able to receive private messages.
    try:
        await context.bot.send_message(
            chat_id=host.id,
            text=(
                "You created a Spy Game. "
                "Your private role will arrive when the game starts."
            )
        )
    except Exception:
        await message.reply_text(
            "⚠️ First open the bot privately and press Start. "
            "Then create the game again."
        )
        return

    game["players"][host.id] = {
        "name": host.full_name
    }

    sent = await message.reply_text(
        spy_lobby_text(game),
        reply_markup=spy_lobby_keyboard()
    )

    game["message_id"] = sent.message_id
    SPY_GAMES[chat_id] = game

    logger.info(
        "Spy Game lobby created in group %s",
        chat_id
    )


async def update_spy_lobby(context, game):
    await context.bot.edit_message_text(
        chat_id=game["chat_id"],
        message_id=game["message_id"],
        text=spy_lobby_text(game),
        reply_markup=spy_lobby_keyboard()
    )


# ==========================================
# SPY GAME VOTING
# ==========================================

def voting_keyboard(players):
    buttons = []

    for player_id, player in players.items():
        buttons.append([
            InlineKeyboardButton(
                f"🗳️ {player['name']}",
                callback_data=f"spy:vote:{player_id}"
            )
        ])

    return InlineKeyboardMarkup(buttons)


def voting_text(game):
    lines = []

    for player_id, player in game["players"].items():
        count = sum(
            1
            for target in game["votes"].values()
            if target == player_id
        )

        lines.append(
            f"👤 {player['name']}: {count} vote(s)"
        )

    return (
        "🗳️ ONE PIECE SPY GAME — VOTING\n\n"
        f"Votes received: {len(game['votes'])}/"
        f"{len(game['players'])}\n\n"
        + "\n".join(lines)
    )


# ==========================================
# START GAME AND SEND PRIVATE ROLES
# ==========================================

async def begin_spy_game(context, game):
    players = game["players"]

    if len(players) < 3:
        return False

    player_ids = list(players.keys())
    spy_id = random.choice(player_ids)
    word = random.choice(SPY_WORDS)

    # Check that every player can receive private messages.
    for player_id in player_ids:
        try:
            await context.bot.send_chat_action(
                chat_id=player_id,
                action="typing"
            )
        except Exception:
            await context.bot.edit_message_text(
                chat_id=game["chat_id"],
                message_id=game["message_id"],
                text=(
                    "⚠️ GAME CANCELLED\n\n"
                    "One or more players cannot receive private "
                    "messages.\n"
                    "Everyone must open the bot and press Start."
                )
            )

            SPY_GAMES.pop(game["chat_id"], None)
            return False

    game["spy_id"] = spy_id
    game["word"] = word

    for player_id, player in players.items():
        try:
            if player_id == spy_id:
                role_text = (
                    "🕵️ YOU ARE THE SPY!\n\n"
                    "You do not know the secret character.\n\n"
                    "Listen to the clues and try to discover "
                    "which One Piece character everyone is discussing."
                )
            else:
                role_text = (
                    "🏴‍☠️ ONE PIECE SPY GAME\n\n"
                    "🔐 YOUR SECRET CHARACTER:\n\n"
                    f"⭐ {word}\n\n"
                    "You are NOT the Spy.\n"
                    "Give clues without saying the character's name."
                )

            await context.bot.send_message(
                chat_id=player_id,
                text=role_text
            )

        except Exception:
            logger.exception(
                "Role DM failed for %s",
                player_id
            )

            await context.bot.edit_message_text(
                chat_id=game["chat_id"],
                message_id=game["message_id"],
                text=(
                    "⚠️ Game cancelled because a private "
                    "role message failed."
                )
            )

            SPY_GAMES.pop(game["chat_id"], None)
            return False

    game["phase"] = "discussion"
    game["votes"] = {}

    await context.bot.edit_message_text(
        chat_id=game["chat_id"],
        message_id=game["message_id"],
        text=(
            "🎭 ONE PIECE SPY GAME — DISCUSSION\n\n"
            "✅ Everyone has received their secret role.\n\n"
            "💬 Discuss and give clues about your character.\n"
            "🕵️ Find out who the Spy is!\n\n"
            "⏳ When discussion is finished, the host sends:\n\n"
            "/vote\n\n"
            "Voting will then begin."
        )
    )

    return True


# ==========================================
# /VOTE COMMAND
# ==========================================

async def start_voting(update, context):
    message = update.effective_message
    user = update.effective_user
    chat_id = update.effective_chat.id

    game = SPY_GAMES.get(chat_id)

    if not game:
        await message.reply_text(
            "❌ No active Spy Game."
        )
        return

    if user.id != game["host_id"]:
        await message.reply_text(
            "Only the game host can start voting."
        )
        return

    if game["phase"] != "discussion":
        await message.reply_text(
            "Voting cannot be started right now."
        )
        return

    game["phase"] = "voting"
    game["votes"] = {}

    await context.bot.edit_message_text(
        chat_id=chat_id,
        message_id=game["message_id"],
        text=voting_text(game),
        reply_markup=voting_keyboard(game["players"])
    )


# ==========================================
# FINISH GAME
# ==========================================

async def finish_spy_game(context, game):
    votes = game["votes"]
    players = game["players"]
    spy_id = game["spy_id"]

    counts = {}

    for target_id in votes.values():
        counts[target_id] = counts.get(target_id, 0) + 1

    highest = max(counts.values()) if counts else 0

    winners = [
        player_id
        for player_id, count in counts.items()
        if count == highest
    ]

    result = (
        "🏁 ONE PIECE SPY GAME FINISHED\n\n"
    )

    if len(winners) == 1:
        voted_id = winners[0]
        result += (
            f"🗳️ Most votes: {players[voted_id]['name']}\n\n"
        )
    else:
        result += "🤝 The voting ended in a tie!\n\n"

    result += (
        "🕵️ THE ACTUAL SPY WAS:\n"
        f"{players[spy_id]['name']}\n\n"
        f"🔐 SECRET CHARACTER:\n{game['word']}\n\n"
    )

    if len(winners) == 1 and winners[0] == spy_id:
        result += "🎉 The players found the Spy!"
    else:
        result += (
            "The players did not correctly identify the Spy."
        )

    await context.bot.edit_message_text(
        chat_id=game["chat_id"],
        message_id=game["message_id"],
        text=result
    )

    SPY_GAMES.pop(game["chat_id"], None)


# ==========================================
# SPY CALLBACKS
# ==========================================

async def handle_spy_callback(update, context):
    query = update.callback_query
    message = query.message
    user = query.from_user
    data = query.data

    if not message:
        await query.answer(
            "Game unavailable.",
            show_alert=True
        )
        return

    chat_id = message.chat_id
    game = SPY_GAMES.get(chat_id)

    if not game:
        await query.answer(
            "This game has ended.",
            show_alert=True
        )
        return

    if data == "spy:join":
        if game["phase"] != "lobby":
            await query.answer(
                "The game has already started.",
                show_alert=True
            )
            return

        if user.id in game["players"]:
            await query.answer(
                "You already joined!",
                show_alert=True
            )
            return

        if len(game["players"]) >= 9:
            await query.answer(
                "The game is full!",
                show_alert=True
            )
            return

        try:
            await context.bot.send_message(
                chat_id=user.id,
                text=(
                    "✅ You joined the One Piece Spy Game!\n\n"
                    "Wait for the host to start."
                )
            )
        except Exception:
            await query.answer(
                "Open the bot privately and press Start first.",
                show_alert=True
            )
            return

        game["players"][user.id] = {
            "name": user.full_name
        }

        await query.answer("You joined!")
        await update_spy_lobby(context, game)
        return

    if data == "spy:start":
        if user.id != game["host_id"]:
            await query.answer(
                "Only the host can start.",
                show_alert=True
            )
            return

        if game["phase"] != "lobby":
            await query.answer(
                "Already started."
            )
            return

        if len(game["players"]) < 3:
            await query.answer(
                "At least 3 players are needed.",
                show_alert=True
            )
            return

        await query.answer("Starting...")
        await begin_spy_game(context, game)
        return

    if data == "spy:cancel":
        if user.id != game["host_id"]:
            await query.answer(
                "Only the host can cancel.",
                show_alert=True
            )
            return

        SPY_GAMES.pop(chat_id, None)

        await query.answer("Cancelled.")

        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=game["message_id"],
            text="❌ The Spy Game has been cancelled."
        )
        return

    if data.startswith("spy:vote:"):
        if game["phase"] != "voting":
            await query.answer(
                "Voting is not active.",
                show_alert=True
            )
            return

        if user.id not in game["players"]:
            await query.answer(
                "Only joined players can vote.",
                show_alert=True
            )
            return

        if user.id in game["votes"]:
            await query.answer(
                "You have already voted!",
                show_alert=True
            )
            return

        try:
            target_id = int(data.split(":")[2])
        except (IndexError, ValueError):
            await query.answer(
                "Invalid vote.",
                show_alert=True
            )
            return

        if target_id not in game["players"]:
            await query.answer(
                "Invalid player.",
                show_alert=True
            )
            return

        if target_id == user.id:
            await query.answer(
                "You cannot vote for yourself!",
                show_alert=True
            )
            return

        game["votes"][user.id] = target_id

        await query.answer("Vote recorded!")

        if len(game["votes"]) >= len(game["players"]):
            await finish_spy_game(context, game)
        else:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=game["message_id"],
                text=voting_text(game),
                reply_markup=voting_keyboard(game["players"])
            )


# ==========================================
# SECRETARY BUTTONS
# ==========================================

async def handle_buttons(update, context):
    query = update.callback_query
    user = query.from_user
    action = query.data

    if action.startswith("spy:"):
        await handle_spy_callback(update, context)
        return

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

    elif action == "history":
        if not CHAT_HISTORY:
            await query.message.reply_text(
                "📨 No temporary chat history available."
            )
            return

        keyboard = []

        for sender_id, messages in list(CHAT_HISTORY.items())[-20:]:
            keyboard.append([
                InlineKeyboardButton(
                    f"👤 {messages[-1]['name']} ({sender_id})",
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
            username = (
                "@" + item["username"]
                if item["username"]
                else "No username"
            )

            lines.append(
                f"[{item['time']}] {item['name']} "
                f"({username}): {item['text']}"
            )

        await query.message.reply_text(
            "\n".join(lines)
        )
        return

    elif action == "reports":
        await query.message.reply_text(
            "🚩 REPORT MASTER\n\n" +
            (
                "\n\n".join(REPORTS[-10:])
                if REPORTS
                else "No reports yet."
            )
        )
        return

    elif action == "about":
        await query.message.reply_text(
            "🤖 CAPTAIN'S PERSONAL SECRETARY\n\n"
            "Personal Telegram Business assistant with "
            "manual availability, automatic replies, "
            "group mention responses, reports and temporary history."
        )
        return

    elif action == "how":
        await query.message.reply_text(
            "⚙️ HOW IT WORKS\n\n"
            "1. Use the OFFLINE button.\n"
            "2. Private incoming messages receive an automatic reply.\n"
            "3. The captain receives private notifications.\n"
            "4. Group mentions receive an offline response.\n"
            "5. Repeated replies are limited to once per 10 minutes.\n"
            "6. Visitors can report through the bot's private chat.\n"
            "7. Temporary history clears when the program restarts."
        )
        return

    await query.message.edit_text(
        dashboard_text(),
        reply_markup=dashboard_keyboard()
    )


# ==========================================
# MAIN UPDATE ROUTER
# ==========================================

async def route_update(update, context):
    logger.info("UPDATE RECEIVED")

    if update.business_connection:
        await handle_connection(update)
        return

    if update.callback_query:
        await handle_buttons(update, context)
        return

    if update.business_message:
        await handle_business_message(update, context)
        return

    if update.message:
        message = update.message

        if message.chat.type == "private":
            if (
                message.text
                and message.text.startswith("/start")
            ):
                parts = message.text.split(maxsplit=1)
                payload = (
                    parts[1].strip()
                    if len(parts) > 1
                    else ""
                )

                if payload == "report":
                    await start_report(update, context)
                    return

                if message.from_user.id == CAPTAIN_ID:
                    await show_dashboard(update, context)
                else:
                    await message.reply_text(
                        "Welcome! This is Captain's Personal Secretary Bot."
                    )
                return

            if message.text:
                command = (
                    message.text.split()[0]
                    .split("@")[0]
                    .lower()
                )

                if command == "/id":
                    await show_id(update, context)
                    return

            if await receive_report(update, context):
                return

        elif message.chat.type in ("group", "supergroup"):
            logger.info(
                "GROUP MESSAGE: %s",
                message.text
            )

            if message.text:
                command = (
                    message.text.split()[0]
                    .split("@")[0]
                    .lower()
                )

                if command == "/spygame":
                    await start_spy_lobby(update, context)
                    return

                if command == "/vote":
                    await start_voting(update, context)
                    return

            await handle_group_message(update, context)


# ==========================================
# START BOT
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

    logger.info(
        "Captain's Personal Secretary started."
    )

    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False
    )


if __name__ == "__main__":
    main()
