from telethon import TelegramClient
from config.config import load_config
config = load_config()

client = TelegramClient("Telethon_UserBot", config.parser.api_id, config.parser.api_hash)

async def main():
    await client.start()
    print("OK, session saved")

client.loop.run_until_complete(main())