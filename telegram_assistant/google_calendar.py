import datetime
import os.path
import urllib.parse
from zoneinfo import ZoneInfo
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/calendar.readonly']
TZ = ZoneInfo("Europe/Berlin")

def get_calendar(days_offset=0):
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0, open_browser=False)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())

    try:
        service = build('calendar', 'v3', credentials=creds)

        now_berlin = datetime.datetime.now(TZ)
        target_date = now_berlin + datetime.timedelta(days=days_offset)
        
        start_of_day = target_date.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        end_of_day = target_date.replace(hour=23, minute=59, second=59, microsecond=0).isoformat()

        calendar_list = service.calendarList().list().execute()
        calendars = calendar_list.get('items', [])
        
        all_events = []
        
        for calendar in calendars:
            if calendar.get('hidden', False):
                continue
                
            cal_id = calendar['id']
            events_result = service.events().list(
                calendarId=cal_id, timeMin=start_of_day, timeMax=end_of_day,
                singleEvents=True, orderBy='startTime'
            ).execute()
            
            all_events.extend(events_result.get('items', []))
            
        def get_start_time(event):
            return event['start'].get('dateTime', event['start'].get('date'))
            
        all_events.sort(key=get_start_time)
        
        if days_offset == 0:
            day_word = "Today's"
        elif days_offset == 1:
            day_word = "Tomorrow's"
        else:
            day_word = target_date.strftime("%A") + "'s"

        if not all_events:
            return f"🗓️ <b>{day_word} Schedule:</b>\nNo events scheduled! 🎉\n"

        report = f"🗓️ <b>{day_word} Schedule:</b>\n"
        for event in all_events:
            start = event['start'].get('dateTime', event['start'].get('date'))
            if 'T' in start:
                # Handle Google's UTC 'Z' marker and convert explicitly to local Berlin time
                clean_start = start.replace('Z', '+00:00')
                dt = datetime.datetime.fromisoformat(clean_start)
                dt_local = dt.astimezone(TZ)
                time_str = dt_local.strftime("%H:%M")
            else:
                time_str = "All Day"
                
            # Process Location for Google Maps Hyperlink
            location = event.get('location')
            location_tag = ""
            if location:
                safe_address = urllib.parse.quote(location)
                maps_url = f"https://www.google.com/maps/search/?api=1&query={safe_address}"
                location_tag = f" - <a href='{maps_url}'>📍 Go</a>"
                
            report += f"• {time_str} - {event['summary']}{location_tag}\n"
            
        return report

    except Exception as e:
        return f"⚠️ Calendar error: {e}"
