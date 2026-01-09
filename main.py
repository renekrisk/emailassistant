"""
Jarvis - Personal Assistant
Main Entry Point

@author: Chris (with some AI help)
@desc: Orchestrates email analysis, calendar sync, and Telegram notifications.
"""
import argparse
import os
import logging
import sys

from app.calendar_client import build_calendar_service, fetch_upcoming_events
from app.config import get_settings
from app.gmail_client import build_gmail_service, fetch_recent_emails, cleanup_old_attachments
from app.google_auth import get_credentials
from app.notify import send_telegram_message, render_briefing
from app.scheduler import run_daily
from app.summarize import summarize_emails_structured

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("assistant.log")
    ]
)
logger = logging.getLogger("Assistant")

GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
CALENDAR_SCOPES = ["https://www.googleapis.com/auth/calendar"] # Write access


def run_summary() -> None:
    logger.info("Starting daily summary generation...")
    try:
        settings = get_settings()
        scopes = sorted(set(GMAIL_SCOPES + CALENDAR_SCOPES))
        creds = get_credentials(
            scopes,
            settings.google_credentials_path,
            settings.google_token_path,
        )

        gmail_service = build_gmail_service(creds)
        calendar_service = build_calendar_service(creds)

        attachment_dir = os.path.join("data", "attachments")
        logger.info("Fetching recent emails...")
        emails = fetch_recent_emails(gmail_service, settings.summary_window_hours, attachment_dir)
        
        logger.info("Fetching upcoming events...")
        events = fetch_upcoming_events(calendar_service, settings.summary_window_hours)

        provider = settings.ai_provider
        api_key = settings.groq_api_key if provider == "groq" else settings.gemini_api_key

        logger.info(f"Building summary via {provider.capitalize()} (Structured Mode)...")
        
        # 1. Get Structured Data (JSON)
        summary_data = summarize_emails_structured(emails, events, provider, api_key)
        
        # 2. AUTO-CREATE EVENTS
        suggested = summary_data.get("suggested_events", [])
        if suggested:
            logger.info(f"Found {len(suggested)} suggested events. Creating...")
            from app.calendar_client import create_event # Delayed import to avoid circular issues
            created_count = 0
            for event_data in suggested:
                result = create_event(calendar_service, event_data)
                if "Created" in result:
                    created_count += 1
            if created_count > 0:
                logger.info(f"Successfully added {created_count} events to Primary Calendar.")

        # 3. Render into HTML
        final_html = render_briefing(summary_data, events, provider)
        
        logger.info("Sending notification to Telegram...")
        send_telegram_message(settings.telegram_bot_token, settings.telegram_chat_id, final_html)
        logger.info("Summary successfully sent.")

        # Cleanup attachments older than 7 days
        cleanup_old_attachments(attachment_dir, max_age_days=7)
        
    except Exception as e:
        logger.exception(f"Failed to run summary: {str(e)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily email and calendar assistant")
    parser.add_argument("--once", action="store_true", help="Run the summary once")
    parser.add_argument("--schedule", action="store_true", help="Run daily at 7am EAT")
    parser.add_argument("--hour", type=int, default=7, help="Hour for daily run")
    parser.add_argument("--minute", type=int, default=0, help="Minute for daily run")
    args = parser.parse_args()

    if args.once:
        run_summary()
        return

    if args.schedule:
        settings = get_settings()
        logger.info(f"Scheduling daily run at {args.hour:02d}:{args.minute:02d} in {settings.timezone}")
        run_daily(run_summary, settings.timezone, args.hour, args.minute)
        return

    parser.print_help()


if __name__ == "__main__":
    main()

