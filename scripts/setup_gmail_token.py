"""
Gmail Configuration Guide.
The AI Job Agent uses direct, permanent Gmail App Passwords (SMTP) for sending cold outreach and alerts.

Usage:
    python scripts/setup_gmail_token.py
"""
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.config.settings import EMAIL_ADDRESS, GMAIL_APP_PASSWORD


def main():
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    print("\n" + "=" * 65)
    print("🔑 GMAIL CONFIGURATION STATUS")
    print("=" * 65)
    print("Note: The AI Job Agent now uses permanent Google App Passwords via SMTP.")
    print("No OAuth tokens or client secrets are required.\n")
    print(f"Current Configured Email:        {EMAIL_ADDRESS or 'NOT SET'}")
    print(f"Current App Password Configured: {'✅ YES' if GMAIL_APP_PASSWORD else '❌ NOT SET'}")
    print("\nHow each candidate gets a Google App Password (takes 1 minute):")
    print("1. Visit https://myaccount.google.com/security")
    print("2. Ensure 2-Step Verification is turned ON.")
    print("3. Search for 'App passwords' or visit https://myaccount.google.com/apppasswords")
    print("4. Name it 'AI Job Agent' and click Create.")
    print("5. Copy the 16-character password and paste it into candidates.json or .env.")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()
