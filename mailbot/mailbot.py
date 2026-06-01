import telebot
import requests
import re
import time
import string
import random
import os
from dotenv import load_dotenv

load_dotenv()

# --- CONFIGURATION ---
API_TOKEN = os.getenv("API_TOKEN")
bot = telebot.TeleBot(API_TOKEN)

# We use Mail.tm now
API_URL = "https://api.mail.tm"
# Store user credentials: {chat_id: {"email": "...", "token": "..."}}
user_data = {}

# --- HELPER FUNCTIONS ---
def generate_random_password():
    # Generate a random 10-character password
    chars = string.ascii_letters + string.digits
    return ''.join(random.choice(chars) for _ in range(10))

def extract_code_and_link(text):
    link_match = re.search(r'(https?://[^\s"\']+)', text)
    code_match = re.search(r'\b\d{4,8}\b', text)
    
    link = link_match.group(0) if link_match else None
    code = code_match.group(0) if code_match else None
    return link, code

# --- BOT COMMANDS ---
@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.reply_to(message, "👋 Welcome! Send /new to get a temporary email.")

@bot.message_handler(commands=['new'])
def create_account(message):
    chat_id = message.chat.id
    
    # 1. Get available domains
    try:
        domain_response = requests.get(f"{API_URL}/domains")
        if domain_response.status_code != 200:
            bot.send_message(chat_id, "Error reaching mail server.")
            return
            
        domain = domain_response.json()['hydra:member'][0]['domain']
        
        # 2. Create a random account
        username = ''.join(random.choice(string.ascii_lowercase) for _ in range(8))
        password = generate_random_password()
        full_email = f"{username}@{domain}"
        
        # Register the account
        payload = {"address": full_email, "password": password}
        reg_response = requests.post(f"{API_URL}/accounts", json=payload)
        
        if reg_response.status_code == 201:
            # 3. Get the Login Token (JWT)
            token_payload = {"address": full_email, "password": password}
            token_response = requests.post(f"{API_URL}/token", json=token_payload)
            token = token_response.json()['token']
            
            # Save data for this user
            user_data[chat_id] = {"email": full_email, "token": token}
            
            bot.send_message(chat_id, f"📧 Email: `{full_email}`", parse_mode="Markdown")
            
            markup = telebot.types.InlineKeyboardMarkup()
            btn = telebot.types.InlineKeyboardButton("🔄 Check Inbox", callback_data="check_mail")
            markup.add(btn)
            
            bot.send_message(chat_id, "Account created! Click below to check mails:", reply_markup=markup)
        else:
            bot.send_message(chat_id, f"Error creating account: {reg_response.text}")
            
    except Exception as e:
        bot.send_message(chat_id, f"Critical Error: {str(e)}")

@bot.callback_query_handler(func=lambda call: call.data == "check_mail")
def check_inbox(call):
    chat_id = call.message.chat.id
    user = user_data.get(chat_id)
    
    if not user:
        bot.answer_callback_query(call.id, "Session expired. Send /new")
        return

    # Use the saved token to authorize
    headers = {"Authorization": f"Bearer {user['token']}"}
    
    try:
        # Get messages
        msg_response = requests.get(f"{API_URL}/messages", headers=headers)
        messages = msg_response.json().get('hydra:member', [])

        if not messages:
            bot.answer_callback_query(call.id, "📭 Inbox empty.")
            return

        # Get the latest message
        latest_msg = messages[0]
        msg_id = latest_msg['id']
        
        # Fetch full details
        full_msg_response = requests.get(f"{API_URL}/messages/{msg_id}", headers=headers)
        full_msg = full_msg_response.json()
        
        # Parse content (Mail.tm gives 'text' field directly)
        body_text = full_msg.get('text', '')
        link, code = extract_code_and_link(body_text)
        
        reply = f"📩 From: {full_msg['from']['address']}\n"
        reply += f"Subject: {full_msg['subject']}\n\n"
        
        if code: reply += f"🔢 Code: `{code}`\n"
        if link: reply += f"🔗 Link: [Verify Here]({link})\n"
        
        if not code and not link:
            reply += f"📄 Content:\n{body_text[:200]}..."

        bot.send_message(chat_id, reply, parse_mode="Markdown")
        bot.answer_callback_query(call.id, "Email received!")
        
    except Exception as e:
        bot.send_message(chat_id, f"Error checking mail: {str(e)}")

print("Bot is running with Mail.tm...")
bot.infinity_polling()
