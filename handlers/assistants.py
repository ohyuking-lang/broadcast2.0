import asyncio
from aiogram import Router, types, F, Bot
from aiogram.filters import Command, StateFilter
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from database import add_assistant, set_assistant_auto_reply, get_all_assistants, remove_assistant
from utils import logger, userbot_manager, add_session_string
from utils.permissions import is_owner
from pyrogram import Client
from pyrogram.errors import RPCError


router = Router()


def cleanup_temp_session(phone_number: str):
    import os
    # Clean phone number of special characters for filename safety
    clean_phone = phone_number.replace("+", "").replace(" ", "")
    for ext in ["", "-journal"]:
        file_path = f"temp_{clean_phone}.session{ext}"
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
                logger.info(f"Cleaned up temp session file: {file_path}")
            except Exception as e:
                logger.error(f"Error removing temp session file {file_path}: {e}")


async def cleanup_temp_client(state: FSMContext):
    data = await state.get_data()
    
    # Cancel keepalive task
    if 'keep_alive_task' in data:
        try:
            data['keep_alive_task'].cancel()
            logger.info("Cancelled keepalive task")
        except Exception as e:
            logger.error(f"Error cancelling keepalive task: {e}")
            
    # Disconnect client
    if 'temp_client' in data:
        try:
            await data['temp_client'].disconnect()
            logger.info("Disconnected temporary client")
        except Exception as e:
            logger.error(f"Error disconnecting temporary client: {e}")
            
    # Delete session files
    if 'phone_number' in data:
        cleanup_temp_session(data['phone_number'])


async def keep_alive_task(client: Client):
    from pyrogram.raw.functions import Ping
    try:
        while True:
            await client.invoke(Ping(ping_id=0))
            await asyncio.sleep(4)
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.error(f"Error in keep_alive_task: {e}")




class AddAssistantStates(StatesGroup):
    choosing_method = State()
    waiting_for_api_id = State()
    confirming_api_id = State()
    waiting_for_api_hash = State()
    confirming_api_hash = State()
    waiting_for_phone_number = State()
    confirming_phone_number = State()
    waiting_for_code = State()
    waiting_for_password = State()
    waiting_for_session_string = State()
    waiting_for_paste_api_id = State()
    waiting_for_paste_api_hash = State()
    waiting_for_auto_reply = State()



class SetAutoReplyStates(StatesGroup):
    waiting_for_assistant_id = State()
    waiting_for_message = State()


class BroadcastStates(StatesGroup):
    selecting_assistant = State()
    waiting_for_message = State()


@router.message(Command("add_assistant"))
async def cmd_add_assistant(message: types.Message, state: FSMContext):
    if not is_owner(message.from_user.id):
        return
    import logging
    logger = logging.getLogger("broadcast_bot")
    logger.info("cmd_add_assistant CALLED!")
    # Ask user which method to use
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🔄 Auto-generate session", callback_data="method_auto")],
        [types.InlineKeyboardButton(text="📋 Paste session string", callback_data="method_paste")]
    ])
    await message.answer(
        "How would you like to add the assistant?\n"
        "Choose an option below:",
        reply_markup=keyboard
    )
    await state.set_state(AddAssistantStates.choosing_method)


@router.callback_query(StateFilter(AddAssistantStates.choosing_method))
async def handle_method_choice(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    choice = callback.data
    if choice == "method_auto":
        await callback.message.edit_text("Okay! Let's auto-generate the session!\nPlease send your API ID (get from my.telegram.org):")
        await state.set_state(AddAssistantStates.waiting_for_api_id)
    elif choice == "method_paste":
        await callback.message.edit_text(
            "Okay! Please send your pre-generated Pyrogram session string!\n"
            "(You can use the test_pyrogram.py script to generate it!)"
        )
        await state.set_state(AddAssistantStates.waiting_for_session_string)


@router.message(StateFilter(AddAssistantStates.waiting_for_session_string))
async def process_session_string(message: types.Message, state: FSMContext):
    session_string = message.text.strip()
    logger.info("Received session string from user")
    await state.update_data(session_string=session_string)
    await message.answer("Please send the API ID for this session (integer):")
    await state.set_state(AddAssistantStates.waiting_for_paste_api_id)


@router.message(StateFilter(AddAssistantStates.waiting_for_paste_api_id))
async def process_paste_api_id(message: types.Message, state: FSMContext):
    try:
        api_id = int(message.text.strip())
        await state.update_data(api_id=api_id)
        await message.answer("Please send the API Hash for this session:")
        await state.set_state(AddAssistantStates.waiting_for_paste_api_hash)
    except ValueError:
        await message.answer("Please enter a valid number for API ID!")


@router.message(StateFilter(AddAssistantStates.waiting_for_paste_api_hash))
async def process_paste_api_hash(message: types.Message, state: FSMContext):
    api_hash = message.text.strip()
    data = await state.get_data()
    session_string = data['session_string']
    api_id = data['api_id']

    await message.answer("Verifying the session string...")

    try:
        temp_client = Client(
            name="temp_paste",
            api_id=api_id,
            api_hash=api_hash,
            session_string=session_string,
            in_memory=True
        )
        await temp_client.connect()
        me = await temp_client.get_me()
        await temp_client.disconnect()

        await state.update_data(
            api_hash=api_hash,
            user_id=me.id,
            username=me.username,
            first_name=me.first_name,
            last_name=me.last_name
        )

        await message.answer(
            "Great! Now, please set an auto-reply message for this assistant\n"
            "(when someone messages this assistant account, this is what they'll get)\n"
            "Send 'none' if you don't want an auto-reply:"
        )
        await state.set_state(AddAssistantStates.waiting_for_auto_reply)
    except Exception as e:
        await message.answer(f"Failed to connect using the provided session string: {e}")
        await state.clear()


@router.message(StateFilter(AddAssistantStates.waiting_for_auto_reply))
async def process_auto_reply(message: types.Message, state: FSMContext):
    auto_reply = message.text.strip()
    data = await state.get_data()

    user_id = data['user_id']
    api_id = data['api_id']
    api_hash = data['api_hash']
    session_string = data['session_string']

    try:
        # Add to database
        add_assistant(
            user_id=user_id,
            api_id=api_id,
            api_hash=api_hash,
            session_string=session_string
        )

        # If auto-reply is set
        if auto_reply.lower() != "none":
            set_assistant_auto_reply(user_id, auto_reply)

        # Save to .env
        session_key = add_session_string(user_id, session_string)

        # Start userbot
        await userbot_manager.start_userbot({
            "user_id": user_id,
            "api_id": api_id,
            "api_hash": api_hash,
            "session_string": session_string,
            "auto_reply_message": auto_reply if auto_reply.lower() != "none" else None
        })

        text = (
            f"✅ Assistant added successfully!\n\n"
            f"📋 Details:\n"
            f"• User ID: {user_id}\n"
            f"• Username: @{data.get('username') or 'N/A'}\n"
            f"• First Name: {data.get('first_name') or 'N/A'}\n"
            f"• Last Name: {data.get('last_name') or 'N/A'}\n"
            f"• Session Key: {session_key}\n"
            f"• Auto-reply: {auto_reply if auto_reply.lower() != 'none' else 'Disabled'}\n"
        )
        await message.answer(text)
        logger.info(f"Assistant {user_id} added with session key {session_key}")
        await state.clear()
    except Exception as e:
        await message.answer(f"Error adding assistant: {e}")
        await state.clear()



@router.message(StateFilter(AddAssistantStates.waiting_for_api_id))
async def process_api_id(message: types.Message, state: FSMContext):
    try:
        api_id = int(message.text.strip())
        await state.update_data(api_id=api_id)
        await message.answer(f"Confirm API ID: {api_id}\nReply with 'yes' to proceed:")
        await state.set_state(AddAssistantStates.confirming_api_id)
    except ValueError:
        await message.answer("Please enter a valid number for API ID!")


@router.message(StateFilter(AddAssistantStates.confirming_api_id))
async def confirm_api_id(message: types.Message, state: FSMContext):
    if message.text.lower() == "yes":
        await message.answer("Now send your API Hash:")
        await state.set_state(AddAssistantStates.waiting_for_api_hash)
    else:
        await message.answer("Okay, let's try again! Send your API ID:")
        await state.set_state(AddAssistantStates.waiting_for_api_id)


@router.message(StateFilter(AddAssistantStates.waiting_for_api_hash))
async def process_api_hash(message: types.Message, state: FSMContext):
    api_hash = message.text.strip()
    await state.update_data(api_hash=api_hash)
    await message.answer(f"Confirm API Hash: {api_hash}\nReply with 'yes' to proceed:")
    await state.set_state(AddAssistantStates.confirming_api_hash)


@router.message(StateFilter(AddAssistantStates.confirming_api_hash))
async def confirm_api_hash(message: types.Message, state: FSMContext):
    if message.text.lower() == "yes":
        await message.answer("Now send your phone number (with country code, e.g., +1234567890):")
        await state.set_state(AddAssistantStates.waiting_for_phone_number)
    else:
        await message.answer("Okay, let's try again! Send your API Hash:")
        await state.set_state(AddAssistantStates.waiting_for_api_hash)


@router.message(StateFilter(AddAssistantStates.waiting_for_phone_number))
async def process_phone_number(message: types.Message, state: FSMContext):
    phone_number = message.text.strip()
    await state.update_data(phone_number=phone_number)
    await message.answer(f"Confirm phone number: {phone_number}\nReply with 'yes' to proceed:")
    await state.set_state(AddAssistantStates.confirming_phone_number)


@router.message(StateFilter(AddAssistantStates.confirming_phone_number))
async def confirm_phone_number(message: types.Message, state: FSMContext):
    if message.text.lower() == "yes":
        data = await state.get_data()
        phone_number = data['phone_number']
        clean_phone = phone_number.replace("+", "").replace(" ", "")
        try:
            # Create a temporary client on disk to persist auth session between messages
            temp_client = Client(
                name=f"temp_{clean_phone}",
                api_id=data['api_id'],
                api_hash=data['api_hash']
            )
            await temp_client.connect()
            logger.info(f"Sending verification code to {phone_number}")
            sent_code = await temp_client.send_code(phone_number)
            logger.info(f"Sent code details: phone_code_hash={sent_code.phone_code_hash}, type={type(sent_code)}")
            
            # Start keepalive pings task to prevent Telegram from invalidating the OTP code due to idle connection
            keep_alive = asyncio.create_task(keep_alive_task(temp_client))
            
            await state.update_data(
                phone_code_hash=sent_code.phone_code_hash,
                temp_client=temp_client,
                keep_alive_task=keep_alive
            )
            await message.answer("Verification code sent! Please enter the code:")
            await state.set_state(AddAssistantStates.waiting_for_code)
        except RPCError as e:
            await message.answer(f"Error: {e}")
            await cleanup_temp_client(state)
            await state.clear()
    else:
        await message.answer("Okay, let's try again! Send your phone number:")
        await state.set_state(AddAssistantStates.waiting_for_phone_number)


@router.message(StateFilter(AddAssistantStates.waiting_for_code))
async def process_code(message: types.Message, state: FSMContext):
    code = message.text.strip()
    logger.info(f"Received code from user: {repr(code)}")
    await state.update_data(code=code)
    data = await state.get_data()
    temp_client = data['temp_client']
    phone_number = data['phone_number']
    logger.info(f"Using phone_code_hash: {data['phone_code_hash']}")
    
    try:
        await temp_client.sign_in(
            phone_number=phone_number,
            phone_code_hash=data['phone_code_hash'],
            phone_code=code
        )
    except RPCError as e:
        logger.error(f"Full RPCError: {e} (type: {type(e).__name__})")
        if "SESSION_PASSWORD_NEEDED" in str(e):
            await message.answer("2FA password required! Please enter your password:")
            await state.set_state(AddAssistantStates.waiting_for_password)
            return
        elif "PHONE_CODE_EXPIRED" in str(e):
            await message.answer("Verification code expired! Let's send a new one in 5 seconds...")
            await asyncio.sleep(5)  # Wait a bit to avoid hitting rate limits
            try:
                logger.info(f"Resending verification code to {phone_number}")
                sent_code = await temp_client.send_code(phone_number)
                await state.update_data(phone_code_hash=sent_code.phone_code_hash)
                await message.answer("New verification code sent! Please enter the new code:")
                await state.set_state(AddAssistantStates.waiting_for_code)
            except RPCError as e2:
                logger.error(f"Error resending code: {e2}")
                await message.answer(f"Error sending new code: {e2}")
                await cleanup_temp_client(state)
                await state.clear()
            return
        elif "PHONE_CODE_INVALID" in str(e):
            await message.answer("Invalid verification code! Let's try again! Send the code:")
            await state.set_state(AddAssistantStates.waiting_for_code)
            return
        else:
            await message.answer(f"Error: {e}")
            await cleanup_temp_client(state)
            await state.clear()
            return

    # Success! Get session details
    session_string = await temp_client.export_session_string()
    me = await temp_client.get_me()
    await cleanup_temp_client(state)

    await state.update_data(
        session_string=session_string,
        user_id=me.id,
        username=me.username,
        first_name=me.first_name,
        last_name=me.last_name
    )

    await message.answer(
        "Great! Now, please set an auto-reply message for this assistant\n"
        "(when someone messages this assistant account, this is what they'll get)\n"
        "Send 'none' if you don't want an auto-reply:"
    )
    await state.set_state(AddAssistantStates.waiting_for_auto_reply)


@router.message(StateFilter(AddAssistantStates.waiting_for_password))
async def process_password(message: types.Message, state: FSMContext):
    password = message.text.strip()
    data = await state.get_data()
    temp_client = data['temp_client']
    phone_number = data['phone_number']

    try:
        await temp_client.check_password(password)
    except RPCError as e:
        if "PASSWORD_HASH_INVALID" in str(e):
            await message.answer("Invalid 2FA password! Please try again:")
            return
        else:
            await message.answer(f"Error: {e}")
            await cleanup_temp_client(state)
            await state.clear()
            return

    # Success! Get session details
    session_string = await temp_client.export_session_string()
    me = await temp_client.get_me()
    await cleanup_temp_client(state)

    await state.update_data(
        session_string=session_string,
        user_id=me.id,
        username=me.username,
        first_name=me.first_name,
        last_name=me.last_name
    )

    await message.answer(
        "Great! Now, please set an auto-reply message for this assistant\n"
        "(when someone messages this assistant account, this is what they'll get)\n"
        "Send 'none' if you don't want an auto-reply:"
    )
    await state.set_state(AddAssistantStates.waiting_for_auto_reply)





@router.message(Command("list_assistants"))
async def cmd_list_assistants(message: types.Message):
    if not is_owner(message.from_user.id):
        return
    assistants = get_all_assistants()
    if not assistants:
        await message.answer("No assistants found!")
        return

    text = "📋 Assistants List:\n"
    for idx, assistant in enumerate(assistants, start=1):
        text += f"\n{idx}. User ID: {assistant['user_id']}"
        if assistant.get('auto_reply_message'):
            text += f"\n   Auto-reply: {assistant['auto_reply_message'][:30]}..."
        text += "\n"

    await message.answer(text)


@router.message(Command("remove_assistant"))
async def cmd_remove_assistant(message: types.Message):
    if not is_owner(message.from_user.id):
        return
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer("Usage: /remove_assistant <user_id>")
        return

    try:
        user_id = int(parts[1])
        await userbot_manager.stop_userbot(user_id)
        remove_assistant(user_id)
        await message.answer(f"✅ Assistant {user_id} removed!")
        logger.info(f"Assistant {user_id} removed")
    except ValueError:
        await message.answer("Please enter a valid user ID!")


@router.message(Command("set_auto_reply"))
async def cmd_set_auto_reply(message: types.Message, state: FSMContext):
    if not is_owner(message.from_user.id):
        return
    assistants = get_all_assistants()
    if not assistants:
        await message.answer("No assistants found! Add one first with /add_assistant")
        return

    text = "Choose an assistant by user ID:\n"
    for assistant in assistants:
        text += f"- {assistant['user_id']}\n"
    await message.answer(text)
    await state.set_state(SetAutoReplyStates.waiting_for_assistant_id)


@router.message(StateFilter(SetAutoReplyStates.waiting_for_assistant_id))
async def process_assistant_id(message: types.Message, state: FSMContext):
    try:
        user_id = int(message.text.strip())
        assistants = get_all_assistants()
        if not any(a['user_id'] == user_id for a in assistants):
            await message.answer("Invalid user ID! Try again:")
            return

        await state.update_data(user_id=user_id)
        await message.answer("Now send the auto-reply message:")
        await state.set_state(SetAutoReplyStates.waiting_for_message)
    except ValueError:
        await message.answer("Please enter a valid number!")


@router.message(StateFilter(SetAutoReplyStates.waiting_for_message))
async def process_auto_reply_message(message: types.Message, state: FSMContext):
    reply_message = message.text.strip()
    data = await state.get_data()
    user_id = data['user_id']

    set_assistant_auto_reply(user_id, reply_message)
    await message.answer(f"✅ Auto-reply message set for assistant {user_id}!")
    logger.info(f"Auto-reply set for assistant {user_id}")

    # Restart the userbot to apply changes
    assistants = get_all_assistants()
    assistant = next(a for a in assistants if a['user_id'] == user_id)
    await userbot_manager.stop_userbot(user_id)
    await userbot_manager.start_userbot(assistant)

    await state.clear()


@router.message(Command("broadcast"))
async def cmd_broadcast(message: types.Message, state: FSMContext):
    if not is_owner(message.from_user.id):
        return
    assistants = get_all_assistants()
    if not assistants:
        await message.answer("No assistants found! Add one first with /add_assistant")
        return

    text = "📢 Choose an assistant to broadcast from (enter user ID):\n"
    for assistant in assistants:
        text += f"- {assistant['user_id']}\n"
    await message.answer(text)
    await state.set_state(BroadcastStates.selecting_assistant)


@router.message(StateFilter(BroadcastStates.selecting_assistant))
async def process_broadcast_assistant(message: types.Message, state: FSMContext):
    try:
        user_id = int(message.text.strip())
        assistants = get_all_assistants()
        selected_assistant = next((a for a in assistants if a['user_id'] == user_id), None)
        if not selected_assistant:
            await message.answer("Invalid user ID! Try again:")
            return

        await state.update_data(selected_assistant=selected_assistant)
        await message.answer("Now send the message you want to broadcast!")
        await state.set_state(BroadcastStates.waiting_for_message)
    except ValueError:
        await message.answer("Please enter a valid number!")


@router.message(StateFilter(BroadcastStates.waiting_for_message))
async def process_broadcast_message(message: types.Message, state: FSMContext):
    data = await state.get_data()
    selected_assistant = data['selected_assistant']

    # Get userbot from manager
    userbots = userbot_manager.get_all_userbots()
    selected_userbot = None
    for ub in userbots:
        me = await ub.get_me()
        if me.id == selected_assistant['user_id']:
            selected_userbot = ub
            break

    if not selected_userbot:
        await message.answer("Error: Selected assistant is not running!")
        await state.clear()
        return

    # Get all groups/supergroups and private chats (users) from userbot dialogs
    groups = []
    users = []
    
    async for dialog in selected_userbot.get_dialogs():
        chat = dialog.chat
        chat_type = str(chat.type)
        if "group" in chat_type or chat_type in ["group", "supergroup"]:
            groups.append(chat.id)
        elif "private" in chat_type or chat_type == "private":
            # Avoid sending to self or the bot itself
            if chat.id != selected_assistant['user_id'] and chat.id != message.bot.id:
                users.append(chat.id)

    total_groups = len(groups)
    total_users = len(users)

    if not groups and not users:
        await message.answer("No groups or users found for the selected assistant!")
        await state.clear()
        return

    assistant_me = await selected_userbot.get_me()
    assistant_name = f"@{assistant_me.username}" if assistant_me.username else assistant_me.first_name

    progress_msg = await message.answer(
        f"⏳ **Starting Broadcast...**\n"
        f"👤 **Assistant**: {assistant_name} (ID: {assistant_me.id})\n"
        f"🎯 **Targets**: {total_groups} groups, {total_users} users."
    )

    success_groups = 0
    failed_groups = 0
    success_users = 0
    failed_users = 0

    # Send to groups
    for index, chat_id in enumerate(groups):
        try:
            if message.text:
                await selected_userbot.send_message(chat_id=chat_id, text=message.text)
            elif message.photo:
                await selected_userbot.send_photo(chat_id=chat_id, photo=message.photo[-1].file_id, caption=message.caption)
            elif message.video:
                await selected_userbot.send_video(chat_id=chat_id, video=message.video.file_id, caption=message.caption)
            elif message.document:
                await selected_userbot.send_document(chat_id=chat_id, document=message.document.file_id, caption=message.caption)
            success_groups += 1
        except Exception as e:
            logger.error(f"Failed to send to group {chat_id}: {e}")
            failed_groups += 1
        
        # Edit progress message every 5 steps
        if (index + 1) % 5 == 0 or index == total_groups - 1:
            try:
                await progress_msg.edit_text(
                    f"⏳ **Broadcast in Progress...**\n"
                    f"👤 **Assistant**: {assistant_name} (ID: {assistant_me.id})\n\n"
                    f"👥 **Groups Progress**: {index + 1}/{total_groups}\n"
                    f"• Success: {success_groups}\n"
                    f"• Failed: {failed_groups}"
                )
            except Exception:
                pass
        await asyncio.sleep(0.5)

    # Send to users
    for index, chat_id in enumerate(users):
        try:
            if message.text:
                await selected_userbot.send_message(chat_id=chat_id, text=message.text)
            elif message.photo:
                await selected_userbot.send_photo(chat_id=chat_id, photo=message.photo[-1].file_id, caption=message.caption)
            elif message.video:
                await selected_userbot.send_video(chat_id=chat_id, video=message.video.file_id, caption=message.caption)
            elif message.document:
                await selected_userbot.send_document(chat_id=chat_id, document=message.document.file_id, caption=message.caption)
            success_users += 1
        except Exception as e:
            logger.error(f"Failed to send to user {chat_id}: {e}")
            failed_users += 1
        
        # Edit progress message every 5 steps
        if (index + 1) % 5 == 0 or index == total_users - 1:
            try:
                await progress_msg.edit_text(
                    f"⏳ **Broadcast in Progress...**\n"
                    f"👤 **Assistant**: {assistant_name} (ID: {assistant_me.id})\n\n"
                    f"👥 **Groups Progress**: {success_groups}/{total_groups} sent\n"
                    f"👤 **Users Progress**: {index + 1}/{total_users}\n"
                    f"• Success: {success_users}\n"
                    f"• Failed: {failed_users}"
                )
            except Exception:
                pass
        await asyncio.sleep(0.5)

    # Final report
    await progress_msg.reply(
        f"✅ **Broadcast Completed!**\n\n"
        f"👤 **Assistant**: {assistant_name} (ID: {assistant_me.id})\n\n"
        f"👥 **Groups Stats**:\n"
        f"• Total: {total_groups}\n"
        f"• Success: {success_groups}\n"
        f"• Failed: {failed_groups}\n\n"
        f"👤 **Users Stats**:\n"
        f"• Total: {total_users}\n"
        f"• Success: {success_users}\n"
        f"• Failed: {failed_users}"
    )

    await state.clear()


