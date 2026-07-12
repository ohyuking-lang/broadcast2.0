import asyncio
from pyrogram import Client
from pyrogram.errors import RPCError


async def test_session():
    # Replace with your test credentials!
    api_id = int(input("Enter API ID: "))
    api_hash = input("Enter API HASH: ")
    phone_number = input("Enter phone number (with country code): ")

    client = Client(
        name="test_session",
        api_id=api_id,
        api_hash=api_hash,
        in_memory=True
    )

    await client.connect()
    try:
        sent_code = await client.send_code(phone_number)
        print(f"Sent code with phone_code_hash: {sent_code.phone_code_hash}")
        code = input("Enter verification code: ")

        try:
            await client.sign_in(
                phone_number=phone_number,
                phone_code_hash=sent_code.phone_code_hash,
                phone_code=code
            )
        except RPCError as e:
            if "SESSION_PASSWORD_NEEDED" in str(e):
                password = input("2FA password needed, enter it: ")
                await client.check_password(password)

        session_string = await client.export_session_string()
        print("Session string generated successfully!")
        print("=" * 50)
        print(session_string)
        print("=" * 50)
        await client.disconnect()
    except Exception as e:
        print(f"Error: {e}")
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(test_session())

