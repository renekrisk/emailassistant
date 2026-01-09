from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any

from googleapiclient.discovery import build
import logging

logger = logging.getLogger("Assistant.Calendar")


@dataclass
class CalendarEvent:
    event_id: str
    summary: str
    start: str
    end: str
    location: str


def build_calendar_service(creds):
    return build("calendar", "v3", credentials=creds)


def fetch_upcoming_events(service, window_hours: int) -> List[CalendarEvent]:
    """Fetches upcoming events from all available calendars."""
    now = datetime.now(timezone.utc)
    time_min = now.isoformat()
    time_max = (now + timedelta(hours=window_hours)).isoformat()

    try:
        # Get all calendars in the user's list
        calendar_list = service.calendarList().list().execute()
        calendars = calendar_list.get("items", [])
    except Exception:
        # Fallback to just primary if calendarList fails
        calendars = [{"id": "primary"}]

    all_events: List[CalendarEvent] = []
    seen_event_ids = set()

    for calendar in calendars:
        calendar_id = calendar.get("id")
        try:
            events_result = (
                service.events()
                .list(
                    calendarId=calendar_id,
                    timeMin=time_min,
                    timeMax=time_max,
                    singleEvents=True,
                    orderBy="startTime",
                )
                .execute()
            )

            items = events_result.get("items", [])
            for item in items:
                event_id = item.get("id")
                # Deduplicate based on ID (to handle shared events across calendars)
                if event_id and event_id in seen_event_ids:
                    continue
                seen_event_ids.add(event_id)

                start = item.get("start", {}).get("dateTime") or item.get("start", {}).get("date")
                end = item.get("end", {}).get("dateTime") or item.get("end", {}).get("date")
                all_events.append(
                    CalendarEvent(
                        event_id=event_id or "",
                        summary=item.get("summary", "(no title)"),
                        start=start or "",
                        end=end or "",
                        location=item.get("location", ""),
                    )
                )
        except Exception:
            # Skip calendars that the user might not have full access to
            continue

    # Sort all aggregated events by start time
    all_events.sort(key=lambda x: x.start)
    return all_events


def create_event(service, event_data: Dict[str, Any]) -> str:
    """
    Creates a new event in the primary calendar.
    Requires Write Access scope.
    """
    summary = event_data.get("summary", "New Event")
    start_time = event_data.get("start_time")
    end_time = event_data.get("end_time")
    location = event_data.get("location", "")
    description = event_data.get("description", "Created by AI Assistant")

    if not start_time or not end_time:
        logger.warning(f"Skipping event '{summary}': Missing start/end time.")
        return ""

    # Check for basic collision (same titie, same start time)
    # We fetch events around that time to check
    try:
        start_dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        time_min = (start_dt - timedelta(minutes=5)).isoformat()
        time_max = (start_dt + timedelta(minutes=5)).isoformat()
        
        existing = service.events().list(
            calendarId='primary',
            timeMin=time_min,
            timeMax=time_max,
            singleEvents=True,
            q=summary # Basic search query
        ).execute()
        
        if existing.get('items'):
            logger.info(f"Skipping duplicate event: {summary} (already exists at {start_time})")
            return f"Skipped (Duplicate): {summary}"

    except Exception as e:
        logger.warning(f"Collision check failed: {e}. Proceeding with creation.")


    # Construct the event body
    body = {
        'summary': summary,
        'location': location,
        'description': description,
        'start': {
            'dateTime': start_time,
            'timeZone': 'UTC', # Assuming UTC from AI, or adjust if needed
        },
        'end': {
            'dateTime': end_time,
            'timeZone': 'UTC',
        },
    }

    try:
        created_event = service.events().insert(calendarId='primary', body=body).execute()
        logger.info(f"Created event: {created_event.get('htmlLink')}")
        return f"Created: {summary}"
    except Exception as e:
        logger.error(f"Failed to create event: {e}")
        return f"Failed: {summary}"
