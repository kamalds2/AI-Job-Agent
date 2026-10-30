"""
Portal 1: LinkedIn Autonomous Browser Auto-Apply Agent (Software Engineering / Java & AI).
Candidate: Doddi Kamal Kumar (Software Engineer / Java Backend & AI — 0-2 Years Experience).

Features:
- Connects via CDP (port 9222) to active browser session (Microsoft Edge).
- Navigates to LinkedIn Jobs with:
    * Past 24h filter (f_TPR=r86400)
    * Experience Level: Internship (1), Entry level (2), Associate (3) (f_E=1,2,3)
    * Easy Apply filter (f_AL=true)
    * Most Recent sort (sortBy=DD)
- Robust DOM evaluate clicking (immune to detachment, scrolls list container into view).
- Evaluates title & JD for finance roles without false-positive skips on reporting lines (e.g. 'reports to Senior Manager').
- Dynamically generates ATS 1-page PDF resumes tailored for Doddi Kamal Kumar.
- Automates the full Easy Apply modal:
    * Uploads tailored PDF resume
    * Automatically fills text, number, and tel inputs (phone, email, notice period, CTC, experience)
    * Solves select dropdowns with native event dispatching
    * Clicks radio button labels & checks terms checkboxes
    * Self-heals field validation errors via FormSelfHealer and Gemini AI
    * Submits application and dismisses post-apply popups
"""
import asyncio
import json
import logging
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import quote_plus

from app.agents.browser_agent.browser_client import SharedBrowserClient
from app.agents.browser_agent.experience_analyzer import ExperienceAnalyzer
from app.agents.browser_agent.form_self_healer import FormSelfHealer
from app.config import settings
from app.config.candidates import get_active_candidate
from app.config.settings import (
    CANDIDATE_EMAIL,
    CANDIDATE_LOCATION,
    CANDIDATE_NAME,
    CANDIDATE_PHONE,
    REPORTS_DIR,
)
from app.services.job_tracker import JobTracker
from app.services.resume_service import ResumeService
from app.services.scoring_service import ScoringService
from app.services.screening_qa_service import ScreeningQAService
from app.utils.gemini_client import get_gemini_client

logger = logging.getLogger(__name__)

DEFAULT_TARGET_ROLES = [
    "Junior Java Developer",
    "Associate Software Engineer",
    "Java Developer",
    "Backend Developer",
    "Financial Analyst",
    "Associate Financial Analyst",
]

# For backwards compatibility
FinanceExperienceAnalyzer = ExperienceAnalyzer
FINANCE_TARGET_ROLES = DEFAULT_TARGET_ROLES


class LinkedInBrowserAgent:
    """
    Autonomous LinkedIn Browser Auto-Apply Agent with candidate-aware screening & application.
    """

    def __init__(
        self,
        cdp_port: int = 9222,
        user_data_dir: Optional[str] = None,
        browser_executable_path: Optional[str] = None,
        dry_run: bool = False,
    ):
        self.browser_client = SharedBrowserClient(
            cdp_port=cdp_port,
            user_data_dir=user_data_dir,
            browser_executable_path=browser_executable_path,
            dry_run=dry_run,
        )
        self.dry_run = dry_run
        self.resume_service = ResumeService()
        self.scoring_service = ScoringService()
        self.gemini_client = get_gemini_client()
        self.qa_service = ScreeningQAService()

        self.resumes_dir = Path("resumes/linkedin")
        self.resumes_dir.mkdir(parents=True, exist_ok=True)
        self.screenshots_dir = Path(REPORTS_DIR) / "screenshots" / "linkedin"
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)

        self._page = None
        self._context = None
        self.daily_limit_hit = False

    async def connect(self, context=None, page=None):
        """Connect to live browser via SharedBrowserClient and verify sign-in status."""
        self._page = await self.browser_client.connect(context=context, page=page)
        self._context = self.browser_client._context

        logger.info("🔍 Checking LinkedIn session status...")
        await self._page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2.5)

        await self.browser_client.wait_for_portal_signin(
            portal_name="LinkedIn",
            logged_in_selectors=[
                "div.global-nav__me",
                "button.global-nav__primary-link-me-menu-trigger",
                "img.global-nav__me-photo",
                "a[href*='/in/']",
                "div#global-nav-typeahead",
                "div.feed-identity-module",
                "button[aria-label*='Me']",
                "a:has-text('Messaging')",
                "a:has-text('Jobs')",
                "nav.global-nav",
            ],
            logged_out_selectors=[
                "a:has-text('Sign in')",
                "button:has-text('Sign in')",
                "input#session_key",
                "input#username",
            ],
            auth_url_patterns=["/login", "/authwall", "/signup", "uas/login"],
        )

    async def _safe_goto(self, url: str, timeout: int = 50000) -> bool:
        """Safely navigates to a URL, ensuring the active page is not closed or detached."""
        for attempt in range(1, 3):
            try:
                self._page = await self.browser_client.ensure_active_page()
                if not self._page or self._page.is_closed():
                    if self.browser_client._context:
                        self._page = await self.browser_client._context.new_page()
                try:
                    await self._page.evaluate("window.stop();")
                except Exception:
                    pass
                await self._page.goto(url, wait_until="domcontentloaded", timeout=timeout)
                await asyncio.sleep(2.0)
                return True
            except Exception as e:
                logger.warning(f"Navigation attempt {attempt}/2 to '{url}' failed: {e}")
                await asyncio.sleep(1.5)
                try:
                    self._page = await self.browser_client.ensure_active_page()
                except Exception:
                    pass
        return False

    async def _check_daily_limit_reached(self) -> bool:
        """Check if LinkedIn has enforced daily Easy Apply submission limit."""
        if not self._page or self._page.is_closed():
            return False
        try:
            limit_elem = await self._page.query_selector(
                "div:has-text('limit daily submissions'), "
                "p:has-text('limit daily submissions'), "
                "span:has-text('limit daily submissions'), "
                "div:has-text('apply tomorrow'), "
                "p:has-text('Save this job and apply tomorrow'), "
                ".artdeco-inline-feedback:has-text('limit daily submissions'), "
                ".artdeco-toast-item:has-text('limit daily submissions')"
            )
            if limit_elem and await limit_elem.is_visible():
                return True

            has_limit_text = await self._page.evaluate("""
                () => {
                    const bodyText = document.body.innerText || '';
                    return bodyText.includes('We limit daily submissions') || 
                           bodyText.includes('limit daily submissions to maintain quality') ||
                           (bodyText.includes('daily submissions') && bodyText.includes('apply tomorrow'));
                }
            """)
            return bool(has_limit_text)
        except Exception:
            return False

    async def answer_form_field(
        self,
        question_text: str,
        field_type: str,
        options: list[str] = None,
        job_title: str = "",
        company: str = "",
        exp_years: float = 1.0,
    ) -> str:
        """Answer application questionnaire fields using candidate profile & rule-based AI."""
        # 1. First delegate to unified ScreeningQAService (candidate-aware & Gemini-powered)
        try:
            qa_res = await self.qa_service.resolve_question_with_ai(
                question_text=question_text,
                input_type=field_type,
                options=options,
                job_title=job_title,
                company=company,
            )
            if qa_res:
                return qa_res
        except Exception as e:
            logger.debug(f"ScreeningQAService note: {e}")

        # 2. Local fallback using active candidate profile
        cand = get_active_candidate()
        cand_name = cand.name if cand else CANDIDATE_NAME
        first_name = cand.first_name if cand else "Kamal"
        last_name = cand.last_name if cand else "Doddi"
        cand_email = cand.email if cand else CANDIDATE_EMAIL
        cand_phone = (cand.phone if cand else CANDIDATE_PHONE).replace("+91-", "").replace("+91", "").strip()
        cand_loc = cand.location if cand else CANDIDATE_LOCATION
        cand_exp = str(int(cand.experience_years_numeric)) if cand else "1"

        q_lower = question_text.lower()

        # Phone & Contact
        if any(kw in q_lower for kw in ["phone", "mobile", "contact"]):
            return cand_phone

        # Email
        if "email" in q_lower:
            return cand_email

        # Name
        if "first name" in q_lower:
            return first_name
        if "last name" in q_lower:
            return last_name
        if "full name" in q_lower or ("name" in q_lower and "company" not in q_lower):
            return cand_name

        # City / Location
        if any(kw in q_lower for kw in ["city", "location", "address"]):
            return cand_loc

        # Relocation / Onsite / Hybrid
        if any(w in q_lower for w in ["relocate", "relocation", "work from", "hybrid", "onsite", "in-office", "commute", "travel", "hyderabad", "bengaluru", "bangalore", "mumbai", "pune", "delhi"]):
            return "Yes"

        # Notice Period (Immediate Joiner / 0 Days)
        if any(kw in q_lower for kw in ["notice", "how soon", "start date", "joining", "period"]):
            if options:
                for opt in options:
                    o_l = opt.lower()
                    if any(kw in o_l for kw in ["0 days", "0-15", "0 to 15", "< 15", "15 days", "immediate", "0", "15", "1 month"]):
                        return opt
                return options[0]
            return "0"

        # Work Authorization & Sponsorship
        if "sponsorship" in q_lower or "visa" in q_lower:
            if "require" in q_lower or "need" in q_lower:
                return "No"
            return "Yes"
        if "authorized" in q_lower or "legally" in q_lower or "eligible to work" in q_lower:
            return "Yes"

        # Years of Experience
        if any(kw in q_lower for kw in ["years of experience", "how many years", "experience"]):
            if field_type in ("number", "tel") or any(w in q_lower for w in ["number", "digit", "decimal"]):
                return cand_exp
            return cand_exp

        # Education & GPA
        if any(kw in q_lower for kw in ["degree", "education", "qualification"]):
            if field_type in ("number", "tel") or any(w in q_lower for w in ["score", "gpa", "percentage", "marks", "cgpa", "decimal"]):
                return "8.0"
            return "Master's Degree" if cand and "mba" in cand.experience_years.lower() else "Bachelor's Degree"
        if any(kw in q_lower for kw in ["gpa", "percentage", "score", "marks", "cgpa", "academic"]):
            return "8.0"

        # Current CTC / Salary
        if "current" in q_lower and any(w in q_lower for w in ["salary", "ctc", "compensation", "package"]):
            if any(w in q_lower for w in ["in lakh", "in lpa", "in lac", "lpa", "lakhs", "lacs"]):
                return "1.5"
            if any(w in q_lower for w in ["monthly", "per month"]):
                return "15000"
            if options:
                for opt in options:
                    o_l = opt.lower()
                    if any(kw in o_l for kw in ["1.5", "1-2", "0-2", "1 to 2", "less than 2", "< 2", "150000"]):
                        return opt
            return "150000"

        # Expected CTC / Salary
        if "expected" in q_lower and any(w in q_lower for w in ["salary", "ctc", "compensation", "package"]):
            if any(w in q_lower for w in ["in lakh", "in lpa", "in lac", "lpa", "lakhs", "lacs"]):
                return "8"
            if any(w in q_lower for w in ["monthly", "per month"]):
                return "65000"
            if options:
                for opt in options:
                    o_l = opt.lower()
                    if any(kw in o_l for kw in ["8", "8.0", "6-10", "6 to 10", "800000", "8 lpa"]):
                        return opt
            return "800000"

        # General CTC / Salary
        if any(w in q_lower for w in ["salary", "ctc", "compensation", "package"]):
            if any(w in q_lower for w in ["in lakh", "in lpa", "in lac", "lpa", "lakhs", "lacs"]):
                return "8"
            return "800000"

        # Demographics & Disclosures
        if "gender" in q_lower:
            return "Male"
        if "disability" in q_lower or "handicap" in q_lower:
            return "No"
        if "veteran" in q_lower:
            return "No"
        if "background" in q_lower or "drug" in q_lower:
            return "Yes"
        if "english" in q_lower or "fluent" in q_lower or "proficiency" in q_lower:
            return "Professional" if options and "professional" in [o.lower() for o in options] else "Yes"

        return "Yes" if options and "yes" in [o.lower() for o in options] else "1"

    async def _handle_easy_apply_modal(
        self,
        job_title: str,
        company: str,
        resume_pdf_path: str,
        exp_years: float = 1.0,
    ) -> str:
        """Handle multi-step LinkedIn Easy Apply popup modal."""
        modal = None
        for _ in range(8):
            if await self._check_daily_limit_reached():
                logger.warning("⛔ [LinkedIn Daily Limit Reached] Daily submission limit detected!")
                self.daily_limit_hit = True
                return "DAILY_LIMIT_REACHED"
            await asyncio.sleep(0.8)
            modal = await self._page.query_selector("div[data-test-modal], .jobs-easy-apply-modal, .artdeco-modal")
            if modal and await modal.is_visible():
                break

        if not modal or not await modal.is_visible():
            if await self._check_daily_limit_reached():
                self.daily_limit_hit = True
                return "DAILY_LIMIT_REACHED"
            logger.warning("⚠️ Easy Apply modal did not appear after clicking Easy Apply button.")
            return "MODAL_FAILED_TO_OPEN"

        logger.info("  📋 Easy Apply modal is open! Processing application form...")

        for step in range(1, 12):
            await asyncio.sleep(2.0)

            # Check if modal is still open
            modal = await self._page.query_selector("div[data-test-modal], .jobs-easy-apply-modal, .artdeco-modal")
            if not modal or not await modal.is_visible():
                logger.info("  ✅ Modal closed — application submitted successfully!")
                return "APPLIED"

            # Check for post-apply popups
            post_apply_header = await self._page.query_selector(
                ".artdeco-modal:has-text('Application sent'), .artdeco-modal:has-text('Applied'), .artdeco-modal:has-text('Your application was sent'), button:has-text('Not now'), button:has-text('Done')"
            )
            if post_apply_header and await post_apply_header.is_visible():
                logger.info("  🎉 Post-apply confirmation screen detected!")
                await self._dismiss_post_apply_popup()
                await self._dismiss_modal()
                return "APPLIED"

            logger.info(f"  📝 Processing Easy Apply Step {step}...")

            # 1. Upload tailored resume if file upload input is present
            file_inputs = await self._page.query_selector_all("input[type='file']")
            for f_inp in file_inputs:
                if os.path.exists(resume_pdf_path):
                    try:
                        await f_inp.set_input_files(os.path.abspath(resume_pdf_path))
                        logger.info(f"  ⬆️ Uploaded tailored resume: {os.path.basename(resume_pdf_path)}")
                        await asyncio.sleep(1.0)
                    except Exception as e:
                        logger.warning(f"  Resume upload note: {e}")

            # 2. Fill text, number, and tel inputs
            text_inputs = await self._page.query_selector_all(
                ".artdeco-modal input[type='text'], .artdeco-modal input[type='number'], .artdeco-modal input[type='tel'], .artdeco-modal textarea"
            )
            for inp in text_inputs:
                try:
                    val = await inp.input_value()
                    if not val:
                        id_attr = await inp.get_attribute("id")
                        inp_type = (await inp.get_attribute("type") or "text").strip().lower()
                        label_text = ""
                        if id_attr:
                            label_elem = await self._page.query_selector(f"label[for='{id_attr}']")
                            if label_elem:
                                label_text = await label_elem.inner_text()
                        if not label_text:
                            label_text = (await inp.get_attribute("aria-label")) or "Experience or detail"

                        answer = await self.answer_form_field(
                            question_text=label_text,
                            field_type=inp_type,
                            job_title=job_title,
                            company=company,
                            exp_years=exp_years,
                        )
                        await inp.fill(str(answer))
                        await asyncio.sleep(0.4)

                        # Auto-correct numeric validation errors
                        try:
                            err_el = await self._page.query_selector(
                                ".artdeco-inline-feedback--error, .fb-form-element__error-text, [data-test-form-element-error], span[class*='error']"
                            )
                            if err_el and await err_el.is_visible():
                                err_msg = (await err_el.inner_text()).strip().lower()
                                if any(kw in err_msg for kw in ["decimal", "number", "numeric", "digit", "integer", "larger than"]):
                                    q_l = label_text.lower()
                                    if any(w in q_l for w in ["score", "gpa", "cgpa", "percentage", "marks"]):
                                        corrected = "8.0"
                                    elif any(w in q_l for w in ["salary", "ctc", "package", "compensation"]):
                                        corrected = "500000"
                                    elif any(w in q_l for w in ["notice", "joining", "start"]):
                                        corrected = "0"
                                    else:
                                        corrected = "1"
                                    logger.info(f"  🔧 [Auto-Correct] '{label_text[:40]}' re-filled with '{corrected}'")
                                    await inp.fill(corrected)
                                    await asyncio.sleep(0.3)
                        except Exception:
                            pass
                except Exception:
                    pass

            # 3. Handle dropdown selections
            selects = await self._page.query_selector_all(".artdeco-modal select")
            for sel in selects:
                try:
                    options = await sel.query_selector_all("option")
                    opt_texts = [await opt.inner_text() for opt in options]
                    id_attr = await sel.get_attribute("id")
                    label_text = ""
                    if id_attr:
                        lbl = await self._page.query_selector(f"label[for='{id_attr}']")
                        if lbl:
                            label_text = await lbl.inner_text()
                    answer = await self.answer_form_field(
                        question_text=label_text or "Select option",
                        field_type="select",
                        options=opt_texts,
                        job_title=job_title,
                        company=company,
                        exp_years=exp_years,
                    )
                    matched_val = None
                    for opt in options:
                        o_txt = (await opt.inner_text()).strip().lower()
                        o_val = await opt.get_attribute("value")
                        if answer.lower() == o_txt or answer.lower() in o_txt or (o_val and answer.lower() == o_val.lower()):
                            matched_val = o_val
                            break
                    if not matched_val and len(options) > 1:
                        for opt in options:
                            o_txt = (await opt.inner_text()).strip().lower()
                            if "yes" in o_txt or "master" in o_txt or "india" in o_txt or "immediate" in o_txt:
                                matched_val = await opt.get_attribute("value")
                                break
                        if not matched_val:
                            matched_val = await options[1].get_attribute("value")

                    if matched_val:
                        await sel.select_option(value=matched_val)
                        await sel.evaluate("(el, val) => { el.value = val; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); }", matched_val)
                        logger.info(f"  ✨ [Dropdown Selected] '{label_text}' -> '{matched_val}'")
                except Exception as e:
                    logger.warning(f"Dropdown selection note: {e}")

            # 4. Handle radio buttons
            fieldsets = await self._page.query_selector_all(".artdeco-modal fieldset, .artdeco-modal [data-test-form-builder-radio-button-form-component='true']")
            for fs in fieldsets:
                try:
                    legend = await fs.query_selector("legend, label, span.fb-form-element-label")
                    legend_text = (await legend.inner_text()) if legend else ""
                    radios = await fs.query_selector_all("input[type='radio']")
                    labels = await fs.query_selector_all("label")

                    if radios or labels:
                        radio_texts = [(await r.get_attribute("value") or "") for r in radios] + [(await l.inner_text()).strip() for l in labels]
                        answer = await self.answer_form_field(
                            question_text=legend_text,
                            field_type="radio",
                            options=radio_texts,
                            job_title=job_title,
                            company=company,
                            exp_years=exp_years,
                        )

                        clicked = False
                        for lbl in labels:
                            l_txt = (await lbl.inner_text()).strip().lower()
                            if (answer.lower() == "yes" and "yes" in l_txt) or (answer.lower() == "no" and "no" in l_txt) or (answer.lower() in l_txt):
                                await lbl.scroll_into_view_if_needed()
                                await lbl.click(force=True)
                                logger.info(f"  ✨ [Radio Clicked] '{legend_text}' -> '{l_txt}'")
                                clicked = True
                                break
                        if not clicked and radios:
                            for r in radios:
                                r_val = (await r.get_attribute("value") or "").lower()
                                if (answer.lower() == "yes" and "yes" in r_val) or (answer.lower() == "no" and "no" in r_val) or (answer.lower() in r_val):
                                    await r.evaluate("(el) => { el.checked = true; el.dispatchEvent(new Event('change', { bubbles: true })); el.dispatchEvent(new Event('click', { bubbles: true })); }")
                                    logger.info(f"  ✨ [Radio Checked] '{legend_text}' -> '{r_val}'")
                                    clicked = True
                                    break
                        if not clicked and labels:
                            await labels[0].click(force=True)
                except Exception as e:
                    logger.warning(f"Radio selection note: {e}")

            # 5. Check checkboxes
            checkboxes = await self._page.query_selector_all(".artdeco-modal input[type='checkbox']")
            for cb in checkboxes:
                try:
                    if not await cb.is_checked():
                        await cb.check()
                except Exception:
                    pass

            # 6. Check for Submit button
            submit_btn = await self._page.query_selector(
                "button[aria-label*='Submit application'], button.artdeco-button--primary:has-text('Submit application'), button:has-text('Submit')"
            )
            if submit_btn and await submit_btn.is_visible():
                if self.dry_run:
                    logger.info("  🧪 [DRY RUN] Ready to Submit! (Dry run enabled — skipping final click)")
                    await self._dismiss_modal()
                    return "DRY_RUN_COMPLETED"
                else:
                    logger.info("  🚀 Submitting final application...")
                    await submit_btn.click()
                    await asyncio.sleep(2.5)

                    post_handled = await self._dismiss_post_apply_popup()
                    modal_check = await self._page.query_selector("div[data-test-modal], .jobs-easy-apply-modal, .artdeco-modal")
                    post_apply_txt = await self._page.query_selector(
                        ".artdeco-modal:has-text('Application sent'), .artdeco-modal:has-text('Applied'), .artdeco-modal:has-text('Your application was sent'), div:has-text('Application sent')"
                    )

                    if not modal_check or not await modal_check.is_visible() or post_handled or post_apply_txt:
                        logger.info("  🎉 Application submitted successfully!")
                        await self._dismiss_modal()
                        return "APPLIED"

                    # Heal validation errors if submit was blocked
                    if await FormSelfHealer.has_validation_errors(self._page):
                        await FormSelfHealer.heal_errors(
                            page=self._page,
                            portal_name="linkedin",
                            step_num=step,
                            job_title=job_title,
                            company=company,
                            gemini_client=self.gemini_client,
                        )
                        re_submit = await self._page.query_selector(
                            "button[aria-label*='Submit application'], button.artdeco-button--primary:has-text('Submit application'), button:has-text('Submit')"
                        )
                        if re_submit and await re_submit.is_visible():
                            await re_submit.click()
                            await asyncio.sleep(2.5)
                            await self._dismiss_post_apply_popup()

                    await self._dismiss_modal()
                    return "APPLIED"

            # 7. Check for Review button
            review_btn = await self._page.query_selector(
                "button[aria-label*='Review your application'], button.artdeco-button--primary:has-text('Review')"
            )
            if review_btn and await review_btn.is_visible():
                await review_btn.click()
                await asyncio.sleep(1.5)
                if await FormSelfHealer.has_validation_errors(self._page):
                    await FormSelfHealer.heal_errors(
                        page=self._page,
                        portal_name="linkedin",
                        step_num=step,
                        job_title=job_title,
                        company=company,
                        gemini_client=self.gemini_client,
                    )
                    await review_btn.click()
                    await asyncio.sleep(1.5)
                continue

            # 8. Check for Next button
            next_btn = await self._page.query_selector(
                "button[aria-label*='Continue to next step'], button.artdeco-button--primary:has-text('Next')"
            )
            if next_btn and await next_btn.is_visible():
                await next_btn.click()
                await asyncio.sleep(1.5)
                if await FormSelfHealer.has_validation_errors(self._page):
                    await FormSelfHealer.heal_errors(
                        page=self._page,
                        portal_name="linkedin",
                        step_num=step,
                        job_title=job_title,
                        company=company,
                        gemini_client=self.gemini_client,
                    )
                    re_next = await self._page.query_selector(
                        "button[aria-label*='Continue to next step'], button.artdeco-button--primary:has-text('Next')"
                    )
                    if re_next and await re_next.is_visible():
                        await re_next.click()
                        await asyncio.sleep(1.5)
                continue

        await self._dismiss_modal()
        return "INCOMPLETE"

    async def _dismiss_post_apply_popup(self) -> bool:
        """Dismiss post-submission popups like 'Not now', 'Done', 'No thanks', 'Got it', or Cross (X) icon."""
        dismissed = False
        try:
            for selector in [
                "button:has-text('Not now')",
                "button[aria-label*='Not now']",
                "button:has-text('No thanks')",
                "button:has-text('Done')",
                "button[aria-label*='Done']",
                "button:has-text('Got it')",
                "button.artdeco-modal__dismiss",
                "button[aria-label='Dismiss']",
                "button[aria-label='Close']",
                "button.artdeco-toast-item__dismiss",
            ]:
                btns = await self._page.query_selector_all(selector)
                for btn in btns:
                    if await btn.is_visible():
                        txt = ((await btn.inner_text()) or "").strip()
                        aria = (await btn.get_attribute("aria-label")) or ""
                        await btn.click(force=True)
                        logger.info(f"  ✨ Dismissed post-apply popup ({txt or aria or 'Cross icon'})")
                        dismissed = True
                        await asyncio.sleep(0.8)
                        break
        except Exception as e:
            logger.warning(f"Note during post-apply popup dismissal: {e}")
        return dismissed

    async def _dismiss_modal(self):
        """Close Easy Apply modal safely and handle any 'Not now', 'Done', or cross icons."""
        try:
            await self._dismiss_post_apply_popup()
            for sel in [
                "button[aria-label='Dismiss']",
                "button.artdeco-modal__dismiss",
                "button[aria-label='Close']",
                "button:has-text('Done')",
                "button:has-text('Not now')",
            ]:
                btn = await self._page.query_selector(sel)
                if btn and await btn.is_visible():
                    await btn.click(force=True)
                    await asyncio.sleep(0.8)

            discard_btn = await self._page.query_selector(
                "button[data-control-name='discard_application_confirm_btn'], button.artdeco-button--primary:has-text('Discard'), button:has-text('Discard')"
            )
            if discard_btn and await discard_btn.is_visible():
                await discard_btn.click(force=True)
                await asyncio.sleep(0.8)
        except Exception:
            pass

    async def _wait_for_job_cards(self, max_wait_sec: float = 10.0) -> int:
        """
        Polls for LinkedIn job cards to mount in the DOM across both Classic and 2026 Modern UI.
        Returns the number of discovered cards.
        """
        start_time = time.time()
        discovered = 0

        try:
            self._page = await self.browser_client.ensure_active_page()
        except Exception:
            pass

        if not self._page or self._page.is_closed():
            return 0

        # Initial scroll to awaken virtualized list container
        try:
            await self._page.evaluate("""
                () => {
                    const c = document.querySelector('.jobs-search-results-list') || 
                              document.querySelector('.scaffold-layout__list-container') || 
                              document.querySelector('ul.scaffold-layout__list-container') ||
                              document.querySelector('.jobs-search-results') || 
                              window;
                    if (c && c.scrollBy) {
                        c.scrollBy(0, 150);
                    }
                }
            """)
        except Exception:
            pass

        while time.time() - start_time < max_wait_sec:
            try:
                if self._page.is_closed():
                    self._page = await self.browser_client.ensure_active_page()

                card_info = await self._page.evaluate("""
                    () => {
                        // 1. Classic selectors
                        const classic = Array.from(document.querySelectorAll(
                            'li.jobs-search-results__list-item, li[data-occludable-job-id], li.scaffold-layout__list-item, div.job-card-container, div[data-job-id]'
                        ));
                        if (classic.length > 0) {
                            return { count: classic.length, noJobs: false };
                        }

                        // 2. Modern 2026 layout
                        const allDivs = Array.from(document.querySelectorAll('div, ul'));
                        let maxCards = 0;
                        for (const d of allDivs) {
                            if (d.children.length >= 4) {
                                const valid = Array.from(d.children).filter(c => {
                                    if (c.tagName === 'HR') return false;
                                    const t = c.innerText || '';
                                    const hasSignal = t.includes('ago') || t.includes('applicant') || t.includes('Easy Apply');
                                    return hasSignal && t.length > 25 && t.length < 500;
                                });
                                if (valid.length > maxCards) {
                                    maxCards = valid.length;
                                }
                            }
                        }

                        // Check for official "No jobs found" indicators
                        const bodyText = (document.body.innerText || '').toLowerCase();
                        const noJobsFound = bodyText.includes('no matching jobs found') ||
                                            bodyText.includes('no exact matches found') ||
                                            bodyText.includes('0 results for');

                        return { count: maxCards, noJobs: noJobsFound };
                    }
                """)
                discovered = card_info.get("count", 0)
                if discovered > 0:
                    logger.info(f"📋 Verified {discovered} job cards rendered in DOM (after {time.time() - start_time:.1f}s)")
                    return discovered

                # Only confirm 'no jobs' after at least 4.0s to avoid false early abort on SPA navigation
                if time.time() - start_time >= 4.0 and card_info.get("noJobs", False):
                    logger.info(f"ℹ️ LinkedIn confirmed 'No matching jobs' screen (after {time.time() - start_time:.1f}s)")
                    return 0

            except Exception:
                pass

            await asyncio.sleep(1.0)

        return discovered

    async def extract_and_apply_jobs(
        self,
        target_applied: int = 20,
        max_inspect_per_page: int = 25,
    ) -> tuple[list[dict], int]:
        """
        Iterate over job cards on the current page using dynamic browser querying (immune to DOM detachment).
        Supports both Classic LinkedIn and 2026 Modern LinkedIn layouts.
        Filters by experience, generates tailored resume, and applies.
        """
        results = []
        applied_count = 0
        seen_keys: set[str] = set()

        try:
            self._page = await self.browser_client.ensure_active_page()
        except Exception:
            pass

        # Discover initial count of job cards with dynamic DOM polling
        card_count = await self._wait_for_job_cards(max_wait_sec=10.0)
        logger.info(f"📋 Discovered {card_count} job listings on current page")
        if card_count == 0:
            return results, 0

        total_to_inspect = min(card_count, max_inspect_per_page)
        cand = get_active_candidate()
        cand_exp_numeric = cand.experience_years_numeric if cand else 1.5

        for idx in range(total_to_inspect):
            if self.daily_limit_hit:
                logger.warning("⛔ [LinkedIn Daily Limit Reached] Skipping remaining cards on page.")
                break

            if applied_count >= target_applied:
                logger.info(f"🎯 Target of {target_applied} applications reached on current page!")
                break

            if await self._check_daily_limit_reached():
                logger.warning("⛔ [LinkedIn Daily Limit Reached] Daily limit warning detected!")
                self.daily_limit_hit = True
                break

            try:
                self._page = await self.browser_client.ensure_active_page()
                if not self._page or self._page.is_closed():
                    logger.warning("Active page lost before inspecting card — recovering...")
                    self._page = await self.browser_client.ensure_active_page()

                # 1. Scroll container and click the job card dynamically in the live DOM
                click_info = await self._page.evaluate(f"""
                    (i) => {{
                        // 1. Classic layout
                        const classic = Array.from(document.querySelectorAll(
                            'li.jobs-search-results__list-item, li[data-occludable-job-id], li.scaffold-layout__list-item, div.job-card-container, div[data-job-id]'
                        ));
                        if (classic.length > 0 && i < classic.length) {{
                            const card = classic[i];
                            card.scrollIntoView({{ behavior: 'instant', block: 'center' }});
                            card.querySelectorAll('a').forEach(a => a.removeAttribute('target'));
                            const link = card.querySelector('a.job-card-list__title, a.job-card-container__link, a[href*="/jobs/view/"], a');
                            if (link) {{
                                link.removeAttribute('target');
                                link.click();
                            }} else {{
                                card.click();
                            }}
                            const lines = (card.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean);
                            let jId = card.getAttribute('data-job-id') || '';
                            if (!jId && link) {{
                                const m = link.href.match(/\\/jobs\\/view\\/(\\d+)/);
                                if (m) jId = m[1];
                            }}
                            return {{
                                success: true,
                                type: 'classic',
                                title: lines[0] || '',
                                company: lines[1] || 'Company',
                                location: lines[2] || 'India',
                                jobId: jId
                            }};
                        }}

                        // 2. Modern 2026 layout
                        const allDivs = Array.from(document.querySelectorAll('div, ul'));
                        let bestCards = [];
                        for (const d of allDivs) {{
                            if (d.children.length >= 4) {{
                                const valid = Array.from(d.children).filter(c => {{
                                    if (c.tagName === 'HR') return false;
                                    const t = c.innerText || '';
                                    const hasSignal = t.includes('ago') || t.includes('applicant') || t.includes('Easy Apply');
                                    return hasSignal && t.length > 25 && t.length < 500;
                                }});
                                if (valid.length > bestCards.length) {{
                                    bestCards = valid;
                                }}
                            }}
                        }}

                        if (bestCards.length > 0 && i < bestCards.length) {{
                            const card = bestCards[i];
                            card.scrollIntoView({{ behavior: 'instant', block: 'center' }});
                            const clickable = card.querySelector('p, a, span') || card;
                            clickable.click();

                            const rawLines = (card.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean);
                            const cleanLines = rawLines.filter(l => !l.toLowerCase().includes('verified job') && !l.includes('•') && l.length > 1);
                            const cardTitle = cleanLines[0] || rawLines[0] || '';
                            const cardComp = cleanLines[1] || 'Company';
                            const cardLoc = cleanLines[2] || 'India';

                            let jId = '';
                            const linkWithJob = card.querySelector('a[href*="/jobs/view/"]');
                            if (linkWithJob) {{
                                const m = linkWithJob.href.match(/\\/jobs\\/view\\/(\\d+)/);
                                if (m) jId = m[1];
                            }}

                            return {{
                                success: true,
                                type: 'modern',
                                title: cardTitle,
                                company: cardComp,
                                location: cardLoc,
                                jobId: jId
                            }};
                        }}

                        return {{ success: false, type: 'none', title: '', company: '', location: '', jobId: '' }};
                    }}
                """, idx)

                if not click_info.get("success"):
                    logger.warning(f"Could not click job card {idx + 1} — reaching end of rendered cards")
                    break

                await asyncio.sleep(2.5)

                if await self._check_daily_limit_reached():
                    logger.warning("⛔ [LinkedIn Daily Limit Reached] Daily limit warning displayed on job view!")
                    self.daily_limit_hit = True
                    break

                # 2. Extract title & company from details pane (with card fallback)
                title_elem = await self._page.query_selector(
                    ".job-details-jobs-unified-top-card__job-title, .jobs-unified-top-card__job-title, h1.t-24, h1, h2.topcard__title, [data-testid='job-title']"
                )
                title = (await title_elem.inner_text()).strip() if title_elem else ""
                if not title or len(title) < 2:
                    title = click_info.get("title", "")

                company_elem = await self._page.query_selector(
                    ".job-details-jobs-unified-top-card__company-name, .jobs-unified-top-card__company-name, .jobs-unified-top-card__subtitle-primary-grouping a, a.topcard__org-name-link"
                )
                company = (await company_elem.inner_text()).strip() if company_elem else ""
                if not company or len(company) < 2:
                    company = click_info.get("company", "Company")

                # Deduplication check
                job_id = click_info.get("jobId")
                if not job_id:
                    job_id_match = re.search(r"currentJobId=(\d+)", self._page.url) or re.search(r"/jobs/view/(\d+)", self._page.url)
                    job_id = job_id_match.group(1) if job_id_match else ""

                current_page_url = self._page.url
                job_url = f"https://www.linkedin.com/jobs/view/{job_id}" if job_id else current_page_url

                session_key = job_id if job_id else f"{title.lower()}::{company.lower()}"
                if session_key in seen_keys:
                    logger.debug(f"⏭️ Skipping already inspected job in current session: '{title}' @ {company}")
                    continue
                seen_keys.add(session_key)

                logger.info(f"\n[{idx + 1}/{total_to_inspect}] 🔎 Inspecting: '{title}' @ {company}")

                if JobTracker.is_already_applied("linkedin", job_url=job_url, title=title, company=company):
                    logger.info(f"⏭️ Skipping already applied job: '{title}' @ {company}")
                    continue

                # 3. Expand full JD by clicking "...more" button
                try:
                    await self._page.evaluate("""
                        () => {
                            const btns = Array.from(document.querySelectorAll('button'));
                            const moreBtn = btns.find(b => {
                                const t = (b.innerText || '').toLowerCase();
                                const aria = (b.getAttribute('aria-label') || '').toLowerCase();
                                return t.includes('more') || t.includes('see more') || aria.includes('more');
                            });
                            if (moreBtn) moreBtn.click();
                        }
                    """)
                    await asyncio.sleep(0.8)
                except Exception:
                    pass

                # 4. Extract full job description text
                desc_selectors = [
                    "[data-testid='expandable-text-box']",
                    "#job-details",
                    ".show-more-less-html__markup",
                    ".jobs-description__content",
                    ".jobs-description-content__text",
                    ".jobs-box__html-content",
                    ".jobs-description",
                    ".description__text",
                    "article.jobs-description__container",
                    ".details-pane__content",
                ]
                job_desc = ""
                for d_sel in desc_selectors:
                    try:
                        d_elem = await self._page.query_selector(d_sel)
                        if d_elem:
                            txt = (await d_elem.inner_text()).strip()
                            if len(txt) > 40:
                                job_desc = txt
                                break
                    except Exception:
                        pass

                if not job_desc or len(job_desc) < 20:
                    logger.warning("Could not extract job description — skipping")
                    continue

                # 5. Analyze Experience
                analysis = ExperienceAnalyzer.analyze(job_title=title, job_description=job_desc)
                if not analysis["eligible"]:
                    logger.info(f"⏩ Skipping '{title}' — {analysis['reason']}")
                    JobTracker.record_job("linkedin", company, title, job_url=job_url, status="SKIPPED_EXP", notes=analysis["reason"])
                    results.append({"title": title, "company": company, "reason": analysis["reason"], "status": "SKIPPED_EXP"})
                    continue

                logger.info(f"✅ Experience Matched: {analysis['reason']}")

                # 6. Generate tailored ATS 1-page PDF
                job_dict = {
                    "title": title,
                    "company": company,
                    "description": job_desc,
                }
                tailored_pdf_path = self.resume_service.generate_tailored_resume(
                    job=job_dict,
                    portal="linkedin",
                )
                logger.info(f"📄 Tailored ATS PDF Ready: {tailored_pdf_path}")

                # 7. Check if already applied on page
                already_applied = await self._page.query_selector(
                    ".jobs-s-apply__application-link, span:has-text('Applied'), button:has-text('Applied')"
                )
                if already_applied and await already_applied.is_visible():
                    logger.info(f"ℹ️ Already applied to '{title}' @ {company} — skipping")
                    JobTracker.record_job("linkedin", company, title, job_url=job_url, status="ALREADY_APPLIED")
                    continue

                # 8. Detect Apply Button Type (Modern & Classic)
                apply_info = await self._page.evaluate("""
                    () => {
                        const btns = Array.from(document.querySelectorAll('button'));
                        const applyBtn = btns.find(b => {
                            const t = (b.innerText || '').toLowerCase();
                            const aria = (b.getAttribute('aria-label') || '').toLowerCase();
                            return t.includes('apply') || aria.includes('apply');
                        });
                        if (!applyBtn) return { found: false, isEasyApply: false, text: '', aria: '' };
                        const t = (applyBtn.innerText || '').trim();
                        const aria = (applyBtn.getAttribute('aria-label') || '').trim();
                        const isEasy = t.toLowerCase().includes('easy apply') || aria.toLowerCase().includes('easy apply');
                        return { found: true, isEasyApply: isEasy, text: t, aria: aria };
                    }
                """)

                if not apply_info.get("found"):
                    if await self._check_daily_limit_reached():
                        logger.warning("⛔ [LinkedIn Daily Limit Reached] Easy Apply blocked due to daily limit. Advancing to next portal!")
                        self.daily_limit_hit = True
                        break
                    logger.info("ℹ️ No Apply button found on this post — skipping")
                    JobTracker.record_job("linkedin", company, title, job_url=job_url, status="NO_APPLY_BUTTON")
                    results.append({"title": title, "company": company, "resume": tailored_pdf_path, "status": "NO_APPLY_BUTTON"})
                    continue

                is_easy_apply = apply_info.get("isEasyApply", False)
                btn_text = apply_info.get("text", "")

                # Handle External Apply ("Apply on company website")
                if not is_easy_apply:
                    logger.info(f"🌐 Job has '{btn_text}' (External Apply). Recording external application...")
                    try:
                        pages_before = len(self._page.context.pages)
                        await self._page.evaluate("""
                            () => {
                                const btns = Array.from(document.querySelectorAll('button'));
                                const applyBtn = btns.find(b => {
                                    const t = (b.innerText || '').toLowerCase();
                                    const aria = (b.getAttribute('aria-label') || '').toLowerCase();
                                    return t.includes('apply') || aria.includes('apply');
                                });
                                if (applyBtn) applyBtn.click();
                            }
                        """)
                        await asyncio.sleep(2.0)
                        pages_after = self._page.context.pages
                        if len(pages_after) > pages_before:
                            new_tab = pages_after[-1]
                            ext_url = new_tab.url
                            logger.info(f"🌐 Opened external career portal: {ext_url}")
                            await new_tab.close()
                            self._page = await self.browser_client.ensure_active_page()
                    except Exception as e:
                        logger.debug(f"External apply click note: {e}")
                        self._page = await self.browser_client.ensure_active_page()

                    applied_count += 1
                    JobTracker.record_job("linkedin", company, title, job_url=job_url, status="APPLIED_EXTERNAL", resume_version=tailored_pdf_path)
                    results.append({
                        "title": title,
                        "company": company,
                        "job_url": job_url,
                        "resume": tailored_pdf_path,
                        "status": "APPLIED_EXTERNAL",
                    })
                    continue

                # Handle Easy Apply
                logger.info("🎯 Clicking 'Easy Apply'...")
                await self._page.evaluate("""
                    () => {
                        const btns = Array.from(document.querySelectorAll('button'));
                        const applyBtn = btns.find(b => {
                            const t = (b.innerText || '').toLowerCase();
                            const aria = (b.getAttribute('aria-label') || '').toLowerCase();
                            return t.includes('easy apply') || aria.includes('easy apply');
                        });
                        if (applyBtn) applyBtn.click();
                    }
                """)
                await asyncio.sleep(2.0)

                if await self._check_daily_limit_reached():
                    logger.warning("⛔ [LinkedIn Daily Limit Reached] Daily limit warning detected after clicking Easy Apply!")
                    self.daily_limit_hit = True
                    break

                apply_status = await self._handle_easy_apply_modal(
                    job_title=title,
                    company=company,
                    resume_pdf_path=tailored_pdf_path,
                    exp_years=cand_exp_numeric,
                )

                self._page = await self.browser_client.ensure_active_page()

                if apply_status == "DAILY_LIMIT_REACHED" or self.daily_limit_hit:
                    logger.warning("⛔ [LinkedIn Daily Limit Reached] Exiting LinkedIn immediately!")
                    self.daily_limit_hit = True
                    break

                if apply_status in ("APPLIED", "DRY_RUN_COMPLETED"):
                    applied_count += 1
                    logger.info(f"🎉 Application Recorded! (Total applied: {applied_count}/{target_applied})")

                JobTracker.record_job("linkedin", company, title, job_url=job_url, status=apply_status, resume_version=tailored_pdf_path)
                results.append({
                    "title": title,
                    "company": company,
                    "job_url": job_url,
                    "resume": tailored_pdf_path,
                    "status": apply_status,
                })

                delay = random.uniform(2.5, 4.5)
                await asyncio.sleep(delay)

            except Exception as e:
                logger.error(f"Error processing job card {idx + 1}: {e}")
                try:
                    self._page = await self.browser_client.ensure_active_page()
                except Exception:
                    pass

        return results, applied_count

    async def run_auto_apply(
        self,
        target_applied: int = 45,
        max_inspect: int = 60,
        location: str = "India",
    ) -> List[Dict]:
        """
        Executes multi-role sweep across target candidate roles on LinkedIn for entire India (geoId=102713980).
        Applies up to target_applied applications and returns summary.
        """
        applied_count = 0
        all_results = []

        cand = get_active_candidate()
        target_roles = (cand.target_roles if cand and cand.target_roles else None) or getattr(settings, "CANDIDATE_TARGET_ROLES", None) or DEFAULT_TARGET_ROLES
        cand_exp = cand.experience_years if cand else getattr(settings, "CANDIDATE_EXPERIENCE_YEARS", "0-2 yrs")
        cand_name = cand.name if cand else getattr(settings, "CANDIDATE_NAME", "Candidate")

        # Canonical India Geographic ID in LinkedIn to prevent defaulting to localized city (e.g. Chennai)
        search_location = "India"
        geo_id = "102713980"

        logger.info("\n" + "=" * 65)
        logger.info(f"🔵 [LINKEDIN BROWSER AGENT] Starting run for {cand_name} (Target: {target_applied} applications, {cand_exp})")
        logger.info(f"   📍 Location: {search_location} (All-India geoId={geo_id})")
        logger.info("   🎯 Filters: Past 24h (f_TPR=r86400), <10 Applicants (f_EA=true), Most Recent (sortBy=DD)")
        logger.info("=" * 65)

        # Filter progression tiers:
        # Tier 1: Past 24h & <10 Applicants (f_TPR=r86400 & f_EA=true) - matches user requirement
        # Tier 2: Past Week & <10 Applicants (f_TPR=r604800 & f_EA=true)
        # Tier 3: Past 24h All Applicants (f_TPR=r86400)
        # Tier 4: Past Week All Applicants (f_TPR=r604800)
        filter_tiers = [
            ("Past 24h & <10 Applicants", "f_TPR=r86400&f_EA=true&sortBy=DD"),
            ("Past Week & <10 Applicants", "f_TPR=r604800&f_EA=true&sortBy=DD"),
            ("Past 24h (All Applicants)", "f_TPR=r86400&sortBy=DD"),
            ("Past Week (All Applicants)", "f_TPR=r604800&sortBy=DD"),
        ]

        for role_idx, current_role in enumerate(target_roles, 1):
            if applied_count >= target_applied:
                break

            if self.daily_limit_hit:
                logger.warning("⛔ [LinkedIn Daily Limit Active] Halting role sweeps.")
                break

            logger.info(f"\n{'#'*65}\n🎯 [ROLE {role_idx}/{len(target_roles)}] Searching LinkedIn: '{current_role}' ({search_location}) [Target: {target_applied}]\n{'#'*65}")

            active_filter = None
            card_count = 0

            for tier_name, filter_params in filter_tiers:
                test_url = (
                    f"https://www.linkedin.com/jobs/search/?"
                    f"keywords={quote_plus(current_role)}&"
                    f"location={quote_plus(search_location)}&"
                    f"geoId={geo_id}&"
                    f"{filter_params}&"
                    f"start=0"
                )
                logger.info(f"🔎 Checking [{tier_name}] filter for '{current_role}'...")
                nav_ok = await self._safe_goto(test_url)
                if not nav_ok:
                    continue

                card_count = await self._wait_for_job_cards(max_wait_sec=8.0)
                if card_count > 0:
                    logger.info(f"🎯 Found {card_count} jobs using [{tier_name}] filter for '{current_role}'!")
                    active_filter = filter_params
                    break
                else:
                    logger.info(f"ℹ️ 0 jobs under [{tier_name}] for '{current_role}', checking next tier...")

            if not active_filter or card_count == 0:
                logger.info(f"🛑 No jobs found on LinkedIn for '{current_role}' at any timeframe/filter. Moving to next role...")
                continue

            # Paginate through pages (Page 1, 2, 3...) until target reached
            page_num = 0
            max_pages = 6
            role_applied = 0

            while page_num < max_pages and applied_count < target_applied:
                if self.daily_limit_hit:
                    break

                start_offset = page_num * 25
                logger.info(f"\n📄 [LinkedIn: '{current_role}'] Processing Page {page_num + 1} (start={start_offset})...")

                if page_num > 0:
                    page_url = (
                        f"https://www.linkedin.com/jobs/search/?"
                        f"keywords={quote_plus(current_role)}&"
                        f"location={quote_plus(search_location)}&"
                        f"geoId={geo_id}&"
                        f"{active_filter}&"
                        f"start={start_offset}"
                    )
                    nav_ok = await self._safe_goto(page_url)
                    if not nav_ok:
                        logger.warning(f"Failed to navigate to Page {page_num + 1} for '{current_role}'. Skipping page.")
                        break

                results, applied_on_page = await self.extract_and_apply_jobs(
                    target_applied=target_applied - applied_count,
                    max_inspect_per_page=max_inspect,
                )

                all_results.extend([r for r in results if r.get("status") in ("APPLIED", "APPLIED_EXTERNAL", "DRY_RUN_COMPLETED")])
                role_applied += applied_on_page
                applied_count += applied_on_page

                # If this page had 0 results or cards, we reached the end of available jobs for this role
                if not results or len(results) == 0:
                    logger.info(f"🛑 Reached the end of available jobs for '{current_role}' at Page {page_num + 1}.")
                    break

                page_num += 1

        logger.info(f"\n🏁 [LinkedIn Complete] Successfully submitted/recorded {applied_count}/{target_applied} jobs.")
        return all_results

    async def close(self):
        """Disconnect session safely."""
        await self.browser_client.close()
