import sys
import os

# Add current directory to path so we can import 'app'
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.google_auth import get_credentials
from app.config import get_settings

GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
CALENDAR_SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]

def main():
    print("=== Assistant Authentication Setup ===")
    print("This script will help you authorize the assistant for a new Gmail account.")
    print("It will open your web browser for login.\n")
    
    try:
        settings = get_settings()
        scopes = sorted(set(GMAIL_SCOPES + CALENDAR_SCOPES))
        
        # Check if credentials.json exists
        if not os.path.exists(settings.google_credentials_path):
            print(f"ERROR: '{settings.google_credentials_path}' not found.")
            print("Please ensure you have downloaded your Google Cloud credentials and placed them in the root directory.")
            return

        print(f"Target Token File: {settings.google_token_path}")
        
        # This will trigger the OAuth flow
        creds = get_credentials(
            scopes,
            settings.google_credentials_path,
            settings.google_token_path,
        )
        
        if creds and creds.valid:
            print("\nSUCCESS! Authentication complete.")
            print(f"Token saved to: {settings.google_token_path}")
            print("\nYou can now run 'python main.py --once' to test the assistant.")
        else:
            print("\nERROR: Authentication failed or credentials are invalid.")
            
    except Exception as e:
        print(f"\nAn error occurred during setup: {str(e)}")

if __name__ == "__main__":
    main()
