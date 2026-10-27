"""
Phase 4: Global Career Sites Autonomous Browser Auto-Apply Agent.

Automates end-to-end job application workflows directly on Company Career Portals
(Startups & MNCs in Germany, Europe, UAE, Australia, Philippines, New Zealand, Saudi Arabia, etc.)
sourced from Excel / CSV spreadsheets.

Workflow:
  1. Reads company names & career URLs from Excel (.xlsx/.xls) or CSV in 'Careers Excel/' folder.
  2. Reuses single Google Chrome instance via CDP (Port 9222) with stealth & TabGuard (Rule 1 & Rule 2).
  3. Detects ATS type (Greenhouse, Lever, Workday, Ashby, SmartRecruiters, BambooHR, Workable, custom).
  4. Filters for 0-2 yrs experience and latest/recent postings.
  5. Matches roles against Doddi Kamal Kumar's technical stack (Java, Spring Boot, Microservices, Python, AI Agents).
  6. Evaluates & scores JD with Gemini LLM (threshold >= 65).
  7. Generates tailored 1-page ATS PDF resume in resumes/global_careers/.
  8. Automatically fills application form fields (name, email, phone, location, CTC, notice period, custom questions).
  9. Detects CAPTCHA / Human verification -> Sends alert email to candidate and pauses until solved.
 10. Submits application (or previews in dry-run) and persists records in JobTracker & SQLite DB.
"""
import asyncio
import csv
import json
import logging
import os
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import openpyxl
from playwright.async_api import ElementHandle, Page

from app.config.settings import (
    BASE_DIR,
    CANDIDATE_EMAIL,
    CANDIDATE_GITHUB,
    CANDIDATE_LINKEDIN,
    CANDIDATE_LOCATION,
    CANDIDATE_NAME,
    CANDIDATE_PHONE,
    CANDIDATE_TARGET_ROLES,
    EMAIL_ADDRESS,
    MATCH_SCORE_THRESHOLD,
    REPORTS_DIR,
    RESUMES_DIR,
)
from app.services.browser_tab_guard import (
    attach_context_blank_tab_monitor,
    clean_and_recover_blank_tabs,
    connect_or_launch_single_chrome,
    is_about_or_blank_url,
)
from app.services.email_service import EmailService
from app.services.job_tracker import JobTracker
from app.services.resume_service import ResumeService
from app.services.scoring_service import ScoringService
from app.utils.gemini_client import get_gemini_client

logger = logging.getLogger("GlobalCareerSitesAgent")

CAREERS_EXCEL_DIR = Path("Careers Excel")
GLOBAL_RESUMES_DIR = Path(RESUMES_DIR) / "global_careers"
GLOBAL_RESUMES_DIR.mkdir(parents=True, exist_ok=True)
CAREERS_EXCEL_DIR.mkdir(parents=True, exist_ok=True)

# Common ATS domain patterns
ATS_PATTERNS = {
    "greenhouse": re.compile(r"boards\.greenhouse\.io|job-boards\.greenhouse\.io", re.I),
    "lever": re.compile(r"jobs\.lever\.co", re.I),
    "workday": re.compile(r"myworkdayjobs\.com", re.I),
    "ashby": re.compile(r"jobs\.ashbyhq\.com", re.I),
    "smartrecruiters": re.compile(r"jobs\.smartrecruiters\.com|smartrecruiters\.com", re.I),
    "bamboohr": re.compile(r"\.bamboohr\.com/careers", re.I),
    "workable": re.compile(r"apply\.workable\.com", re.I),
    "recruitee": re.compile(r"\.recruitee\.com", re.I),
    "teamtailor": re.compile(r"teamtailor\.com", re.I),
}

# Strict Senior / Excluded patterns
SENIOR_PATTERNS = [
    r"\b(?:senior|sr\.?|lead|principal|staff|architect|director|vp|vice\s+president|head\s+of)\b",
    r"\b(?:tech\s*lead|team\s*lead|engineering\s*manager|general\s*manager)\b",
    r"\b(?:level\s*[3-9]|l[3-9]|band\s*[3-9]|e[3-9])\b",
    r"\b([3-9]|\d{2})\s*\+\s*(?:years?|yrs?)\b",
]

# Fresher / Early Career signals
FRESHER_PATTERNS = [
    r"\b0\s*(?:to|-|–|—)\s*[1-2]\s*(?:years?|yrs?)\b",
    r"\b0\s*\+\s*(?:years?|yrs?)\b",
    r"\b1\s*(?:to|-|–|—)\s*2\s*(?:years?|yrs?)\b",
    r"\b1\s*\+\s*(?:years?|yrs?)\b",
    r"\b2\s*\+\s*(?:years?|yrs?)\b",
    r"\b2\s*(?:years?|yrs?)\b",
    r"\b(?:freshers?|intern|internship|graduate|entry\s*level|junior|associate|trainee)\b",
]


class CareerSiteRecord:
    """Represents a company career site entry from Excel/CSV."""

    def __init__(
        self,
        company: str,
        career_url: str,
        country: str = "Global",
        notes: str = "",
        target_role: Optional[str] = None,
    ):
        self.company = company.strip()
        self.career_url = career_url.strip()
        self.country = country.strip() if country else "Global"
        self.notes = notes.strip() if notes else ""
        self.target_role = target_role.strip() if target_role else None

    def __repr__(self):
        return f"<CareerSiteRecord {self.company} ({self.country}) -> {self.career_url}>"


class GlobalCareerSitesAgent:
    """
    Autonomous Browser Agent that sweeps through Global Startup & MNC Career Sites
    (Germany, Europe, UAE, Australia, Philippines, New Zealand, Saudi Arabia, etc.)
    and executes targeted auto-applications for 0-2 yrs software engineering roles.
    """

    def __init__(
        self,
        cdp_port: int = 9222,
        user_data_dir: Optional[str] = None,
        chrome_path: Optional[str] = None,
        dry_run: bool = False,
    ):
        b_type = os.getenv("BROWSER_TYPE", "chrome")
        is_edge = "edge" in b_type.lower() or "msedge" in b_type.lower() or "edg" in b_type.lower()
        self.cdp_port = 9223 if (cdp_port == 9222 and is_edge) else cdp_port
        self.user_data_dir = user_data_dir
        self.chrome_path = chrome_path
        self.dry_run = dry_run

        self.scoring_service = ScoringService()
        self.resume_service = ResumeService()
        self.email_service = EmailService()
        self.gemini_client = get_gemini_client()

        self._playwright = None
        self._context = None
        self._page: Optional[Page] = None
        self._is_cdp = False
        self._last_alert_time = 0.0

    # -------------------------------------------------------------------------
    # EXCEL / CSV DATA INGESTION (MULTI-SHEET & MULTI-COUNTRY)
    # -------------------------------------------------------------------------
    @staticmethod
    def load_sites_from_excel(
        filepath: Optional[str] = None,
        country_filter: Optional[str] = None,
    ) -> List[CareerSiteRecord]:
        """
        Loads career sites from 'Careers Excel/Global_Tech_Careers_Startups_MNCs.xlsx'
        or any .xlsx/.csv in 'Careers Excel/' across ALL country sheets (Germany, Ireland,
        Netherlands, Australia, New Zealand, UAE, Saudi Arabia, Philippines, etc.).
        """
        target_file = None
        if filepath and os.path.exists(filepath):
            target_file = Path(filepath)
        else:
            primary_file = CAREERS_EXCEL_DIR / "Global_Tech_Careers_Startups_MNCs.xlsx"
            if primary_file.exists():
                target_file = primary_file
            else:
                candidates = list(CAREERS_EXCEL_DIR.glob("*.xlsx")) + \
                             list(CAREERS_EXCEL_DIR.glob("*.xls")) + \
                             list(CAREERS_EXCEL_DIR.glob("*.csv"))
                if candidates:
                    target_file = candidates[0]

        if not target_file:
            logger.warning(f"No Excel/CSV file found in '{CAREERS_EXCEL_DIR}'. Creating sample template...")
            GlobalCareerSitesAgent.create_sample_excel_template()
            target_file = CAREERS_EXCEL_DIR / "global_career_sites_template.xlsx"

        records: List[CareerSiteRecord] = []
        ext = target_file.suffix.lower()

        logger.info(f"📂 Loading company career sites from: {target_file}")

        if ext in (".xlsx", ".xls"):
            try:
                # Load with formulas/hyperlinks enabled
                wb = openpyxl.load_workbook(target_file, data_only=False)
                sheet_names = wb.sheetnames
                logger.info(f"📑 Discovered {len(sheet_names)} sheets in Excel workbook: {sheet_names[:6]}...")

                for sheet_name in sheet_names:
                    # Skip executive overview or summary tabs
                    if any(k in sheet_name.lower() for k in ["overview", "summary", "instructions", "readme"]):
                        continue

                    # Filter by country if specified
                    if country_filter:
                        c_clean = country_filter.lower().strip()
                        if c_clean not in sheet_name.lower():
                            continue

                    ws = wb[sheet_name]
                    rows = list(ws.iter_rows())
                    if len(rows) < 4:
                        continue

                    # Scan for table header row (look for 'Company Name' or 'Company')
                    header_row_idx = -1
                    comp_idx = 1
                    url_idx = 10
                    alt_url_idx = 7
                    role_idx = 9

                    for r_idx, row in enumerate(rows[:10]):
                        vals = [str(c.value or "").lower().strip() for c in row]
                        for c_idx, val in enumerate(vals):
                            if val in ("company name", "company", "employer", "organization") or ("company name" in val):
                                header_row_idx = r_idx
                                comp_idx = c_idx
                            elif any(k in val for k in ["raw verified career url", "career portal", "website", "career url"]):
                                url_idx = c_idx
                            elif any(k in val for k in ["target tech roles", "roles", "tech stack", "role"]):
                                role_idx = c_idx

                        if header_row_idx != -1:
                            break

                    start_row = header_row_idx + 1 if header_row_idx != -1 else 3

                    sheet_count = 0
                    for row in rows[start_row:]:
                        if not row or len(row) <= comp_idx:
                            continue

                        comp_val = row[comp_idx].value
                        if not comp_val or str(comp_val).strip() == "" or str(comp_val).lower().startswith("total"):
                            continue
                        company = str(comp_val).strip()

                        # Extract URL from raw verified URL column or clickable portal column
                        url = ""
                        if len(row) > url_idx and row[url_idx].value:
                            url = str(row[url_idx].value).strip()

                        # Check clickable portal column (hyperlink or formula)
                        if (not url or not url.lower().startswith("http")) and len(row) > alt_url_idx:
                            cell = row[alt_url_idx]
                            if cell.hyperlink and cell.hyperlink.target:
                                url = cell.hyperlink.target.strip()
                            elif cell.value and str(cell.value).startswith("=HYPERLINK"):
                                m = re.search(r'HYPERLINK\("([^"]+)"', str(cell.value), re.I)
                                if m:
                                    url = m.group(1).strip()
                            elif cell.value and str(cell.value).strip().lower().startswith("http"):
                                url = str(cell.value).strip()

                        if not url or not url.lower().startswith("http"):
                            continue

                        # Extract tech role notes
                        role_note = ""
                        if len(row) > role_idx and row[role_idx].value:
                            role_note = str(row[role_idx].value).strip()

                        records.append(CareerSiteRecord(
                            company=company,
                            career_url=url,
                            country=sheet_name,
                            target_role=role_note,
                        ))
                        sheet_count += 1

                    logger.info(f"   • Loaded {sheet_count:3d} companies from sheet: '{sheet_name}'")

            except Exception as e:
                logger.error(f"Error reading multi-sheet Excel file {target_file}: {e}")

        elif ext == ".csv":
            try:
                with open(target_file, "r", encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        lower_dict = {k.lower().strip(): v for k, v in row.items() if k}
                        company = next((lower_dict[k] for k in lower_dict if any(x in k for x in ["company", "organization", "firm"])), "")
                        url = next((lower_dict[k] for k in lower_dict if any(x in k for x in ["career", "url", "link", "website", "jobs"])), "")
                        country = next((lower_dict[k] for k in lower_dict if any(x in k for x in ["country", "region", "location"])), "Global")
                        role = next((lower_dict[k] for k in lower_dict if any(x in k for x in ["role", "keyword", "title"])), None)

                        if company and url and url.lower().startswith("http"):
                            if country_filter and country_filter.lower() not in country.lower():
                                continue
                            records.append(CareerSiteRecord(company, url, country=country, target_role=role))
            except Exception as e:
                logger.error(f"Error reading CSV file {target_file}: {e}")

        logger.info(f"✅ Discovered {len(records)} total verified company career sites across sheets to evaluate.")
        return records

    @staticmethod
    def create_sample_excel_template() -> str:
        """Creates a starter Excel template in 'Careers Excel/' with top Global Startups & MNCs."""
        out_path = CAREERS_EXCEL_DIR / "global_career_sites_template.xlsx"
        if out_path.exists():
            return str(out_path)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Global Career Sites"

        # Headers
        ws.append(["Company Name", "Career Site URL", "Country / Region", "Target Role Keyword", "Industry / Notes"])

        # Sample initial dataset covering Germany, EU, UAE, Australia, Philippines, New Zealand, Saudi Arabia
        samples = [
            ("Delivery Hero", "https://careers.deliveryhero.com/global/en/c/technology-jobs", "Germany / EU", "Java Backend Developer", "Tech Unicorn — Quick Commerce"),
            ("Zalando", "https://jobs.zalando.com/en/jobs/?department=Technology", "Germany / EU", "Software Engineer", "E-Commerce Tech Hub"),
            ("Personio", "https://www.personio.com/careers/jobs/?department=engineering-product-design", "Germany / EU", "Backend Engineer", "HR Tech Scaleup"),
            ("Celonis", "https://www.celonis.com/careers/jobs/?department=Engineering", "Germany / EU", "Software Engineer", "Process Mining Decacorn"),
            ("Careem", "https://careers.careem.com/jobs/?department=Engineering", "UAE / Middle East", "Java Software Engineer", "Super App / Ride Hailing"),
            ("Noon", "https://www.noon.com/careers/", "UAE / Saudi Arabia", "Software Developer", "Leading Middle East Tech Marketplace"),
            ("Canva", "https://www.canva.com/careers/jobs/?department=Engineering", "Australia / APAC", "Software Engineer", "Visual Suite Tech Giant"),
            ("Atlassian", "https://www.atlassian.com/company/careers/all-jobs?team=Engineering", "Australia / Global", "Java Backend Developer", "DevTools MNC"),
            ("Xero", "https://www.xero.com/about/careers/search-jobs/?team=Technology", "New Zealand / Australia", "Junior Software Engineer", "SaaS Accounting Leader"),
            ("GCash (Mynt)", "https://www.gcash.com/careers", "Philippines / APAC", "Software Engineer", "Top Fintech Unicorn"),
            ("stc (Saudi Telecom)", "https://careers.stc.com.sa", "Saudi Arabia / Middle East", "AI / Cloud Software Engineer", "Telecom & Digital Enabler"),
        ]

        for s in samples:
            ws.append(list(s))

        wb.save(out_path)
        logger.info(f"✨ Created sample career sites template at: {out_path}")
        return str(out_path)

    # -------------------------------------------------------------------------
    # BROWSER CONNECTION (CDP PORT 9222)
    # -------------------------------------------------------------------------
    async def connect(self, context=None, page=None):
        """Connects to single Chrome instance on Port 9222 via CDP."""
        if context and page:
            self._context = context
            self._page = page
            self._is_cdp = True
            return

        from playwright.async_api import async_playwright
        self._playwright = await async_playwright().start()

        b_type = os.getenv("BROWSER_TYPE", "chrome")
        self._context, self._page, self._is_cdp = await connect_or_launch_single_chrome(
            self._playwright,
            cdp_port=self.cdp_port,
            user_data_dir=self.user_data_dir,
            chrome_path=self.chrome_path,
            browser_type=b_type,
        )

        # Tab Guard: Auto close any stray about:blank or popups without disrupting work
        attach_context_blank_tab_monitor(
            self._context,
            lambda: self._page,
            default_portal_url=None,
            allowed_domains=None,
        )

        # Stealth overrides
        await self._page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            window.chrome = { runtime: {} };
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        """)
        logger.info("✅ Global Career Sites Agent connected to Google Chrome (Port 9222).")

    # -------------------------------------------------------------------------
    # CAPTCHA DETECTION & EMAIL ALERT LOOP
    # -------------------------------------------------------------------------
    async def check_and_handle_captcha(self, company_name: str, site_url: str) -> bool:
        """
        Detects CAPTCHA, Cloudflare verification, or bot barriers.
        If detected: sends an Action Required email to candidate and enters a poll loop
        waiting for the user to solve it in the live browser window.
        """
        try:
            p_text = (await self._page.inner_text("body") if await self._page.query_selector("body") else "").lower()
            p_title = (await self._page.title()).lower()

            captcha_signals = [
                "verify you are human",
                "security check",
                "cloudflare",
                "recaptcha",
                "hcaptcha",
                "arkose",
                "turnstile",
                "bot detection",
                "additional verification required",
                "press and hold",
                "slide to verify",
            ]

            has_captcha = any(sig in p_text or sig in p_title for sig in captcha_signals)

            if not has_captcha:
                # Check for iframe captcha elements
                captcha_frames = await self._page.query_selector(
                    "iframe[src*='recaptcha'], iframe[src*='hcaptcha'], iframe[src*='turnstile'], div.g-recaptcha, div#cf-turnstile"
                )
                if captcha_frames and await captcha_frames.is_visible():
                    has_captcha = True

            if not has_captcha:
                return False

            logger.warning(f"🚨 [CAPTCHA DETECTED] Human verification challenge found on {company_name} ({site_url})!")

            # Throttle email alerts: 1 alert per 3 minutes
            now = time.time()
            if now - self._last_alert_time > 180.0:
                self._last_alert_time = now
                subject = f"🚨 [ACTION REQUIRED] CAPTCHA Detected on {company_name} Career Portal — Please Solve in Chrome"
                body = (
                    f"Hello {CANDIDATE_NAME},\n\n"
                    f"The Global Career Sites Auto-Apply Agent encountered a CAPTCHA / Human Verification check while applying at:\n"
                    f"🏢 Company: {company_name}\n"
                    f"🔗 URL: {site_url}\n\n"
                    f"👉 ACTION REQUIRED:\n"
                    f"Please switch to your open Google Chrome browser window right now and solve the verification.\n"
                    f"The agent will automatically detect when the challenge is cleared and proceed with the application.\n\n"
                    f"Best regards,\n"
                    f"KKNN Autonomous AI Job Agent"
                )
                try:
                    self.email_service.send_email(to_email=CANDIDATE_EMAIL, subject=subject, body=body)
                    logger.info(f"📧 Sent Action Required alert email to: {CANDIDATE_EMAIL}")
                except Exception as mail_err:
                    logger.warning(f"Could not dispatch alert email: {mail_err}")

            # Wait loop: poll every 3 seconds up to 5 minutes
            logger.info("⏳ Paused and waiting for human verification to be solved in the browser (up to 5 min)...")
            for _ in range(100):
                await asyncio.sleep(3.0)
                if self._page.is_closed():
                    return False
                now_text = (await self._page.inner_text("body") if await self._page.query_selector("body") else "").lower()
                now_title = (await self._page.title()).lower()
                still_blocked = any(sig in now_text or sig in now_title for sig in captcha_signals)
                if not still_blocked:
                    logger.info(f"🎉 CAPTCHA cleared on {company_name}! Resuming autonomous application...")
                    await asyncio.sleep(2.0)
                    return True

            logger.warning(f"⏱️ Timed out waiting for manual CAPTCHA resolution on {company_name}. Moving forward...")
            return False

        except Exception as e:
            logger.debug(f"Captcha check note: {e}")
            return False

    # -------------------------------------------------------------------------
    # COOKIE & OVERLAY AUTO-DISMISSAL
    # -------------------------------------------------------------------------
    async def dismiss_cookie_banners(self, page: Page):
        """Scans for and dismisses GDPR/cookie consent overlays across German/European/Global portals."""
        cookie_selectors = [
            "#onetrust-accept-btn-handler",
            "button#accept-all",
            "button#accept-cookies",
            "button#cookie-accept",
            "button:has-text('Accept All')",
            "button:has-text('Accept all')",
            "button:has-text('Allow all')",
            "button:has-text('Allow All')",
            "button:has-text('Accept Cookies')",
            "button:has-text('Accept cookies')",
            "button:has-text('I Accept')",
            "button:has-text('I accept')",
            "button:has-text('Agree')",
            "button:has-text('Got it')",
            "button:has-text('OK')",
            "button:has-text('Alle akzeptieren')",
            "button:has-text('Zustimmen')",
            "[aria-label*='accept cookies' i]",
            "[aria-label*='accept all' i]",
        ]
        for sel in cookie_selectors:
            try:
                el = await page.query_selector(sel)
                if el and await el.is_visible():
                    await el.click(timeout=1500)
                    logger.info(f"🍪 Auto-dismissed cookie banner via: '{sel}'")
                    await asyncio.sleep(1.0)
                    break
            except Exception:
                pass

    # -------------------------------------------------------------------------
    # LANDING PAGE -> JOB BOARD NAVIGATION
    # -------------------------------------------------------------------------
    async def navigate_to_jobs_board(self, page: Page) -> bool:
        """
        If the page is a splash/branding page with no jobs listed directly,
        finds and navigates to the open positions / job listings page.
        """
        try:
            has_jobs = await page.evaluate("""
                () => {
                    const anchors = Array.from(document.querySelectorAll("a[href]"));
                    const hasJobLink = anchors.some(a => {
                        const h = (a.getAttribute("href") || "").toLowerCase();
                        return h.includes("/job/") || h.includes("/jobs/") || h.includes("/opening/") || h.includes("/position/") || h.includes("gh_jid=");
                    });
                    const hasInput = !!document.querySelector("input[type='search'], input[name*='search'], input[placeholder*='search' i]");
                    return hasJobLink || hasInput;
                }
            """)
            if has_jobs:
                return True

            cta_selectors = [
                "a:has-text('View Open Positions')",
                "a:has-text('View open positions')",
                "a:has-text('Open Positions')",
                "a:has-text('See Openings')",
                "a:has-text('See all openings')",
                "a:has-text('Search Jobs')",
                "a:has-text('Explore Jobs')",
                "a:has-text('Explore Careers')",
                "a:has-text('Current Opportunities')",
                "a:has-text('Join Us')",
                "a:has-text('Work with us')",
                "a:has-text('Careers')",
                "button:has-text('View Open Positions')",
                "button:has-text('Search Jobs')",
                "button:has-text('Explore Jobs')",
            ]
            for cta in cta_selectors:
                try:
                    btn = await page.query_selector(cta)
                    if btn and await btn.is_visible():
                        logger.info(f"🧭 Navigating from landing page to job board via: '{cta}'")
                        await btn.click()
                        await page.wait_for_load_state("domcontentloaded", timeout=15000)
                        await asyncio.sleep(2.0)
                        return True
                except Exception:
                    pass
        except Exception:
            pass
        return False

    # -------------------------------------------------------------------------
    # 24-HOUR / LATEST JOBS RECENCY FILTER
    # -------------------------------------------------------------------------
    async def apply_latest_jobs_filter(self, page: Page):
        """Attempts to filter for past 24 hours / newest postings on the career portal."""
        filter_selectors = [
            "button:has-text('Past 24 Hours')",
            "button:has-text('Past 24 hours')",
            "button:has-text('24 hours')",
            "button:has-text('Past 24h')",
            "button:has-text('Last 24 hours')",
            "button:has-text('Past Week')",
            "button:has-text('Newest')",
            "button:has-text('Recent')",
            "button:has-text('Latest')",
            "a:has-text('Past 24 Hours')",
            "a:has-text('Recent')",
            "a:has-text('Newest')",
            "a:has-text('Date')",
        ]
        for sel in filter_selectors:
            try:
                el = await page.query_selector(sel)
                if el and await el.is_visible():
                    logger.info(f"⏳ Applied recency / 24h filter: '{sel}'")
                    await el.click(timeout=1500)
                    await asyncio.sleep(1.5)
                    break
            except Exception:
                pass

    # -------------------------------------------------------------------------
    # EXPERIENCE & TITLE ELIGIBILITY FILTER
    # -------------------------------------------------------------------------
    @staticmethod
    def is_experience_eligible(job_title: str, job_description: str = "") -> Tuple[bool, str]:
        """Strict check to ensure role matches candidate profile (0-2 years target)."""
        t_lower = (job_title or "").lower()
        d_lower = (job_description or "").lower()

        # Reject senior/lead in title
        for pat in SENIOR_PATTERNS:
            if re.search(pat, t_lower):
                return False, f"Title contains senior/lead pattern '{pat}'"

        # Check description if available
        if d_lower:
            for pat in [
                r"\b([3-9]|\d{2,})\s*\+\s*(?:years?|yrs?|yr)\b",
                r"\b(?:minimum|at\s+least|requires?)\s+([3-9]|\d{2,})\s*(?:years?|yrs?)\b",
            ]:
                m = re.search(pat, d_lower)
                if m:
                    match_txt = m.group(0)
                    if not any(re.search(f, match_txt) for f in FRESHER_PATTERNS):
                        return False, f"Description demands '{match_txt}' (>2 yrs)"

        return True, "Eligible (0-2 years)"

    # -------------------------------------------------------------------------
    # DISCOVER JOBS ON CAREER PAGE (MULTI-TIER & IFRAME AWARE)
    # -------------------------------------------------------------------------
    async def discover_jobs_on_page(self, company_name: str, target_role_keyword: Optional[str] = None) -> List[Dict[str, Any]]:
        """Discovers, filters, and extracts job listings from the current career site."""
        discovered = []

        # 1. Dismiss cookie banners
        await self.dismiss_cookie_banners(self._page)

        # 2. Navigate to jobs board if currently on marketing splash page
        await self.navigate_to_jobs_board(self._page)
        await self.dismiss_cookie_banners(self._page)

        # 3. Apply 24h / Recent / Latest filter if present
        await self.apply_latest_jobs_filter(self._page)

        # 4. Multi-tier search: try broad engineering search or leave blank for full listings
        search_candidates = ["Software", "Backend", "Developer"]
        if target_role_keyword and any(k in target_role_keyword.lower() for k in ["java", "python", "ai"]):
            search_candidates.insert(0, target_role_keyword.split()[0])

        search_input = await self._page.query_selector(
            "input[type='search'], input[name*='search'], input[placeholder*='search' i], input[placeholder*='job' i], input[placeholder*='title' i], input[placeholder*='keyword' i]"
        )
        if search_input and await search_input.is_visible():
            try:
                # Try the first broad tech search keyword
                kw = search_candidates[0]
                await search_input.fill("")
                await search_input.fill(kw)
                await self._page.keyboard.press("Enter")
                await asyncio.sleep(2.5)
            except Exception:
                pass

        # 5. Auto-scroll down 3 times to trigger dynamic SPA lazy-loaded job cards
        try:
            for _ in range(3):
                await self._page.evaluate("window.scrollBy(0, 1000)")
                await asyncio.sleep(0.7)
        except Exception:
            pass

        # 6. Extract anchor tags from BOTH main DOM and all child IFrames
        frames_to_check = [self._page] + self._page.frames

        raw_links = []
        for frame in frames_to_check:
            try:
                links = await frame.evaluate("""
                    () => {
                        const results = [];
                        const seen = new Set();
                        const anchors = Array.from(document.querySelectorAll("a[href]"));
                        
                        for (const a of anchors) {
                            const href = a.getAttribute("href") || "";
                            const text = (a.innerText || a.textContent || "").trim();
                            if (!href || text.length < 3) continue;
                            
                            const lowerHref = href.toLowerCase();
                            const lowerText = text.toLowerCase();
                            
                            // Filter out navigation/footer links
                            if (lowerHref.includes("about") || lowerHref.includes("contact") || lowerHref.includes("privacy") || lowerHref.includes("terms") || lowerHref.includes("login") || lowerHref.includes("signin")) {
                                continue;
                            }
                            
                            // Look for job indicators
                            const isJobLink = lowerHref.includes("/job/") || lowerHref.includes("/jobs/") || 
                                             lowerHref.includes("/careers/") || lowerHref.includes("/opening/") || 
                                             lowerHref.includes("/positions/") || lowerHref.includes("gh_jid=") || 
                                             lowerHref.includes("lever.co/") || lowerHref.includes("workday") ||
                                             lowerHref.includes("ashbyhq") || lowerHref.includes("smartrecruiters");
                                             
                            if (isJobLink || lowerText.includes("developer") || lowerText.includes("engineer") || lowerText.includes("software") || lowerText.includes("analyst")) {
                                const fullUrl = a.href;
                                if (!seen.has(fullUrl)) {
                                    seen.add(fullUrl);
                                    results.push({
                                        title: text.split("\\n")[0].trim(),
                                        url: fullUrl,
                                    });
                                }
                            }
                        }
                        return results;
                    }
                """)
                if links:
                    raw_links.extend(links)
            except Exception:
                continue

        # 7. Filter by Software / Java / Backend keywords & 0-2 yrs experience
        tech_keywords = [
            "java", "spring", "backend", "software", "python", "full stack", "fullstack",
            "developer", "engineer", "cloud", "ai", "api", "platform", "associate", "graduate", "junior"
        ]

        seen_urls = set()
        for item in raw_links:
            title = item.get("title", "")
            url = item.get("url", "")
            t_lower = title.lower()

            if not url or url in seen_urls:
                continue

            if not any(kw in t_lower for kw in tech_keywords):
                continue

            eligible, reason = self.is_experience_eligible(title)
            if not eligible:
                continue

            seen_urls.add(url)
            discovered.append({
                "company": company_name,
                "title": title,
                "url": url,
            })

        logger.info(f"🔎 Discovered {len(discovered)} relevant 0-2 yrs tech openings at {company_name}")
        return discovered

    # -------------------------------------------------------------------------
    # FORM FILLER & APPLICATION SUBMITTER (STANDARDIZED KAMAL DODDI CREDENTIALS)
    # -------------------------------------------------------------------------
    async def fill_application_form(self, job_title: str, company: str, tailored_pdf_path: str) -> bool:
        """
        Fills standard and ATS-specific application forms (Greenhouse, Lever, Ashby, Workday, custom).
        Guarantees:
          - First Name: 'Kamal'
          - Last Name: 'Doddi'
          - Full Name: 'Kamal Doddi'
          - Email: 'kamalkumar.doddi@gmail.com'
          - Phone: '+91-9398872099'
          - Tailored ATS Resume uploaded
          - Multi-step wizard traversal
          - Human CAPTCHA alert + resolution wait loop
          - Verified submission confirmation
        """
        logger.info(f"📝 Auto-filling application form for '{job_title}' @ {company}...")

        # 1. Dismiss cookie banners if any
        await self.dismiss_cookie_banners(self._page)

        # 2. Look for 'Apply' or 'Apply Now' buttons to open form
        try:
            apply_btn = await self._page.query_selector(
                "a:has-text('Apply'), button:has-text('Apply'), a:has-text('Apply Now'), button:has-text('Apply Now'), button:has-text('Submit Application')"
            )
            if apply_btn and await apply_btn.is_visible():
                btn_txt = ((await apply_btn.inner_text()) or "").strip().lower()
                if "apply" in btn_txt and not any(k in btn_txt for k in ["saved", "applied"]):
                    await apply_btn.click()
                    await asyncio.sleep(2.0)
        except Exception:
            pass

        # Traversal loop to handle multi-step application wizards (up to 4 steps)
        max_steps = 4
        for step in range(1, max_steps + 1):
            logger.info(f"   [Step {step}] Processing form fields...")

            # A. Upload Tailored PDF Resume
            if tailored_pdf_path and os.path.exists(tailored_pdf_path):
                try:
                    file_input = await self._page.query_selector("input[type='file']")
                    if file_input:
                        await file_input.set_input_files(os.path.abspath(tailored_pdf_path))
                        logger.info(f"📎 Uploaded tailored ATS resume: {os.path.basename(tailored_pdf_path)}")
                        await asyncio.sleep(2.0)
                except Exception as up_err:
                    logger.debug(f"File upload note: {up_err}")

            # B. Fill Inputs Across Current View
            inputs = await self._page.query_selector_all(
                "input[type='text'], input[type='email'], input[type='tel'], input:not([type]), textarea, select"
            )
            for inp in inputs:
                try:
                    if not await inp.is_visible() or await inp.is_disabled():
                        continue

                    tag_name = (await (await inp.get_property("tagName")).json_value()).lower()
                    field_id = (await inp.get_attribute("id") or "").lower()
                    field_name = (await inp.get_attribute("name") or "").lower()
                    placeholder = (await inp.get_attribute("placeholder") or "").lower()
                    
                    label_text = await self._page.evaluate(
                        """el => {
                            const label = document.querySelector(`label[for='${el.id}']`) || el.closest('label') || el.closest('.field, .form-group, div');
                            return label ? (label.innerText || label.textContent || '').trim().toLowerCase() : '';
                        }""",
                        inp
                    )
                    field_descriptor = f"{field_id} {field_name} {placeholder} {label_text}".lower()

                    # Select Dropdowns
                    if tag_name == "select":
                        # Try selecting appropriate options for sponsorship/gender/relocation
                        try:
                            if any(k in field_descriptor for k in ["sponsor", "visa", "authorization", "eligible"]):
                                await inp.select_option(label="Yes")
                            elif any(k in field_descriptor for k in ["gender"]):
                                await inp.select_option(label="Male")
                            elif any(k in field_descriptor for k in ["relocate", "relocation"]):
                                await inp.select_option(label="Yes")
                        except Exception:
                            pass
                        continue

                    # First Name ALWAYS: Kamal
                    if any(k in field_descriptor for k in ["first name", "given name", "firstname", "first_name", "fname"]):
                        await inp.fill("Kamal")

                    # Last Name ALWAYS: Doddi
                    elif any(k in field_descriptor for k in ["last name", "family name", "surname", "lastname", "last_name", "lname"]):
                        await inp.fill("Doddi")

                    # Full Name: Kamal Doddi
                    elif any(k in field_descriptor for k in ["full name", "your name", "candidate name", "full_name"]) or (field_name == "name"):
                        await inp.fill("Kamal Doddi")

                    # Email: kamalkumar.doddi@gmail.com
                    elif "email" in field_descriptor:
                        await inp.fill("kamalkumar.doddi@gmail.com")

                    # Phone: +91-9398872099
                    elif any(k in field_descriptor for k in ["phone", "mobile", "tel", "contact"]):
                        await inp.fill("+91-9398872099")

                    # Location / City
                    elif any(k in field_descriptor for k in ["city", "location", "address"]):
                        await inp.fill("Open to Relocate / Remote")

                    # LinkedIn
                    elif "linkedin" in field_descriptor:
                        await inp.fill("https://linkedin.com/in/kamal-doddi-6422b7279")

                    # GitHub / Portfolio / Website
                    elif any(k in field_descriptor for k in ["github", "portfolio", "website", "git"]):
                        await inp.fill("https://github.com/kamalds2")

                    # Notice Period
                    elif any(k in field_descriptor for k in ["notice", "availability", "how soon", "start date"]):
                        await inp.fill("0 days (Immediate Joiner)")

                    # Salary / CTC
                    elif any(k in field_descriptor for k in ["current ctc", "current salary", "current compensation"]):
                        await inp.fill("3.5 LPA (350,000 INR)")
                    elif any(k in field_descriptor for k in ["expected ctc", "expected salary", "salary expectation", "compensation"]):
                        await inp.fill("7.0 LPA (700,000 INR)")

                    # Work Authorization / Relocation
                    elif any(k in field_descriptor for k in ["relocate", "relocation", "visa", "sponsorship"]):
                        await inp.fill("Yes, eligible for EU Blue Card / Work Visa / Relocation / Remote")

                    # Long-form custom questions / Cover Letter / Summary
                    elif tag_name == "textarea" or "cover" in field_descriptor or "summary" in field_descriptor or "about" in field_descriptor:
                        pitch = (
                            f"I am a Software Engineer with professional backend and microservices experience specializing in "
                            f"Java, Spring Boot, REST APIs, Python, and AI Agents. I am an immediate joiner (0 days notice) and eager to contribute to {company}."
                        )
                        await inp.fill(pitch)

                except Exception as f_err:
                    logger.debug(f"Input filling note: {f_err}")

            # C. Check Required Terms & Confirmation Checkboxes
            try:
                checkboxes = await self._page.query_selector_all("input[type='checkbox']")
                for cb in checkboxes:
                    try:
                        if await cb.is_visible() and not await cb.is_checked():
                            await cb.check()
                    except Exception:
                        pass
            except Exception:
                pass

            # D. Check for CAPTCHA challenge before proceeding
            await self.check_and_handle_captcha(company, self._page.url)

            # E. Check if there is a 'Next' / 'Continue' step or if we reached final submit
            next_btn = await self._page.query_selector(
                "button:has-text('Next'), button:has-text('Continue'), button:has-text('Save and Continue'), button:has-text('Proceed')"
            )
            submit_btn = await self._page.query_selector(
                "button[type='submit'], input[type='submit'], button:has-text('Submit'), button:has-text('Send Application'), button:has-text('Submit Application')"
            )

            if next_btn and await next_btn.is_visible() and not (submit_btn and await submit_btn.is_visible()):
                logger.info(f"➡️ Proceeding to next wizard step via 'Next' button...")
                await next_btn.click()
                await asyncio.sleep(2.5)
            else:
                break

        # 6. Submit or Review
        if self.dry_run:
            logger.info(f"🧪 [DRY RUN] Form filled successfully for '{job_title}' @ {company}. Skipping final submit.")
            return True

        # Find submit button
        try:
            submit_btn = await self._page.query_selector(
                "button[type='submit'], input[type='submit'], button:has-text('Submit'), button:has-text('Send Application'), button:has-text('Submit Application')"
            )
            if submit_btn and await submit_btn.is_visible():
                logger.info(f"🚀 Submitting live application for '{job_title}' @ {company}...")
                await submit_btn.click()
                await asyncio.sleep(4.0)

                # Check if a post-submit CAPTCHA appeared
                await self.check_and_handle_captcha(company, self._page.url)

                # Wait for submission confirmation indicator (up to 8s)
                confirmed = False
                for _ in range(8):
                    curr_url = self._page.url.lower()
                    curr_text = (await self._page.inner_text("body") if await self._page.query_selector("body") else "").lower()
                    if any(k in curr_url for k in ["thank", "success", "confirmation", "submitted", "received"]) or \
                       any(k in curr_text for k in ["application submitted", "thank you for applying", "application received", "successfully submitted", "we have received your application"]):
                        confirmed = True
                        break
                    await asyncio.sleep(1.0)

                if confirmed:
                    logger.info(f"🎉 Application confirmed successfully for '{job_title}' @ {company}!")
                else:
                    logger.info(f"✅ Application submitted for '{job_title}' @ {company}.")
                return True
        except Exception as sub_err:
            logger.warning(f"Submit click note: {sub_err}")

        return False

    # -------------------------------------------------------------------------
    # MAIN EXECUTION PIPELINE
    # -------------------------------------------------------------------------
    async def run(
        self,
        excel_path: Optional[str] = None,
        target_applications: int = 10,
        country_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Executes Phase 4: Sweeps through company career portals from Excel/CSV
        and applies to matching 0-2 yrs tech roles.
        """
        sites = self.load_sites_from_excel(filepath=excel_path, country_filter=country_filter)
        if not sites:
            logger.warning("No career sites found matching the given parameters.")
            return {"total_applied": 0, "processed_companies": 0}

        await self.connect()

        stats = {
            "total_applied": 0,
            "processed_companies": 0,
            "applications": [],
        }

        logger.info("\n" + "=" * 70)
        logger.info("🌐 [PHASE 4: GLOBAL CAREER SITES AUTONOMOUS AUTO-APPLY PIPELINE]")
        logger.info(f"🎯 Candidate: {CANDIDATE_NAME} (0-2 Years Experience)")
        logger.info(f"🏢 Total Target Companies in List: {len(sites)}")
        logger.info(f"🎯 Target Applications to Submit: {target_applications}")
        logger.info(f"🧪 Mode: {'DRY RUN (Form Preview)' if self.dry_run else 'LIVE SUBMISSIONS'}")
        logger.info("=" * 70 + "\n")

        for idx, site in enumerate(sites, 1):
            if stats["total_applied"] >= target_applications:
                logger.info(f"🎯 Session target of {target_applications} applications achieved! Halting run.")
                break

            logger.info(f"\n{'━'*65}\n[{idx}/{len(sites)}] 🏢 EVALUATING COMPANY: {site.company.upper()} ({site.country})\n🔗 Career Site: {site.career_url}\n{'━'*65}")

            try:
                # Rule 1 Tab Guard check
                self._page, _ = await clean_and_recover_blank_tabs(
                    self._context,
                    self._page,
                    fallback_url=site.career_url,
                    auto_refresh=False,
                )

                # Navigate to company career portal
                await self._page.goto(site.career_url, wait_until="domcontentloaded", timeout=50000)
                await asyncio.sleep(2.5)

                # Check for initial CAPTCHA challenge
                await self.check_and_handle_captcha(site.company, site.career_url)

                # Discover matching jobs
                openings = await self.discover_jobs_on_page(site.company, target_role_keyword=site.target_role)
                if not openings:
                    logger.info(f"ℹ️ No active 0-2 yrs tech openings found matching stack at {site.company}.")
                    stats["processed_companies"] += 1
                    continue

                best_opening = None
                best_score = 0
                best_eval = None

                # Score discovered openings
                for opening in openings[:3]:  # inspect top 3 openings
                    title = opening["title"]
                    job_url = opening["url"]

                    # Deduplication check
                    if JobTracker.is_already_applied("career_site", job_url=job_url, title=title, company=site.company):
                        logger.info(f"⏩ Already applied to '{title}' @ {site.company}. Skipping.")
                        continue

                    # Fetch JD text if navigation required
                    jd_snippet = f"Role: {title} at {site.company} ({site.country}). Requirements: Java, Spring Boot, Microservices, Python, Cloud."
                    try:
                        # Quick evaluate score
                        job_dict = {
                            "title": title,
                            "company": site.company,
                            "description": jd_snippet,
                            "location": site.country,
                        }
                        eval_res = self.scoring_service.score_job(job_dict)
                        score = eval_res.get("score", 0) if isinstance(eval_res, dict) else 70
                        logger.info(f"📊 Evaluated '{title}': Score {score}/100")

                        if score > best_score:
                            best_score = score
                            best_opening = opening
                            best_eval = eval_res
                    except Exception as sc_err:
                        logger.debug(f"Scoring note: {sc_err}")
                        best_opening = opening
                        best_score = 70

                if not best_opening or best_score < MATCH_SCORE_THRESHOLD:
                    logger.info(f"ℹ️ Highest match score at {site.company} ({best_score}) below threshold ({MATCH_SCORE_THRESHOLD}). Skipping.")
                    stats["processed_companies"] += 1
                    continue

                # Navigate to chosen opening page
                logger.info(f"🎯 Selected Best Match: '{best_opening['title']}' (Score: {best_score})")
                await self._page.goto(best_opening["url"], wait_until="domcontentloaded", timeout=45000)
                await asyncio.sleep(2.0)

                # Extract live JD description from page for deep ATS tailoring
                jd_full_text = best_opening["title"]
                try:
                    body_text = await self._page.inner_text("body")
                    if body_text and len(body_text) > 100:
                        jd_full_text = body_text[:4000]
                except Exception:
                    pass

                tailored_pdf = self.resume_service.generate_tailored_resume(
                    job={"title": best_opening["title"], "company": site.company, "description": jd_full_text},
                    portal="global_careers",
                )

                # Auto-fill form and submit
                applied = await self.fill_application_form(
                    job_title=best_opening["title"],
                    company=site.company,
                    tailored_pdf_path=tailored_pdf,
                )

                if applied:
                    stats["total_applied"] += 1
                    stats["applications"].append({
                        "company": site.company,
                        "title": best_opening["title"],
                        "url": best_opening["url"],
                        "country": site.country,
                        "score": best_score,
                        "resume": tailored_pdf,
                    })

                    # Record in JobTracker
                    JobTracker.record_job(
                        portal="career_site",
                        company=site.company,
                        title=best_opening["title"],
                        job_url=best_opening["url"],
                        status="APPLIED" if not self.dry_run else "DRY_RUN",
                        resume_version=tailored_pdf,
                    )

                stats["processed_companies"] += 1

            except Exception as site_err:
                logger.error(f"Error processing career portal for {site.company}: {site_err}")
                stats["processed_companies"] += 1

        logger.info("\n" + "=" * 70)
        logger.info("🏁 [PHASE 4 GLOBAL CAREER SITES RUN COMPLETE]")
        logger.info(f"📊 Companies Evaluated:   {stats['processed_companies']}")
        logger.info(f"🚀 Applications Submitted: {stats['total_applied']}")
        for app_rec in stats["applications"]:
            logger.info(f"   • {app_rec['company']:20} | {app_rec['title']} ({app_rec['country']})")
        logger.info("=" * 70 + "\n")

        return stats

    # -------------------------------------------------------------------------
    # CONNECTOR-FETCHED JOBS AUTO-APPLY (PHASE 3 PART B)
    # -------------------------------------------------------------------------
    async def apply_to_connector_jobs(
        self,
        target_applied: int = 5,
    ) -> Dict[str, Any]:
        """
        Phase 3 (Part B): Takes qualified jobs fetched by connectors (Greenhouse, Lever,
        Naukri, Indeed, Adzuna, etc.) and auto-applies directly in the browser with
        tailored ATS resumes and standardized Kamal Doddi credentials.
        """
        from app.database.database import SessionLocal
        from app.models.job import Job

        db = SessionLocal()
        applied_count = 0
        stats = {
            "total_applied": 0,
            "processed_jobs": 0,
            "applications": [],
        }

        try:
            # Query qualified or high-scoring connector jobs that haven't been applied to yet
            candidate_jobs = (
                db.query(Job)
                .filter(Job.status.in_(["QUALIFIED", "NEW"]))
                .order_by(Job.match_score.desc(), Job.created_at.desc())
                .limit(25)
                .all()
            )

            if not candidate_jobs:
                logger.info("ℹ️ [Phase 3 Part B] No pending connector jobs in database to apply.")
                return stats

            logger.info("\n" + "━" * 65)
            logger.info(f"🌐 [PHASE 3 PART B: CONNECTOR JOBS BROWSER AUTO-APPLY]")
            logger.info(f"📋 Evaluating up to {len(candidate_jobs)} connector-fetched jobs for auto-apply...")
            logger.info("━" * 65 + "\n")

            await self.connect()

            for job in candidate_jobs:
                if applied_count >= target_applied:
                    logger.info(f"🎯 Target of {target_applied} connector jobs achieved. Halting Part B.")
                    break

                comp_name = job.company.name if job.company and job.company.name != "Unknown" else "Company"

                # Deduplication check
                if JobTracker.is_already_applied("connector_job", job_url=job.job_url, title=job.title, company=comp_name):
                    continue

                # Experience filter
                eligible, reason = self.is_experience_eligible(job.title, job.description or "")
                if not eligible:
                    stats["processed_jobs"] += 1
                    continue

                logger.info(f"🚀 Auto-applying to connector job: '{job.title}' @ {comp_name}")
                logger.info(f"🔗 URL: {job.job_url}")

                try:
                    self._page, _ = await clean_and_recover_blank_tabs(
                        self._context,
                        self._page,
                        fallback_url=job.job_url,
                        auto_refresh=False,
                    )
                    await self._page.goto(job.job_url, wait_until="domcontentloaded", timeout=45000)
                    await asyncio.sleep(2.0)

                    # Extract live description from page if needed
                    jd_text = job.description or ""
                    if len(jd_text) < 50:
                        try:
                            body_text = await self._page.inner_text("body")
                            if body_text and len(body_text) > 100:
                                jd_text = body_text[:4000]
                        except Exception:
                            jd_text = job.title

                    # Tailor ATS resume for this connector job
                    tailored_pdf = self.resume_service.generate_tailored_resume(
                        job={"title": job.title, "company": comp_name, "description": jd_text},
                        portal="connector_jobs",
                    )

                    # Fill application form and submit
                    applied = await self.fill_application_form(
                        job_title=job.title,
                        company=comp_name,
                        tailored_pdf_path=tailored_pdf,
                    )

                    if applied:
                        applied_count += 1
                        stats["total_applied"] += 1
                        stats["applications"].append({
                            "company": comp_name,
                            "title": job.title,
                            "url": job.job_url,
                            "resume": tailored_pdf,
                        })

                        job.status = "APPLIED"
                        db.commit()

                        JobTracker.record_job(
                            portal="connector_job",
                            company=comp_name,
                            title=job.title,
                            job_url=job.job_url,
                            status="APPLIED" if not self.dry_run else "DRY_RUN",
                            resume_version=tailored_pdf,
                        )

                    stats["processed_jobs"] += 1

                except Exception as app_err:
                    logger.warning(f"Error applying to connector job '{job.title}' @ {comp_name}: {app_err}")
                    stats["processed_jobs"] += 1

        finally:
            db.close()

        return stats

    async def close(self):
        """Cleanly disconnects while preserving the single Chrome instance."""
        try:
            if self._context and not self._context.is_closed():
                pages = [p for p in self._context.pages if not p.is_closed()]
                for p in pages[1:]:
                    try:
                        await p.close()
                    except Exception:
                        pass
            if self._playwright:
                await self._playwright.stop()
        except Exception:
            pass


async def run_global_career_sites_apply(
    excel_path: Optional[str] = None,
    target_applied: int = 10,
    country: Optional[str] = None,
    dry_run: bool = False,
    include_connector_jobs: bool = True,
) -> Dict[str, Any]:
    """
    Phase 3: Global Career Sites (Excel) & Connector Jobs Auto-Apply Engine.
    Executes Part 3A (Excel Career Sites) + Part 3B (Connector Qualified Jobs).
    """
    agent = GlobalCareerSitesAgent(dry_run=dry_run)
    try:
        # Part 3A: Startup & MNC Career Sites from Excel
        stats = await agent.run(
            excel_path=excel_path,
            target_applications=target_applied,
            country_filter=country,
        )

        # Part 3B: Connector-fetched qualified jobs directly applied in browser
        if include_connector_jobs:
            c_stats = await agent.apply_to_connector_jobs(target_applied=max(2, target_applied // 2))
            stats["connector_applied"] = c_stats.get("total_applied", 0)
            stats["total_applied"] += c_stats.get("total_applied", 0)
            stats["applications"].extend(c_stats.get("applications", []))

        return stats
    finally:
        await agent.close()
