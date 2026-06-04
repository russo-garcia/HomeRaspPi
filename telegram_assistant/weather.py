import requests
from datetime import datetime, timedelta

TIMEZONE = "Europe/Berlin"

WMO_CODES = {
    0: ("Clear", "☀️"), 1: ("Clear", "🌤️"), 2: ("Cloudy", "⛅"),
    3: ("Cloudy", "☁️"), 45: ("Fog", "🌫️"), 48: ("Fog", "🌫️"),
    51: ("Drizzle", "🌦️"), 53: ("Drizzle", "🌧️"), 55: ("Drizzle", "🌧️"),
    61: ("Lt Rain", "🌧️"), 63: ("Rain", "🌧️"), 65: ("Hv Rain", "🌧️"),
    80: ("Showers", "🌦️"), 81: ("Showers", "🌦️"), 82: ("Hv Showers", "🌧️"),
    95: ("Thunder", "⛈️"),
}

def get_wmo_string(code):
    desc, emoji = WMO_CODES.get(code, ("Cloudy", "🌤️"))
    return f"{emoji}{desc}"

def fetch_weather_data(lat, lon):
    # Upgraded URL: fetches 10 days and includes daily rain probability + daily weather code
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&"
        f"current=temperature_2m&"
        f"daily=temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,weather_code&"
        f"hourly=temperature_2m,precipitation_probability,weather_code&"
        f"timezone={TIMEZONE}&forecast_days=10"
    )
    response = requests.get(url)
    response.raise_for_status()
    return response.json()

def get_daily_weather(lat, lon, days_offset=0):
    try:
        data = fetch_weather_data(lat, lon)
        current_temp = data['current']['temperature_2m'] if days_offset == 0 else "N/A"
        high_temp = data['daily']['temperature_2m_max'][days_offset]
        low_temp = data['daily']['temperature_2m_min'][days_offset]
        precip = data['daily']['precipitation_sum'][days_offset]
        
        target_date = (datetime.now() + timedelta(days=days_offset)).strftime("%Y-%m-%d")
        day_word = "Today" if days_offset == 0 else "Tomorrow"

        report = f"🌤️ <b>Weather {day_word}</b>\n"
        if days_offset == 0:
            report += f"Currently: {current_temp}°C\n"
            
        report += (
            f"High: {high_temp}°C | Low: {low_temp}°C\n"
            f"Expected Rain: {precip}mm\n\n"
            f"🌤️ <b>HOUR-BY-HOUR FORECAST:</b>\n"
        )
        
        hourly_rows = []
        for t, temp, prob, code in zip(
            data['hourly']['time'], data['hourly']['temperature_2m'],
            data['hourly']['precipitation_probability'], data['hourly']['weather_code']
        ):
            if t.startswith(target_date):
                hour_int = int(t.split("T")[1].split(":")[0])
                if 6 <= hour_int <= 22: 
                    desc = get_wmo_string(code)
                    hourly_rows.append(f"<code>{t.split('T')[1]}|{round(temp):2d}°C|💧{prob:2d}%|{desc}</code>")
                    
        return report + "\n".join(hourly_rows)
    except Exception as e:
        return f"⚠️ Weather error: {e}"

def get_6_hour_outlook(lat, lon):
    try:
        data = fetch_weather_data(lat, lon)
        current_hour_dt = datetime.now().replace(minute=0, second=0, microsecond=0)
        
        report = f"🔄 <b>6-HOUR OUTLOOK</b>:\n----------------------------------\n"
        outlook_rows, count = [], 0
        
        for t, temp, prob, code in zip(
            data['hourly']['time'], data['hourly']['temperature_2m'],
            data['hourly']['precipitation_probability'], data['hourly']['weather_code']
        ):
            t_dt = datetime.strptime(t, "%Y-%m-%dT%H:%M")
            if t_dt >= current_hour_dt and count < 6:
                desc = get_wmo_string(code)
                outlook_rows.append(f"<code>{t_dt.strftime('%H:%M')}|{round(temp):2d}°C|💧{prob:2d}%|{desc}</code>")
                count += 1
                
        return report + "\n".join(outlook_rows)
    except Exception as e:
        return f"⚠️ Outlook error: {e}"

def get_10_day_forecast(lat, lon):
    """Compiles a compact 10-day outlook."""
    try:
        data = fetch_weather_data(lat, lon)
        report = f"📅 <b>10-DAY FORECAST</b>\n----------------------------------\n"
        rows = []
        
        for t, max_t, min_t, prob, code in zip(
            data['daily']['time'], 
            data['daily']['temperature_2m_max'],
            data['daily']['temperature_2m_min'],
            data['daily']['precipitation_probability_max'],
            data['daily']['weather_code']
        ):
            # Convert '2026-05-31' to 'Sun 31'
            dt = datetime.strptime(t, "%Y-%m-%d")
            day_str = dt.strftime("%a %d") 
            
            # Extract just the emoji to save space
            _, emoji = WMO_CODES.get(code, ("Cloudy", "🌤️"))
            
            # Formatted exactly as: Day | % rain | symbol | max min
            # Using 3d and 2d formatting keeps the columns perfectly aligned visually
            rows.append(f"<code>{day_str}|💧{prob:3d}%| {emoji} |{round(max_t):2d}° {round(min_t):2d}°</code>")

        return report + "\n".join(rows)
    except Exception as e:
        return f"⚠️ 10-Day error: {e}"
