import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    google_credentials_path: str
    google_token_path: str
    telegram_bot_token: str
    telegram_chat_id: str
    timezone: str
    summary_window_hours: int
    gemini_api_key: str
    groq_api_key: str
    ai_provider: str # 'gemini' or 'groq'


def get_settings() -> Settings:
    return Settings(
        google_credentials_path=os.getenv("GOOGLE_CREDENTIALS_PATH", "./credentials.json"),
        google_token_path=os.getenv("GOOGLE_TOKEN_PATH", "./data/token.json"),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
        timezone=os.getenv("TIMEZONE", "Africa/Nairobi"),
        summary_window_hours=int(os.getenv("SUMMARY_WINDOW_HOURS", "24")),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        ai_provider=os.getenv("AI_PROVIDER", "groq"),
    )
