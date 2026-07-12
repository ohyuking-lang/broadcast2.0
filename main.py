import asyncio
import signal
import sys
from aiogram import Bot, Dispatcher
from config import settings
from database import init_db
from handlers import common, broadcast, assistants
from utils import logger, userbot_manager


async def main():
    init_db()
    logger.info("Database initialized")

    # Load all assistants
    await userbot_manager.load_all_assistants()
    logger.info("Assistants loaded")

    bot = Bot(token=settings.BOT_TOKEN)
    dp = Dispatcher()



    dp.include_router(common.router)
    dp.include_router(assistants.router)
    dp.include_router(broadcast.router)

    # Setup signal handlers for graceful shutdown
    def signal_handler():
        logger.info("Received exit signal, shutting down...")
        asyncio.create_task(shutdown())

    for sig in [signal.SIGINT, signal.SIGTERM]:
        asyncio.get_running_loop().add_signal_handler(sig, signal_handler)

    logger.info("Bot starting...")
    await dp.start_polling(bot)


async def shutdown():
    await userbot_manager.stop_all()
    logger.info("All userbots stopped")
    sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
