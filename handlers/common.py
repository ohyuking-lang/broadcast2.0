from enum import Enum
from aiogram import Router, types, F
from aiogram.filters import Command
from database import add_user
from utils import logger


class WelcomeButtonType(Enum):
    ADD_ASSISTANT = "➕ Add Assistant"
    LIST_ASSISTANTS = "📋 List Assistants"
    REMOVE_ASSISTANT = "❌ Remove Assistant"
    SET_AUTO_REPLY = "💬 Set Auto-Reply"
    START_BROADCAST = "📢 Start Broadcast"
    SHOW_STATS = "📊 Show Stats"


router = Router()


@router.message(Command("start"))
async def cmd_start(message: types.Message):
    add_user(
        user_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        last_name=message.from_user.last_name,
    )
    logger.info(f"User {message.from_user.id} subscribed")

    welcome_text = (
        "👋 Welcome to the Broadcast Bot!\n\n"
        "📋 Available Commands:\n"
        "- /add_assistant: Add a new userbot assistant\n"
        "- /list_assistants: List all assistants\n"
        "- /remove_assistant: Remove an assistant\n"
        "- /set_auto_reply: Set auto-reply for an assistant\n"
        "- /broadcast: Start a broadcast to groups\n"
        "- /stats: Show subscriber stats\n"
        "- /deploy: Deploy the bot to a VPS (owner only)"
    )

    # Create inline keyboard
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [
            types.InlineKeyboardButton(text=WelcomeButtonType.ADD_ASSISTANT.value, callback_data="add_assistant"),
            types.InlineKeyboardButton(text=WelcomeButtonType.LIST_ASSISTANTS.value, callback_data="list_assistants")
        ],
        [
            types.InlineKeyboardButton(text=WelcomeButtonType.REMOVE_ASSISTANT.value, callback_data="remove_assistant"),
            types.InlineKeyboardButton(text=WelcomeButtonType.SET_AUTO_REPLY.value, callback_data="set_auto_reply")
        ],
        [
            types.InlineKeyboardButton(text=WelcomeButtonType.START_BROADCAST.value, callback_data="broadcast"),
            types.InlineKeyboardButton(text=WelcomeButtonType.SHOW_STATS.value, callback_data="stats")
        ]
    ])

    await message.answer(welcome_text, reply_markup=keyboard)


@router.callback_query(F.data.in_({
    "add_assistant",
    "list_assistants",
    "remove_assistant",
    "set_auto_reply",
    "broadcast",
    "stats"
}))
async def handle_callback_query(callback: types.CallbackQuery):
    commands = {
        "add_assistant": "/add_assistant",
        "list_assistants": "/list_assistants",
        "remove_assistant": "/remove_assistant",
        "set_auto_reply": "/set_auto_reply",
        "broadcast": "/broadcast",
        "stats": "/stats"
    }

    await callback.message.answer(f"Use the command: {commands[callback.data]}")
    await callback.answer()





