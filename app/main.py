import sys
import asyncio
from loguru import logger
from dotenv import load_dotenv
from settings import Settings
from core.bot import TradingBot

# Configure Loguru to stderr
logger.remove()
logger.add(sys.stderr, level="INFO")

async def main_async():
    logger.info("Initializing Trading Bot (Phase 2)...")
    load_dotenv()

    try:
        settings = Settings()
    except Exception as e:
        logger.error(f"Failed to load settings: {e}")
        return

    bot = TradingBot(settings)

    try:
        await bot.start()
    except KeyboardInterrupt:
        logger.info("Shutdown requested.")
        await bot.client.disconnect()
    except Exception as e:
        logger.critical(f"Fatal error: {e}")

def main():
    asyncio.run(main_async())

if __name__ == "__main__":
    main()
