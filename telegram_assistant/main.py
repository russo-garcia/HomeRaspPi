import telebot
import json
import os
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from telebot.types import ReplyKeyboardMarkup, KeyboardButton
from dotenv import load_dotenv
import google.generativeai as genai

load_dotenv()

# Imported the new 10-day function
from weather import get_daily_weather, get_6_hour_outlook, get_10_day_forecast
from google_calendar import get_calendar

BOT_TOKEN = os.getenv("BOT_TOKEN")
MY_CHAT_ID = os.getenv("MY_CHAT_ID")
bot = telebot.TeleBot(BOT_TOKEN)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=GEMINI_API_KEY)
ai_model = genai.GenerativeModel('gemini-2.5-flash')

user_coords = {"lat": 53.5511, "lon": 9.9937}

if os.path.exists("location.json"):
    with open("location.json", "r") as f:
        user_coords = json.load(f)

def create_keyboard():
    """Generates the permanent bottom buttons in Telegram."""
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row(KeyboardButton("🗓️ Today"), KeyboardButton("📆 Tomorrow"))
    markup.row(KeyboardButton("📊 10-Days"), KeyboardButton("🌴 Weekend"))
    markup.row(KeyboardButton("🔄 Update"), KeyboardButton("📍 Send Location", request_location=True))
    return markup

def compile_digest(days_offset=0):
    target_date = datetime.now() + timedelta(days=days_offset)
    date_str = target_date.strftime("%A, %d %B %Y").upper()

    header = "MORNING DIGEST" if days_offset == 0 else "EVENING PREVIEW"
    icon = "🌅" if days_offset == 0 else "🌙"

    calendar_report = get_calendar(days_offset)
    weather_report = get_daily_weather(user_coords['lat'], user_coords['lon'], days_offset)

    # Let Gemini generate a quick, smart 1-2 sentence overview of the day
    try:
        prompt = f"""
        Review this schedule and weather data and give a very brief, friendly 1-2 sentence commentary.
        Schedule: {calendar_report}
        Weather: {weather_report}
        CRITICAL: Do NOT use markdown or bold asterisks. Keep it tight and conversational.
        """
        gemini_comment = ai_model.generate_content(prompt).text.strip()
        ai_intro = f"\n✨ <i>{gemini_comment}</i>\n"
    except Exception:
        ai_intro = "\n"

    return f"{icon} <b>{header}</b>\n<b>{date_str}</b>\n----------------------------------{ai_intro}\n{calendar_report}\n{weather_report}"

def compile_weekend_digest():
    try:
        # 1. Calculate how many days away Saturday (5) and Sunday (6) are
        now = datetime.now(TZ)
        today_weekday = now.weekday() 
        
        days_to_sat = (5 - today_weekday) % 7
        days_to_sun = (6 - today_weekday) % 7
        
        # 2. Grab the raw weather data
        weather_sat = get_daily_weather(user_coords['lat'], user_coords['lon'], days_to_sat)
        weather_sun = get_daily_weather(user_coords['lat'], user_coords['lon'], days_to_sun)
        
        # 3. Let Gemini write the conversational summary
        prompt = f"""
        Write a short, friendly weather forecast for this weekend. 
        Saturday data: {weather_sat}
        Sunday data: {weather_sun}
        Format it as a single conversational paragraph. 
        CRITICAL: Do NOT use markdown (no asterisks or bold text). Use emojis naturally.
        """
        weather_summary = ai_model.generate_content(prompt).text.strip()
        
        # 4. Grab the safe, hyperlinked calendar data
        cal_sat = get_calendar(days_to_sat)
        cal_sun = get_calendar(days_to_sun)
        
        # 5. Format the header dates (e.g., Saturday, Jun 13)
        date_sat = (now + timedelta(days=days_to_sat)).strftime("%A, %b %d")
        date_sun = (now + timedelta(days=days_to_sun)).strftime("%A, %b %d")
        
        # 6. Assemble the final Masterpiece
        msg = f"🌴 <b>Weekend Digest | {date_sat} - {date_sun}</b>\n\n"
        msg += f"{weather_summary}\n\n"
        msg += f"<b>Your Events:</b>\n\n"
        msg += f"{cal_sat}\n"
        msg += f"{cal_sun}"
        
        return msg

    except Exception as e:
        return f"⚠️ Weekend Digest error: {e}"

# ─── TELEGRAM LISTENERS ───

@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    bot.reply_to(message, "👋 Welcome to Assistant V2.0! Use the buttons below.", reply_markup=create_keyboard())

@bot.message_handler(content_types=['location'])
def handle_location(message):
    global user_coords
    user_coords['lat'] = message.location.latitude
    user_coords['lon'] = message.location.longitude

    with open("location.json", "w") as f:
        json.dump(user_coords, f)

    bot.reply_to(message, "✅ Exact GPS location saved! Your weather data is now pin-pointed.", reply_markup=create_keyboard())

@bot.message_handler(func=lambda msg: msg.text in ["🔄 Update", "/update"])
def send_update(message):
    bot.send_message(message.chat.id, get_6_hour_outlook(user_coords['lat'], user_coords['lon']), parse_mode='HTML')

@bot.message_handler(func=lambda msg: msg.text in ["🗓️ Today", "/today"])
def send_today(message):
    bot.send_message(message.chat.id, compile_digest(0), parse_mode='HTML')

@bot.message_handler(func=lambda msg: msg.text in ["📆 Tomorrow", "/tomorrow"])
def send_tomorrow(message):
    bot.send_message(message.chat.id, compile_digest(1), parse_mode='HTML')

@bot.message_handler(func=lambda message: message.text == '🌴 Weekend')
def send_weekend_update(message):
    # Show the "typing..." animation while Gemini writes the weather paragraph
    bot.send_chat_action(message.chat.id, 'typing') 
    
    # Call the hybrid function we built
    digest = compile_weekend_digest()
    
    # Send the final masterpiece to Telegram (ensure HTML is enabled for the Map links!)
    bot.send_message(message.chat.id, digest, parse_mode='HTML', disable_web_page_preview=True)

# --- NEW 10-DAY LISTENER ---
@bot.message_handler(func=lambda msg: msg.text in ["📊 10-Days", "/10days"])
def send_10_days(message):
    bot.send_message(message.chat.id, get_10_day_forecast(user_coords['lat'], user_coords['lon']), parse_mode='HTML')

# --- THE AI BRAIN (Must be the last listener!) ---
@bot.message_handler(func=lambda msg: True)
def handle_natural_language(message):
    # Show the "typing..." status in Telegram so you know it's thinking
    bot.send_chat_action(message.chat.id, 'typing') 

    try:
        # 1. Gather the invisible context
        cal_today = get_calendar(0)
        cal_tomorrow = get_calendar(1)
        weather_today = get_daily_weather(user_coords['lat'], user_coords['lon'], 0)
        weather_tomorrow = get_daily_weather(user_coords['lat'], user_coords['lon'], 1)
#       weather_context = get_6_hour_outlook(user_coords['lat'], user_coords['lon'])
        current_time = datetime.now().strftime("%H:%M")

        # 2. Build the secret System Prompt
        system_prompt = f"""
        You are an elite, concise personal assistant.
        The current time is {current_time}.
       
       [TODAY'S DATA]
        Schedule: {cal_today}
        Weather: {weather_today}
        
        [TOMORROW'S DATA]
        Schedule: {cal_tomorrow}
        Weather: {weather_tomorrow}
        
        The user just sent this message: "{message.text}"
        
        Analyze the schedule and weather to answer the user directly and naturally. 
        CRITICAL: Do NOT use markdown formatting (no asterisks, no underscores). Use plain text and emojis only.
        """

        # 3. Fire it off to Gemini
        response = ai_model.generate_content(system_prompt)
        
        # 4. Deliver the answer
        bot.reply_to(message, response.text)

    except Exception as e:
        bot.reply_to(message, f"🧠 AI Engine hiccup: {e}")

# ─── AUTOMATED ALARMS ───

def scheduled_morning_alarm():
    try:
        bot.send_message(MY_CHAT_ID, compile_digest(0), parse_mode='HTML')
    except Exception as e:
        print(f"Morning alarm failed: {e}")

def scheduled_evening_alarm():
    try:
        bot.send_message(MY_CHAT_ID, compile_digest(1), parse_mode='HTML')
    except Exception as e:
        print(f"Evening alarm failed: {e}")

if __name__ == "__main__":
    scheduler = BackgroundScheduler()
    scheduler.add_job(scheduled_morning_alarm, 'cron', hour=5, minute=15)
    scheduler.add_job(scheduled_evening_alarm, 'cron', hour=21, minute=0)
    scheduler.start()

    print("🚀 Bot online. Listening for buttons and location pins...")
    bot.infinity_polling(timeout=10)
