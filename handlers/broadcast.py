from aiogram import Router, types
from aiogram.filters import Command
from database import get_user_count
from utils import logger
from utils.permissions import is_owner

router = Router()


@router.message(Command("stats"))
async def stats(message: types.Message):
    if not is_owner(message.from_user.id):
        return
    count = get_user_count()
    await message.answer(f"Total subscribers: {count}")
    logger.info(f"Owner checked stats: {count} users")

