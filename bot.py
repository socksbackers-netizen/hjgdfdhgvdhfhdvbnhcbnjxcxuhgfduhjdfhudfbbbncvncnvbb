import telebot
import requests
import os
import time
import threading
import re
import string
import random
from telebot import types, apihelper
from dotenv import load_dotenv

# Load environmental variables
load_dotenv()

BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
API_BASE_URL = "http://127.0.0.1:5000"
DEVELOPER_USERNAME = os.getenv('DEVELOPER_USERNAME', 'UnknownXNobita')
ADMIN_IDS = [int(x.strip()) for x in os.getenv('ADMIN_IDS', '').split(',') if x.strip().isdigit()]

# Enhanced Channel ID Parsing
REQUIRED_CHANNELS = []
for x in os.getenv('REQUIRED_CHANNEL_IDS', '').split(','):
    x = x.strip()
    if not x: continue
    if (x.startswith('-') and x[1:].isdigit()) or x.isdigit():
        REQUIRED_CHANNELS.append(int(x))
    else:
        REQUIRED_CHANNELS.append(x)

# Define user_states globally
user_states = {}

bot = telebot.TeleBot(BOT_TOKEN)
# Extended timeouts for large files
apihelper.READ_TIMEOUT = 600
apihelper.CONNECT_TIMEOUT = 60

def get_user_info(chat_id):
    try:
        res = requests.get(f"{API_BASE_URL}/bot/user_info/{chat_id}")
        if res.status_code == 200:
            return res.json()
    except Exception as e:
        print(f"Error getting user info: {e}")
    return None

def deduct_credit(chat_id):
    try:
        res = requests.post(f"{API_BASE_URL}/bot/deduct_credit/{chat_id}")
        return res.status_code == 200
    except Exception as e:
        print(f"Error deducting credit: {e}")
    return False

def refund_credit(chat_id):
    try:
        res = requests.post(f"{API_BASE_URL}/bot/refund_credit/{chat_id}")
        return res.status_code == 200
    except Exception as e:
        print(f"Error refunding credit: {e}")
    return False

def server_cleanup(build_id):
    """Triggers server-side cleanup of build files."""
    try:
        requests.post(f"{API_BASE_URL}/bot/cleanup/{build_id}")
    except Exception as e:
        print(f"Error triggering server cleanup: {e}")

def check_user_joined(chat_id):
    if not REQUIRED_CHANNELS:
        return True
    
    # Bypass for admins
    if chat_id in ADMIN_IDS:
        print(f"DEBUG: Chat ID {chat_id} is Admin. Bypassing join check.")
        return True
        
    for channel in REQUIRED_CHANNELS:
        try:
            member = bot.get_chat_member(chat_id=channel, user_id=chat_id)
            print(f"DEBUG: User {chat_id} status in {channel}: {member.status}")
            if member.status in ['left', 'kicked']:
                return False
        except Exception as e:
            print(f"DEBUG: Join check exception for {channel}: {e}")
            if "user not found" in str(e).lower():
                return False
            return False 
    return True

def prompt_join_channels(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=1)
    
    # GURU: Ye aapka permanent private invite link hai
    invite_link = "https://t.me/mytestinrjiooj" 
    
    btn = types.InlineKeyboardButton("📢 Join Required Channel", url=invite_link)
    markup.add(btn)
    
    btn_check = types.InlineKeyboardButton("🔄 Done, Check Now", callback_data="check_joined")
    markup.add(btn_check)
    
    msg = (
        "⚠️ <b>Access Denied!</b>\n\n"
        "Bot ko use karne ke liye aapko hamare channels join karne honge.\n"
        "Niche diye gaye buttons par click karke join karein aur <b>'Check Now'</b> dabayein."
    )
    bot.send_message(chat_id, msg, reply_markup=markup, parse_mode='HTML')

@bot.callback_query_handler(func=lambda call: True)
def handle_all_callbacks(call):
    chat_id = call.message.chat.id
    print(f"DEBUG: Callback received: {call.data} from {chat_id}")
    
    if call.data == "check_joined":
        if check_user_joined(chat_id):
            bot.answer_callback_query(call.id, "✅ Access Granted!", show_alert=True)
            try:
                bot.delete_message(chat_id, call.message.message_id)
            except: pass
            
            # Dashboard Logic
            user_info = get_user_info(chat_id)
            if not user_info:
                bot.send_message(chat_id, "❌ Error: Backend server connection failed.")
                return

            tokens = user_info.get('credits', 0)
            is_paid = "Yes ✅" if user_info.get('is_paid') else "No ❌"
            html_text = (
                f"👤 <b>User ID:</b> <code>{chat_id}</code>\n"
                f"💳 <b>Paid User:</b> {is_paid}\n"
                f"🎟 <b>Available Tokens:</b> {tokens} (processing one apk consumes one token)\n\n"
                f"📞 Contact @{DEVELOPER_USERNAME} to purchase access:\n\n"
                "✨ <b>Trial version:</b> Use Only One Credit to free otherwise purchase bot. "
                "Contact developer to pay for the full version if it works for you.\n\n"
                "📥 <b>Now you can send an .apk file to this bot to test.</b>"
            )
            bot.send_message(chat_id, html_text, parse_mode='HTML')
        else:
            bot.answer_callback_query(call.id, "❌ Aapne abhi tak join nahi kiya hai! Kripya join karein.", show_alert=True)

    elif call.data == "admin_refresh":
        send_main_admin_dashboard(chat_id, call.message.message_id)
        try: bot.answer_callback_query(call.id, "Console Refreshed!")
        except: pass

    elif call.data == "admin_toggle_mode":
        res = requests.post(f"{API_BASE_URL}/bot/toggle_mode").json()
        try: bot.answer_callback_query(call.id, f"Mode changed to {res.get('new_mode').upper()}")
        except: pass
        send_main_admin_dashboard(chat_id, call.message.message_id)

    elif call.data == "admin_grant_step1":
        user_states[chat_id] = {'admin_step': 'AWAITING_GRANT_ID'}
        bot.send_message(chat_id, "➕ <b>Grant User Credits</b>\n\n👇 Please enter the Telegram User ID (Chat ID) of the target user:\n\nType <b>Cancel</b> to abort.", parse_mode='HTML')
        try: bot.answer_callback_query(call.id)
        except: pass

    elif call.data == "admin_set_def_credits":
        user_states[chat_id] = {'admin_step': 'AWAITING_DEF_CREDITS'}
        bot.send_message(chat_id, "💳 <b>Set Default Credits</b>\n\n👇 Please enter the default tokens for new users:\n\nType <b>Cancel</b> to abort.", parse_mode='HTML')
        try: bot.answer_callback_query(call.id)
        except: pass

    elif call.data == "admin_view_users":
        users = requests.get(f"{API_BASE_URL}/bot/users").json()
        msg = "👥 <b>Registered Users:</b>\n\n"
        for u in users[-15:]: 
            msg += f"• <code>{u['chat_id']}</code> | Tokens: {u['credits']}\n"
        bot.send_message(chat_id, msg, parse_mode='HTML')
        try: bot.answer_callback_query(call.id)
        except: pass

    elif call.data == "admin_export_users":
        try: bot.answer_callback_query(call.id, "Generating user list...")
        except: pass
        try:
            users = requests.get(f"{API_BASE_URL}/bot/users").json()
            export_path = "users_export.txt"
            with open(export_path, "w") as f:
                f.write("FUD BOT USER LIST\n")
                f.write("=================\n\n")
                for u in users:
                    f.write(f"ID: {u['chat_id']} | Tokens: {u['credits']} | Joined: {u['joined_at']}\n")
            
            with open(export_path, "rb") as f:
                bot.send_document(chat_id, f, caption="📥 <b>User List Exported</b>", parse_mode='HTML')
            os.remove(export_path)
        except Exception as e:
            bot.send_message(chat_id, f"❌ Export Error: {e}")

    elif call.data == "admin_broadcast_start":
        user_states[chat_id] = {'admin_step': 'AWAITING_BROADCAST_MSG'}
        bot.send_message(chat_id, "📢 <b>Broadcast Message</b>\n\n👇 Kripya wo message likhein jo aap saare users ko bhejna chahte hain:\n\nType <b>Cancel</b> to abort.", parse_mode='HTML')
        try: bot.answer_callback_query(call.id)
        except: pass

    elif call.data == "admin_settings":
        settings_text = (
            "⚙️ <b>SYSTEM CONFIGURATION SETTINGS</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "⏳ Cooldown Timer:  <b>60s</b>\n"
            "⚡ Max Concurrency:  <b>15 tasks</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "Settings are managed via .env for security."
        )
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔙 Back to Main", callback_data="admin_main"))
        bot.edit_message_text(chat_id=chat_id, message_id=call.message.message_id, text=settings_text, reply_markup=markup, parse_mode='HTML')
        try: bot.answer_callback_query(call.id)
        except: pass

    elif call.data == "admin_main":
        send_main_admin_dashboard(chat_id, call.message.message_id)
        try: bot.answer_callback_query(call.id)
        except: pass


@bot.message_handler(commands=['start'])
def start(message):
    chat_id = message.chat.id
    
    # 1. ALWAYS check join status first
    is_joined = check_user_joined(chat_id)
    print(f"DEBUG: Start command from {chat_id}. Is Joined: {is_joined}")
    
    if not is_joined:
        prompt_join_channels(chat_id)
        return

    # 2. Proceed with dashboard if joined
    user_info = get_user_info(chat_id)
    print(f"DEBUG: User info for {chat_id}: {user_info}")
    
    if not user_info:
        bot.reply_to(message, "❌ Error: Could not connect to the backend server.")
        return

    tokens = user_info.get('credits', 0)
    is_paid = "Yes ✅" if user_info.get('is_paid') else "No ❌"
    
    html_text = (
        f"👤 <b>User ID:</b> <code>{chat_id}</code>\n"
        f"💳 <b>Paid User:</b> {is_paid}\n"
        f"🎟 <b>Available Tokens:</b> {tokens} (processing one apk consumes one token)\n\n"
        f"📞 Contact @{DEVELOPER_USERNAME} to purchase access:\n\n"
        "✨ <b>Trial version:</b> Use Only One Credit to free otherwise purchase bot. "
        "Contact developer to pay for the full version if it works for you.\n\n"
        "📥 <b>Now you can send an .apk file to this bot to test.</b>"
    )
    
    bot.send_message(chat_id, html_text, parse_mode='HTML')

@bot.message_handler(commands=['admin'])
def admin_panel(message):
    chat_id = message.chat.id
    if chat_id not in ADMIN_IDS:
        return
    send_main_admin_dashboard(chat_id)

def send_main_admin_dashboard(chat_id, message_id=None):
    try:
        res = requests.get(f"{API_BASE_URL}/bot/stats").json()
        total_users = res.get('total_users', 0)
        total_builds = res.get('total_builds', 0)
        bot_mode = res.get('bot_mode', 'paid').upper()
        def_credits = res.get('default_credits', 1)
        
        admin_text = (
            "<b>ADMINISTRATION DASHBOARD v1.0</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "⚙️ <b>SYSTEM CONFIGURATION:</b>\n"
            f" ├─ Bot Mode:   <b>{bot_mode} Mode</b>\n"
            f" └─ Def. Credits: <b>{def_credits}</b>\n\n"
            "📊 <b>LIVE SYSTEM METRICS:</b>\n"
            f" ├─ Total Users:  <b>{total_users}</b>\n"
            f" └─ Total Builds: <b>{total_builds}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━"
        )
        
        markup = types.InlineKeyboardMarkup(row_width=2)
        mode_toggle_text = "🔓 Toggle Mode: FREE" if bot_mode == "PAID" else "🔒 Toggle Mode: PAID"
        btn_mode = types.InlineKeyboardButton(mode_toggle_text, callback_data="admin_toggle_mode")
        btn_def_credits = types.InlineKeyboardButton("💳 Default Credits", callback_data="admin_set_def_credits")
        btn_settings = types.InlineKeyboardButton("⚙️ System Settings", callback_data="admin_settings")
        btn_recent = types.InlineKeyboardButton("👁 View Users", callback_data="admin_view_users")
        btn_grant = types.InlineKeyboardButton("➕ Grant Credits", callback_data="admin_grant_step1")
        btn_broadcast = types.InlineKeyboardButton("📢 Broadcast Msg", callback_data="admin_broadcast_start")
        btn_export = types.InlineKeyboardButton("📥 Export User List", callback_data="admin_export_users")
        btn_refresh = types.InlineKeyboardButton("🔄 Refresh Console", callback_data="admin_refresh")
        
        markup.add(btn_mode, btn_def_credits)
        markup.add(btn_settings, btn_recent)
        markup.add(btn_grant, btn_broadcast)
        markup.add(btn_export)
        markup.add(btn_refresh)
        
        if message_id:
            try:
                bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=admin_text, reply_markup=markup, parse_mode='HTML')
            except Exception as edit_err:
                if "message is not modified" in str(edit_err):
                    pass 
                else:
                    raise edit_err
        else:
            bot.send_message(chat_id, admin_text, reply_markup=markup, parse_mode='HTML')
    except Exception as e:
        bot.send_message(chat_id, f"❌ Admin Dashboard Error: {e}")

@bot.message_handler(commands=['grant'])
def admin_grant(message):
    chat_id = message.chat.id
    if chat_id not in ADMIN_IDS:
        return
        
    try:
        parts = message.text.split()
        if len(parts) != 3:
            bot.reply_to(message, "💡 Usage: `/grant <user_id> <amount>`")
            return
            
        target_id = parts[1]
        amount = int(parts[2])
        
        res = requests.post(f"{API_BASE_URL}/bot/grant_credits/{target_id}/{amount}")
        if res.status_code == 200:
            bot.reply_to(message, f"✅ Successfully granted {amount} tokens to `{target_id}`.")
            bot.send_message(target_id, f"🎉 You have been granted `{amount}` tokens by the Admin!")
        else:
            bot.reply_to(message, "❌ Failed to grant tokens.")
    except Exception as e:
        bot.reply_to(message, f"❌ Error: {e}")

@bot.message_handler(commands=['stats'])
def admin_stats(message):
    if message.chat.id not in ADMIN_IDS:
        return
    try:
        res = requests.get(f"{API_BASE_URL}/bot/stats").json()
        stats_text = (
            "📊 **Bot Statistics**\n\n"
            f"👥 **Total Users:** {res.get('total_users')}\n"
            f"📦 **Total Builds:** {res.get('total_builds')}"
        )
        bot.send_message(message.chat.id, stats_text, parse_mode='Markdown')
    except:
        bot.reply_to(message, "❌ Error fetching stats.")

@bot.message_handler(func=lambda m: m.chat.id in ADMIN_IDS and m.chat.id in user_states and 'admin_step' in user_states[m.chat.id])
def handle_admin_inputs(message):
    chat_id = message.chat.id
    state = user_states[chat_id]['admin_step']
    text = message.text.strip()
    
    if text.lower() == 'cancel':
        del user_states[chat_id]
        bot.send_message(chat_id, "❌ Action cancelled.")
        send_main_admin_dashboard(chat_id)
        return

    if state == 'AWAITING_GRANT_ID':
        if not text.isdigit():
            bot.reply_to(message, "❌ Invalid ID. Please send a numeric ID:")
            return
        user_states[chat_id]['target_id'] = text
        user_states[chat_id]['admin_step'] = 'AWAITING_GRANT_AMOUNT'
        bot.send_message(chat_id, f"➕ <b>Granting to ID:</b> <code>{text}</code>\n\n👇 Please enter the number of tokens to add:\n\nType <b>Cancel</b> to abort.", parse_mode='HTML')

    elif state == 'AWAITING_GRANT_AMOUNT':
        if not text.lstrip('-').isdigit():
            bot.reply_to(message, "❌ Invalid amount. Please send a number:")
            return
        target_id = user_states[chat_id]['target_id']
        amount = int(text)
        
        res = requests.post(f"{API_BASE_URL}/bot/grant_credits/{target_id}/{amount}")
        if res.status_code == 200:
            bot.send_message(chat_id, f"✅ Successfully granted {amount} tokens to `{target_id}`.")
            bot.send_message(target_id, f"🎉 You have been granted `{amount}` tokens by the Admin!")
        else:
            bot.send_message(chat_id, "❌ Failed to grant tokens.")
        del user_states[chat_id]
        send_main_admin_dashboard(chat_id)

    elif state == 'AWAITING_DEF_CREDITS':
        if not text.isdigit():
            bot.reply_to(message, "❌ Please send a number:")
            return
        requests.post(f"{API_BASE_URL}/bot/set_default_credits/{text}")
        bot.send_message(chat_id, f"✅ Default credits set to {text}.")
        del user_states[chat_id]
        send_main_admin_dashboard(chat_id)

    elif state == 'AWAITING_BROADCAST_MSG':
        bot.send_message(chat_id, "🚀 <b>Starting Broadcast...</b>", parse_mode='HTML')
        users = requests.get(f"{API_BASE_URL}/bot/users").json()
        success = 0
        failed = 0
        for u in users:
            try:
                bot.send_message(u['chat_id'], text)
                success += 1
                time.sleep(0.05) 
            except:
                failed += 1
        
        bot.send_message(chat_id, f"📢 <b>Broadcast Done!</b>\n✅ Success: {success}\n❌ Failed: {failed}", parse_mode='HTML')
        del user_states[chat_id]
        send_main_admin_dashboard(chat_id)

@bot.message_handler(content_types=['document'])
def handle_apk(message):
    chat_id = message.chat.id
    
    if not check_user_joined(chat_id):
        prompt_join_channels(chat_id)
        return
        
    if not message.document.file_name.endswith('.apk'):
        bot.reply_to(message, "❌ Please send only .apk files.")
        return

    user_info = get_user_info(chat_id)
    if not user_info or user_info.get('credits', 0) <= 0:
        bot.reply_to(message, f"❌ You have 0 tokens. Contact @{DEVELOPER_USERNAME} to purchase access.")
        return

    original_file_name = message.document.file_name
    file_info = bot.get_file(message.document.file_id)
    downloaded_file = bot.download_file(file_info.file_path)
    
    temp_path = f"bot_temp_{chat_id}.apk"
    with open(temp_path, 'wb') as new_file:
        new_file.write(downloaded_file)
    
    bot.send_message(
        chat_id, 
        "✅ **APK received!**\n\n"
        "📌 Your Apk is Being FUD\n"
        "Please wait patiently. It may take 3 minutes!\n\n"
        "_(If the bot is busy, you are in the queue and your build will start automatically)_",
        parse_mode='Markdown'
    )
    
    status_msg = bot.send_message(chat_id, "⚙️ **Status:** Initializing...")
    
    if deduct_credit(chat_id):
        threading.Thread(target=run_build_process, args=(chat_id, temp_path, "skip", original_file_name, status_msg.message_id)).start()
    else:
        bot.reply_to(message, "❌ Failed to process tokens. Please try again.")

def get_session():
    session = requests.Session()
    login_url = f"{API_BASE_URL}/login"
    try:
        res = session.post(login_url, json={"username": "admin", "password": "admin123"})
        if res.status_code == 200:
            return session
    except Exception as e:
        print(f"DEBUG: Session connection error: {e}")
    return None

def run_build_process(chat_id, apk_path, app_name, original_file_name, status_msg_id):
    try:
        session = get_session()
        if not session:
            bot.edit_message_text(chat_id=chat_id, message_id=status_msg_id, text="❌ Error: Auth failure with panel.")
            return

        upload_url = f"{API_BASE_URL}/upload"
        with open(apk_path, 'rb') as f:
            files = {'file': (os.path.basename(apk_path), f, 'application/vnd.android.package-archive')}
            data = {'app_name': app_name}
            res = session.post(upload_url, files=files, data=data)
        
        if res.status_code != 200:
            bot.edit_message_text(chat_id=chat_id, message_id=status_msg_id, text="❌ Error sending APK to server.")
            return
        
        build_id = res.json().get('build_id')
        status_url = f"{API_BASE_URL}/status/{build_id}"
        last_progress = 0
        
        while True:
            time.sleep(5)
            # [FIXED] Use authenticated session to check status
            try:
                status_res = session.get(status_url).json()
            except Exception as e:
                print(f"DEBUG: Status check failed: {e}")
                time.sleep(5)
                continue
                
            progress = status_res.get('progress', 0)
            status_text = status_res.get('status', 'Processing...')
            
            if progress > last_progress:
                try:
                    bot.edit_message_text(
                        chat_id=chat_id, 
                        message_id=status_msg_id, 
                        text=f"⚙️ **Status:** {status_text} ({progress}%)",
                        parse_mode='Markdown'
                    )
                except: pass
                last_progress = progress
            
            if progress == 100:
                bot.edit_message_text(chat_id=chat_id, message_id=status_msg_id, text="✅ **FUD Processed!** Sending file...")
                download_url = f"{API_BASE_URL}/download/{build_id}"
                
                # [FIXED] Use authenticated session to download file
                # Otherwise, the server redirects to Login page (HTML) resulting in 54KB file
                print(f"DEBUG: Bot downloading from {download_url}...")
                final_apk_res = session.get(download_url)
                
                if final_apk_res.status_code == 200:
                    # [DEBUG] Log actual size received
                    received_size = len(final_apk_res.content) / 1024
                    print(f"DEBUG: Bot received file size: {received_size:.2f} KB")
                    
                    if received_size < 100:
                        print("CRITICAL: Bot still received small file (likely login page). Checking Auth.")
                        bot.edit_message_text(chat_id=chat_id, message_id=status_msg_id, text="❌ **Delivery Desync.** Retrying build...")
                        break

                    with open(original_file_name, 'wb') as f:
                        f.write(final_apk_res.content)
                    with open(original_file_name, 'wb') as f:
                        f.write(final_apk_res.content)
                    time.sleep(2)
                    caption = "📦 <b>Your processed APK is ready!</b>\n\nContact : @"+DEVELOPER_USERNAME+" for premium access."
                    with open(original_file_name, 'rb') as f:
                        sent_msg = bot.send_document(chat_id, f, caption=caption, parse_mode='HTML')
                    if not sent_msg:
                        refund_credit(chat_id)
                        bot.send_message(chat_id, "❌ **Delivery Failed.** Your token has been refunded.")
                    os.remove(original_file_name)
                    server_cleanup(build_id)
                else:
                    refund_credit(chat_id)
                    bot.send_message(chat_id, "❌ **Build Error (Download).** Your token has been refunded.")
                    server_cleanup(build_id)
                break
                
            if status_res.get('error'):
                refund_credit(chat_id)
                bot.edit_message_text(chat_id=chat_id, message_id=status_msg_id, text=f"❌ **Build Error:** {status_text}\n\n🎟 **Token Refunded.**")
                server_cleanup(build_id)
                break
                
    except Exception as e:
        bot.send_message(chat_id, f"❌ Unexpected error: {str(e)}")
    finally:
        if os.path.exists(apk_path): os.remove(apk_path)

if __name__ == '__main__':
    print("🤖 Professional FUD Bot is now LIVE...")
    bot.infinity_polling()
