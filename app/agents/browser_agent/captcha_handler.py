"""
Human CAPTCHA Detector & Alert Service for Autonomous Browser Agents.
Detects Cloudflare Turnstile, Google reCAPTCHA, hCaptcha, Arkose Labs, AWS WAF,
and generic verification challenges across global career sites.

When a human verification challenge is detected:
1. Captures a diagnostic screenshot.
2. Sends an immediate priority alert email to the candidate (srinivasrao6162@gmail.com).
3. Alerts in console logs.
4. Pauses and actively polls the open CDP browser page until the user manually
   solves the CAPTCHA, then automatically resumes the application flow.
"""
import asyncio
import logging
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from playwright.async_api import Page

from app.config.settings import (
    CANDIDATE_EMAIL,
    CANDIDATE_NAME,
    REPORTS_DIR,
)
from app.services.email_service import EmailService

logger = logging.getLogger(__name__)

CAPTCHA_SCREENSHOTS_DIR = Path("screenshots/captcha_alerts")
CAPTCHA_SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)


class CaptchaHandler:
    """
    Intelligent CAPTCHA detector and human-in-the-loop coordinator.
    """

    CAPTCHA_SELECTORS = [
        # Cloudflare Turnstile & Challenges
        "iframe[src*='challenges.cloudflare.com']",
        "div#cf-turnstile",
        "div.cf-turnstile",
        "#challenge-stage",
        "#challenge-form",
        "iframe[title*='Cloudflare']",
        "div#turnstile-wrapper",
        
        # Google reCAPTCHA v2 / v3 / Enterprise
        "iframe[src*='recaptcha/api2/anchor']",
        "iframe[src*='recaptcha/api2/bframe']",
        "iframe[src*='google.com/recaptcha']",
        "div.g-recaptcha",
        "#g-recaptcha-response",
        
        # hCaptcha
        "iframe[src*='hcaptcha.com']",
        "div.h-captcha",
        "iframe[data-hcaptcha-widget-id]",
        
        # Arkose / FunCaptcha
        "iframe[src*='arkoselabs']",
        "iframe[src*='funcaptcha']",
        "#fc-iframe-wrap",
        
        # AWS WAF & Datadome & Generic
        "div#aws-waf-captcha",
        "div.aws-waf-captcha",
        "iframe[src*='datadome']",
        "iframe[src*='perimeterx']",
        "input[name*='captcha']",
    ]

    CAPTCHA_TEXT_SIGNALS = [
        "verify you are human",
        "confirm you are human",
        "complete the security check",
        "attention required! | cloudflare",
        "please verify that you are not a robot",
        "enter the characters you see below",
        "security verification",
        "please complete the captcha",
        "bot detection",
    ]

    def __init__(self, page: Page, email_service: Optional[EmailService] = None):
        self.page = page
        self.email_service = email_service or EmailService()
        self.candidate_email = CANDIDATE_EMAIL or "srinivasrao6162@gmail.com"
        self._last_alert_time = 0.0

    async def detect_captcha(self) -> Tuple[bool, str]:
        """
        Check if any known CAPTCHA widget, iframe, or challenge text is currently present on page.
        Returns (is_detected, captcha_type).
        """
        try:
            # 1. Check DOM selector matches
            for sel in self.CAPTCHA_SELECTORS:
                loc = self.page.locator(sel).first
                if await loc.count() > 0:
                    try:
                        if await loc.is_visible(timeout=300):
                            # Special case: check if reCAPTCHA checkbox is already checked
                            if "recaptcha" in sel:
                                is_checked = await self.page.evaluate(
                                    """() => {
                                        const el = document.querySelector('.recaptcha-checkbox[aria-checked="true"]');
                                        return !!el;
                                    }"""
                                )
                                if is_checked:
                                    continue
                            return True, f"Selector: {sel}"
                    except Exception:
                        continue

            # 2. Check page title & body text for Cloudflare / generic blocks
            title = (await self.page.title()).lower()
            if "just a moment..." in title or "attention required" in title or "security check" in title:
                return True, f"Title Challenge: '{title}'"

            # 3. Check for challenge iframes
            frames = self.page.frames
            for frame in frames:
                furl = frame.url.lower()
                if any(x in furl for x in ["cloudflare", "recaptcha", "hcaptcha", "arkoselabs"]):
                    return True, f"Frame URL: {furl[:60]}"

            return False, ""
        except Exception as e:
            logger.debug(f"Captcha detection check error: {e}")
            return False, ""

    async def handle_captcha_if_present(
        self,
        company: str,
        job_title: str = "",
        timeout_seconds: int = 300,
    ) -> bool:
        """
        Detects CAPTCHA. If found:
        - Sends immediate notification email with screenshot to srinivasrao6162@gmail.com
        - Emits console alert
        - Waits and polls until the user solves it in the open browser window
        - Returns True if cleared, False if timed out
        """
        detected, details = await self.detect_captcha()
        if not detected:
            return True  # No CAPTCHA, clean to proceed

        logger.warning(
            f"\n{'='*70}\n"
            f"🚨 [HUMAN CAPTCHA DETECTED] Verification required on {company} career page!\n"
            f"   Type: {details}\n"
            f"   Job: {job_title or 'Application Form'}\n"
            f"   Action Required: Solve CAPTCHA in the open Edge browser window.\n"
            f"{'='*70}"
        )

        # 1. Capture diagnostic screenshot
        ts = int(time.time())
        screenshot_path = CAPTCHA_SCREENSHOTS_DIR / f"captcha_{company.lower().replace(' ', '_')}_{ts}.png"
        try:
            await self.page.screenshot(path=str(screenshot_path), full_page=False)
            logger.info(f"📸 Saved CAPTCHA screenshot to {screenshot_path}")
        except Exception as e:
            logger.warning(f"Failed to take screenshot: {e}")
            screenshot_path = None

        # 2. Dispatch Priority Email Alert
        self._send_captcha_email_alert(company, job_title, details, str(screenshot_path) if screenshot_path else None)

        # 3. Poll and wait for human resolution (up to timeout_seconds)
        logger.info(f"⏳ Pausing agent for up to {timeout_seconds} seconds while waiting for human to solve CAPTCHA...")
        start_time = time.time()
        poll_interval = 4

        while (time.time() - start_time) < timeout_seconds:
            await asyncio.sleep(poll_interval)
            still_blocked, current_detail = await self.detect_captcha()
            if not still_blocked:
                elapsed = int(time.time() - start_time)
                logger.info(
                    f"🎉 [CAPTCHA CLEARED] Human verification resolved in {elapsed}s! "
                    f"Resuming autonomous application flow for {company}..."
                )
                await asyncio.sleep(2.0)  # Brief grace pause for page state to stabilize
                return True

            elapsed = int(time.time() - start_time)
            remaining = timeout_seconds - elapsed
            if elapsed % 20 < poll_interval:
                logger.info(f"⏳ Still waiting for CAPTCHA resolution on {company}... ({remaining}s remaining)")

        logger.error(f"❌ [CAPTCHA TIMEOUT] Verification was not resolved within {timeout_seconds}s for {company}.")
        return False

    def _send_captcha_email_alert(
        self,
        company: str,
        job_title: str,
        details: str,
        screenshot_path: Optional[str] = None,
    ):
        """
        Sends high-priority alert email to candidate to immediately solve CAPTCHA.
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        subject = f"🚨 [ACTION REQUIRED] Solve CAPTCHA for {company} ({job_title or 'Career Application'})"
        
        body = f"""Hi {CANDIDATE_NAME or 'Srinivas'},

The Autonomous Career Sites Application Agent has encountered a Human CAPTCHA / Bot Verification check while applying for a role on:

🏢 Company: {company}
💼 Role: {job_title or 'Financial Analyst / Targeted Finance Role'}
🕒 Time Detected: {now}
🛡️ Verification Type: {details}
🌐 Current Page: {self.page.url}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ACTION REQUIRED:
1. Look at your open Microsoft Edge browser window (port 9222).
2. Click the verification checkbox ("Verify you are human") or solve the puzzle.
3. The agent is actively watching the page and will AUTOMATICALLY RESUME the application submission as soon as you clear it!
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

The agent will wait up to 5 minutes before safely moving to the next company.

Best regards,
Autonomous Job Application Assistant
"""
        try:
            sent = self.email_service.send_email(
                to_email=self.candidate_email,
                subject=subject,
                body=body,
                attachment_path=screenshot_path,
            )
            if sent:
                logger.info(f"📧 [Email Alert Sent] Dispatched urgent CAPTCHA notification to {self.candidate_email}")
            else:
                logger.warning(f"⚠️ [Email Alert Failed] Could not dispatch email to {self.candidate_email}")
        except Exception as e:
            logger.error(f"Error sending CAPTCHA email alert: {e}")
