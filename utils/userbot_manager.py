import asyncio
from enum import Enum
from typing import Dict, Any, Optional, List
from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from pyrogram.enums import ChatType
from database import get_all_assistants, set_assistant_auto_reply
from utils import logger


class ButtonType(Enum):
    PRIMARY = "🔵 Primary"
    DANGER = "🔴 Danger"
    SUCCESS = "🟢 Success"
    WARNING = "🟡 Warning"


class UserbotManager:
    def __init__(self):
        self.userbots: Dict[int, Client] = {}

    async def load_all_assistants(self):
        assistants = get_all_assistants()
        for assistant in assistants:
            await self.start_userbot(assistant)

    async def start_userbot(self, assistant: Dict[str, Any]) -> bool:
        try:
            userbot = Client(
                name=f"assistant_{assistant['user_id']}",
                api_id=assistant['api_id'],
                api_hash=assistant['api_hash'],
                session_string=assistant['session_string'],
                in_memory=True
            )

            self._register_userbot_handlers(userbot, assistant)

            await userbot.start()
            self.userbots[assistant['user_id']] = userbot
            logger.info(f"Userbot {assistant['user_id']} started successfully")
            return True
        except Exception as e:
            logger.error(f"Failed to start userbot {assistant['user_id']}: {e}")
            return False

    def _register_userbot_handlers(self, userbot: Client, assistant: Dict[str, Any]):
        @userbot.on_message(filters.chat(ChatType.PRIVATE) & ~filters.me)
        async def auto_reply_handler(client: Client, message: Message):
            if assistant.get('auto_reply_message'):
                keyboard = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(ButtonType.PRIMARY.value, callback_data="primary"),
                        InlineKeyboardButton(ButtonType.DANGER.value, callback_data="danger")
                    ],
                    [
                        InlineKeyboardButton(ButtonType.SUCCESS.value, callback_data="success"),
                        InlineKeyboardButton(ButtonType.WARNING.value, callback_data="warning")
                    ]
                ])
                await message.reply_text(
                    text=assistant['auto_reply_message'],
                    reply_markup=keyboard
                )

    async def stop_userbot(self, user_id: int):
        if user_id in self.userbots:
            await self.userbots[user_id].stop()
            del self.userbots[user_id]
            logger.info(f"Userbot {user_id} stopped")

    async def stop_all(self):
        for user_id in list(self.userbots.keys()):
            await self.stop_userbot(user_id)

    def get_all_userbots(self) -> List[Client]:
        return list(self.userbots.values())


userbot_manager = UserbotManager()
