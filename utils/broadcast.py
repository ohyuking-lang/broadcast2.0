import asyncio
from typing import List, Optional, Union
from aiogram import Bot
from aiogram.types import Message
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError, TelegramRetryAfter
from pyrogram import Client
from pyrogram.errors import FloodWait, RPCError
from pyrogram.enums import ChatType
from database import get_all_users, remove_user, get_all_assistants
from utils import logger, userbot_manager


async def send_message_with_userbot(userbot: Client, chat_id: Union[int, str], aiogram_message: Message) -> bool:
    try:
        if aiogram_message.text:
            await userbot.send_message(chat_id=chat_id, text=aiogram_message.text)
        elif aiogram_message.photo:
            # For simplicity, we'll handle text first. You can expand this to other media types
            await userbot.send_message(chat_id=chat_id, text=aiogram_message.caption or "Photo")
        return True
    except FloodWait as e:
        logger.warning(f"Rate limit hit, waiting {e.value} seconds")
        await asyncio.sleep(e.value)
        return await send_message_with_userbot(userbot, chat_id, aiogram_message)
    except RPCError as e:
        logger.error(f"Failed to send message to {chat_id}: {e}")
        return False


async def broadcast_message(
    bot: Bot,
    message: Message,
    admin_chat_id: int
) -> dict:
    userbots = userbot_manager.get_all_userbots()
    if not userbots:
        await bot.send_message(admin_chat_id, "No userbots available! Add one first!")
        return {"total": 0, "success": 0, "failed": 0}

    # Get all groups that the userbots are in (we'll use first userbot for this example)
    # You can modify this to collect groups from all userbots
    userbot = userbots[0]
    dialogs = []
    async for dialog in userbot.get_dialogs():
        if dialog.chat.type in [ChatType.GROUP, ChatType.SUPERGROUP]:
            dialogs.append(dialog.chat.id)

    total = len(dialogs)
    success = 0
    failed = 0

    logger.info(f"Starting broadcast to {total} groups")

    progress_msg = await bot.send_message(
        chat_id=admin_chat_id,
        text=f"Starting broadcast to {total} groups..."
    )

    for index, chat_id in enumerate(dialogs):
        if await send_message_with_userbot(userbot, chat_id, message):
            success += 1
        else:
            failed += 1

        if (index + 1) % 10 == 0 or index == total - 1:
            await progress_msg.edit_text(
                text=f"Broadcast progress: {index + 1}/{total}\n"
                     f"Success: {success}\n"
                     f"Failed: {failed}"
            )

        await asyncio.sleep(0.5)  # Slow down to avoid hitting limits

    report = {
        "total": total,
        "success": success,
        "failed": failed
    }

    logger.info(f"Broadcast completed: {report}")
    return report
