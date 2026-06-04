import os
import time
import requests
import subprocess
import threading
from datetime import datetime, timedelta
import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton
from dotenv import load_dotenv

load_dotenv()

# --- CONFIGURATION ---
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
HOSTNAME = "8.8.8.8"      # Google DNS
CHECK_DELAY = 5           # Check every 5 seconds
LOG_DIR = "/mnt/usb-logs" # Folder to save CSV files

bot = telebot.TeleBot(TELEGRAM_TOKEN)

# --- DEVOPS DIAGNOSTICS MODULES ---
def get_system_status():
    """Runs native Linux commands to check Raspberry Pi health."""
    try:
       # Get CPU Temp & Assess Status
        temp_out = subprocess.check_output(['vcgencmd', 'measure_temp']).decode('utf-8')
        cpu_temp_raw = temp_out.replace('temp=', '').strip()
        
        # Strip the "'C" so we can do math on the raw number
        temp_num = float(cpu_temp_raw.replace("'C", ""))
        
        # Apply your custom thresholds
        if temp_num <= 50:
            temp_status = "(Normal / Cool) 🧊"
        elif temp_num <= 70:
            temp_status = "(Normal / Load) 🟢"
        elif temp_num <= 80:
            temp_status = "(Warm - Attention) ⚠️"
        else:
            temp_status = "(Limit exceeded!) 🔥"
            
        cpu_temp = f"{cpu_temp_raw} {temp_status}"
        
        free_out = subprocess.check_output(['free', '-m']).decode('utf-8').splitlines()[1]
        ram_parts = free_out.split()
        ram_used, ram_total = ram_parts[2], ram_parts[1]
        ram_percent = (int(ram_used) / int(ram_total)) * 100
        
        df_out = subprocess.check_output(['df', '-h', '/']).decode('utf-8').splitlines()[1]
        disk_parts = df_out.split()
        disk_used, disk_total, disk_percent = disk_parts[2], disk_parts[1], disk_parts[4]
        
        uptime_out = subprocess.check_output(['uptime', '-p']).decode('utf-8').strip()
        uptime = uptime_out.replace('up ', '')
        
        return (
            f"💻 *SYSTEM STATUS*\n"
            f"----------------------------------\n"
            f"🌡️ *CPU Temp:* {cpu_temp}\n"
            f"🧠 *RAM Used:* {ram_used}MB / {ram_total}MB ({ram_percent:.1f}%)\n"
            f"💾 *Storage:* {disk_used} / {disk_total} ({disk_percent})\n"
            f"⏱️ *Uptime:* {uptime}"
        )
    except Exception as e:
        return f"⚠️ System check failed: {e}"

def get_uptime_stats():
    """Calculates rolling uptime percentages directly from the CSV logs."""
    try:
        now = datetime.now()
        
        def calc_timeframe(days):
            total, up = 0, 0
            cutoff_time = now - timedelta(days=days)
            
            # Read back (days + 1) files to cover the exact rolling hour window
            for i in range(days + 1):
                target_date = now - timedelta(days=i)
                file_path = os.path.join(LOG_DIR, f"{target_date.strftime('%Y-%m-%d')}.csv")
                
                if os.path.exists(file_path):
                    with open(file_path, "r") as f:
                        lines = f.readlines()[1:] # Skip header
                        for line in lines:
                            parts = line.strip().split(',')
                            if len(parts) == 3:
                                date_str, time_str, status = parts
                                try:
                                    log_dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M:%S")
                                    if log_dt >= cutoff_time:
                                        total += 1
                                        if status == "connected":
                                            up += 1
                                except:
                                    continue
            score = (up / total * 100) if total > 0 else 0
            return score, total

        score_24h, total_24h = calc_timeframe(1)
        score_7d, total_7d = calc_timeframe(7)
        score_30d, total_30d = calc_timeframe(30)
        
        return (
            f"📊 *NETWORK UPTIME STATS*\n"
            f"----------------------------------\n"
            f"🔹 *Last 24 Hours:* {score_24h:.2f}% ({total_24h:,} checks)\n"
            f"🔹 *Last 7 Days:* {score_7d:.2f}% ({total_7d:,} checks)\n"
            f"🔹 *Last 30 Days:* {score_30d:.2f}% ({total_30d:,} checks)"
        )
    except Exception as e:
        return f"⚠️ Could not read logs: {e}"

# --- INTERACTIVE TELEGRAM LISTENER ---
def create_keyboard():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    # Added the two new buttons
    markup.row(KeyboardButton("📡 Ping Test"), KeyboardButton("📊 Uptime Stats"))
    markup.row(KeyboardButton("💻 System Status"))
    return markup

@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    if str(message.chat.id) == CHAT_ID:
        bot.reply_to(message, "🛡️ *ISP & Health Monitor Active*\nUse the menu buttons below.", parse_mode='Markdown', reply_markup=create_keyboard())

@bot.message_handler(func=lambda msg: msg.text in ["💻 System Status", "/status"])
def send_status(message):
    if str(message.chat.id) == CHAT_ID:
        bot.send_message(message.chat.id, get_system_status(), parse_mode='Markdown')

@bot.message_handler(func=lambda msg: msg.text in ["📊 Uptime Stats", "/stats"])
def send_stats(message):
    if str(message.chat.id) == CHAT_ID:
        bot.send_message(message.chat.id, get_uptime_stats(), parse_mode='Markdown')

@bot.message_handler(func=lambda msg: msg.text in ["📡 Ping Test", "/ping"])
def send_ping(message):
    """Performs an active, on-demand check of the internet connection."""
    if str(message.chat.id) == CHAT_ID:
        bot.send_chat_action(message.chat.id, 'typing')
        is_online = check_internet()
        if is_online:
            bot.send_message(message.chat.id, "✅ Ping successful! Your home internet is ONLINE.")
        else:
            bot.send_message(message.chat.id, "❌ Return failed. Check your home internet connection.")

def run_bot_listener():
    bot.infinity_polling()

# --- ORIGINAL ISP FUNCTIONS ---
def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    data = {"chat_id": CHAT_ID, "text": message}
    try:
        requests.post(url, data=data)
    except Exception as e:
        print(f"Failed to send Telegram: {e}")

def get_daily_filename():
    date_str = datetime.now().strftime("%Y-%m-%d")
    return os.path.join(LOG_DIR, f"{date_str}.csv")

def write_log(status):
    filename = get_daily_filename()
    if not os.path.exists(filename):
        with open(filename, "w") as f:
            f.write("Date,Time,Status\n")
            
    now = datetime.now()
    date_part = now.strftime("%Y-%m-%d")
    time_part = now.strftime("%H:%M:%S")
    
    with open(filename, "a") as f:
        f.write(f"{date_part},{time_part},{status}\n")

def check_internet():
    response = os.system(f"ping -c 1 -W 2 {HOSTNAME} > /dev/null 2>&1")
    return response == 0

# --- MAIN ENGINE START ---
if __name__ == "__main__":
    print("--- Detailed Monitor & Health Agent Started ---")
    
    bot_thread = threading.Thread(target=run_bot_listener, daemon=True)
    bot_thread.start()
    
    send_telegram("Monitor initialized. Watching connection & server vitals...")

    previous_status = True
    offline_start_time = None

    while True:
        current_status = check_internet()
        
        if current_status:
            write_log("connected")
        else:
            write_log("DISCONNECTED")

        if current_status != previous_status:
            if current_status is False:
                offline_start_time = datetime.now()
                print("Internet lost! Logging...")
            else:
                print("Internet restored.")
                if offline_start_time:
                    downtime = datetime.now() - offline_start_time
                    seconds_offline = downtime.total_seconds()
                    
                    if seconds_offline > 60:
                        nice_time = str(downtime).split('.')[0]
                        msg = f"🛰️ Internet Restored.\nWas offline for: {nice_time}\n(From {offline_start_time.strftime('%H:%M:%S')})"
                        send_telegram(msg)
                    
                    offline_start_time = None

        previous_status = current_status
        time.sleep(CHECK_DELAY)
