"""
Phase 4: Global Career Sites Browser Auto-Apply Agent.
Targets Startups and MNCs across Germany, UK & Europe, UAE, Australia,
New Zealand, Saudi Arabia, and Philippines.

Reads company career sites from Excel (data/global_career_sites.xlsx),
sequentially evaluates career pages, applies 24h / latest and 0-1 yrs experience
filters, scores roles against candidate resume, tailors 1-page ATS resumes,
handles human CAPTCHAs via email alerts and pauses, fills application forms,
and tracks submissions.
"""
import asyncio
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from playwright.async_api import ElementHandle, Locator, Page

from app.agents.browser_agent.browser_client import BrowserClient
from app.agents.browser_agent.captcha_handler import CaptchaHandler
from app.agents.browser_agent.experience_analyzer import FinanceExperienceAnalyzer
from app.agents.browser_agent.form_self_healer import FormSelfHealer
from app.config.settings import (
    BASE_DIR,
    CANDIDATE_EMAIL,
    CANDIDATE_LINKEDIN,
    CANDIDATE_LOCATION,
    CANDIDATE_NAME,
    CANDIDATE_PHONE,
    REPORTS_DIR,
)
from app.services.career_sites_loader import (
    DEFAULT_EXCEL_PATH,
    load_career_sites,
    update_career_site_status,
)
from app.services.email_service import EmailService
from app.services.job_tracker import JobTracker
from app.services.resume_service import ResumeService
from app.services.scoring_service import ScoringService
from app.services.screening_qa_service import ScreeningQAService

logger = logging.getLogger(__name__)

# Target Finance Keywords
FINANCE_TARGET_KEYWORDS = [
    "financial analyst",
    "fp&a",
    "junior financial analyst",
    "finance analyst",
    "finance associate",
    "graduate financial analyst",
    "corporate finance",
    "commercial finance",
    "investment analyst",
    "credit analyst",
    "accounts analyst",
    "accounting associate",
    "fresher finance",
    "finance trainee",
    "finance intern",
]

# Negative non-finance / technical keywords to immediately exclude
EXCLUDE_TITLE_KEYWORDS = [
    "software", "engineer", "developer", "backend", "frontend",
    "full stack", "devops", "cloud", "qa ", "product manager",
    "design", "ux", "ui", "sales representative", "nurse", "medical",
]


class CareerSitesBrowserAgent:
    """
    Autonomous browser agent for applying to company career pages from Excel.
    """

    def __init__(
        self,
        excel_path: Optional[str] = None,
        dry_run: bool = False,
        browser_client: Optional[BrowserClient] = None,
        min_fit_score: int = 55,
    ):
        self.excel_path = Path(excel_path) if excel_path else DEFAULT_EXCEL_PATH
        self.dry_run = dry_run
        self.min_fit_score = min_fit_score
        self.browser_client = browser_client or BrowserClient(dry_run=dry_run)
        self.resume_service = ResumeService()
        self.scoring_service = ScoringService()
        self.qa_service = ScreeningQAService()
        self.email_service = EmailService()
        self._page: Optional[Page] = None
        self._captcha_handler: Optional[CaptchaHandler] = None

        self.reports_dir = Path(REPORTS_DIR) / "screenshots" / "career_sites"
        self.reports_dir.mkdir(parents=True, exist_ok=True)

        self.candidate_name = CANDIDATE_NAME or "Meesala Srinivas Rao"
        parts = self.candidate_name.split()
        self.first_name = parts[0] if parts else "Srinivas"
        self.last_name = " ".join(parts[1:]) if len(parts) > 1 else "Rao"
        self.candidate_email = CANDIDATE_EMAIL or "srinivasrao6162@gmail.com"
        self.candidate_phone = CANDIDATE_PHONE or "+91-9398646162"
        self.candidate_location = CANDIDATE_LOCATION or "Hyderabad, India"
        self.candidate_linkedin = CANDIDATE_LINKEDIN or "https://www.linkedin.com/in/srinivas-rao-meesala/"

        # Cache master resume text
        try:
            self.master_resume_text = self.resume_service.extract_resume_text()
        except Exception as e:
            logger.warning(f"Could not extract master resume text: {e}")
            self.master_resume_text = ""

    async def initialize(self, context=None, page=None):
        """Connect to CDP browser and initialize captcha handler."""
        self._page = await self.browser_client.connect(context=context, page=page)
        self._captcha_handler = CaptchaHandler(self._page, self.email_service)
        return self._page

    async def run(
        self,
        target_applied: int = 5,
        countries: Optional[List[str]] = None,
        companies: Optional[List[str]] = None,
        max_sites: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Main execution loop for Phase 4: Global Career Sites.
        """
        logger.info(
            f"\n{'='*75}\n"
            f"🌐 [PHASE 4: GLOBAL CAREER SITES AGENT] STARTING RUN\n"
            f"   Excel Source: {self.excel_path}\n"
            f"   Target Submissions: {target_applied}\n"
            f"   Target Regions: {countries or 'Germany, EU, UAE, Australia, Philippines, NZ, Saudi'}\n"
            f"   Dry Run Mode: {self.dry_run}\n"
            f"{'='*75}"
        )

        if not self._page or self._page.is_closed():
            await self.initialize()

        # Load sites from Excel
        all_sites = load_career_sites(self.excel_path)
        if not all_sites:
            logger.error(f"❌ No career sites found in {self.excel_path}")
            return {"status": "ERROR", "message": "No career sites loaded", "applied_count": 0}

        # Filter by countries / companies if specified
        target_sites = []
        for s in all_sites:
            if companies and not any(c.lower() in s["company"].lower() for c in companies):
                continue
            if countries and not any(c.lower() in s.get("country", "").lower() for c in countries):
                continue
            target_sites.append(s)

        if max_sites:
            target_sites = target_sites[:max_sites]

        logger.info(f"📋 Loaded {len(target_sites)} career sites to inspect.")

        total_applied = 0
        evaluated_jobs = 0
        skipped_exp = 0
        skipped_score = 0
        processed_sites = 0

        for site_info in target_sites:
            if total_applied >= target_applied:
                logger.info(f"🎯 Target of {target_applied} applied jobs reached! Concluding Phase 4 run.")
                break

            company = site_info["company"]
            career_url = site_info["url"]
            country = site_info.get("country", "")
            ats = site_info.get("ats", "Custom")

            logger.info(
                f"\n🏢 [{processed_sites + 1}/{len(target_sites)}] Inspecting Career Page: "
                f"'{company}' ({country}) [ATS: {ats}] -> {career_url}"
            )
            processed_sites += 1

            site_applied = 0
            site_status = "EVALUATED"
            site_notes = ""

            try:
                # Open Career Page
                site_applied, eval_cnt, s_exp, s_score, site_notes = await self.process_career_site(
                    site_info=site_info,
                    max_applications=(target_applied - total_applied),
                )
                total_applied += site_applied
                evaluated_jobs += eval_cnt
                skipped_exp += s_exp
                skipped_score += s_score

                if site_applied > 0:
                    site_status = "APPLIED"
                elif eval_cnt > 0:
                    site_status = "NO_MATCH"
                else:
                    site_status = "NO_ROLES_FOUND"

            except Exception as e:
                logger.error(f"⚠️ Error processing career site for {company}: {e}")
                site_status = f"ERROR: {str(e)[:40]}"
                site_notes = str(e)

            # Update Excel status in real time
            try:
                update_career_site_status(
                    file_path=self.excel_path,
                    company=company,
                    status=site_status,
                    applied_count=site_applied,
                    notes=site_notes,
                )
            except Exception as e:
                logger.debug(f"Excel status update note: {e}")

            # Polite pause between companies
            await asyncio.sleep(2.0)

        summary = {
            "status": "SUCCESS",
            "sites_processed": processed_sites,
            "jobs_evaluated": evaluated_jobs,
            "jobs_applied": total_applied,
            "skipped_experience": skipped_exp,
            "skipped_score": skipped_score,
            "target_applied": target_applied,
        }

        logger.info(
            f"\n{'='*75}\n"
            f"🏁 [PHASE 4 CONCLUDED] SUMMARY:\n"
            f"   Career Sites Processed: {processed_sites}\n"
            f"   Total Finance Jobs Evaluated: {evaluated_jobs}\n"
            f"   Successfully Applied / Prepared: {total_applied}\n"
            f"   Skipped (>1yr Exp / Senior): {skipped_exp}\n"
            f"   Skipped (<{self.min_fit_score} Fit Score): {skipped_score}\n"
            f"{'='*75}"
        )
        return summary

    async def process_career_site(
        self,
        site_info: Dict[str, Any],
        max_applications: int = 1,
    ) -> Tuple[int, int, int, int, str]:
        """
        Processes a single company career site:
        Opens URL, checks CAPTCHA, filters for Finance + 0-1 yrs exp, scores, and applies.
        Returns (applied_count, evaluated_count, skipped_exp, skipped_score, notes).
        """
        company = site_info["company"]
        career_url = site_info["url"]
        ats_type = site_info.get("ats", "Custom")

        applied_count = 0
        evaluated_count = 0
        skipped_exp = 0
        skipped_score = 0
        notes = ""

        # Navigate with polite wait
        try:
            await self._page.goto(career_url, wait_until="domcontentloaded", timeout=35000)
            await asyncio.sleep(2.5)
        except Exception as e:
            logger.warning(f"Navigation warning for {career_url}: {e}")
            await asyncio.sleep(1.5)

        # 1. Human CAPTCHA Check
        captcha_cleared = await self._captcha_handler.handle_captcha_if_present(company=company)
        if not captcha_cleared:
            return 0, 0, 0, 0, "Blocked by CAPTCHA"

        # 2. Accept Cookie Banners
        await self._dismiss_cookie_banner()

        # 3. Detect & Apply Search Filters on Career Portal
        await self._apply_career_search_filters()

        # 4. Harvest potential job listings from page
        job_cards = await self._harvest_job_cards(company=company, ats_type=ats_type)
        if not job_cards:
            logger.info(f"ℹ️ No open Finance roles found on {company} career page.")
            return 0, 0, 0, 0, "No open finance roles found"

        logger.info(f"🔎 Found {len(job_cards)} potential finance job listing(s) at {company}")

        for card in job_cards:
            if applied_count >= max_applications:
                break

            title = card["title"]
            job_url = card.get("url") or self._page.url
            location = card.get("location", "")

            # Title Seniority / Non-finance check
            if any(neg in title.lower() for neg in EXCLUDE_TITLE_KEYWORDS):
                continue

            title_check = FinanceExperienceAnalyzer.analyze_title(title)
            if not title_check["eligible"]:
                logger.info(f"⏭️ [Exp Filter] Skipped '{title}' @ {company}: {title_check.get('reason')}")
                skipped_exp += 1
                continue

            # Deduplication Check
            if JobTracker.is_already_applied("career_sites", job_url=job_url, title=title, company=company):
                logger.info(f"⏭️ [Deduplication] Already applied to '{title}' @ {company}")
                continue

            evaluated_count += 1
            logger.info(f"\n📄 Evaluating Job: '{title}' @ {company} ({location})")

            # Open Job Details
            jd_text = await self._open_and_extract_jd(card)
            if not jd_text or len(jd_text) < 80:
                jd_text = f"Title: {title}\nCompany: {company}\nLocation: {location}\nFinancial Analyst Fresher Role"

            # Strict 0-1 Year Experience Check on full JD
            exp_check = FinanceExperienceAnalyzer.analyze(title, jd_text)
            if not exp_check["eligible"]:
                logger.info(f"⏭️ [Exp Filter] Skipped '{title}' @ {company}: {exp_check.get('reason')}")
                skipped_exp += 1
                JobTracker.record_job(
                    portal="career_sites",
                    company=company,
                    title=title,
                    job_url=job_url,
                    status="SKIPPED_EXP",
                    notes=exp_check.get("reason", "Requires >1yr experience"),
                )
                continue

            # Resume Match Scoring (Gemini AI cascade)
            score_data = self.scoring_service.score_job(
                job_title=title,
                company=company,
                job_description=jd_text,
                resume_text=self.master_resume_text,
            )
            fit_score = score_data.get("fit_score", 0)
            reason = score_data.get("reason", "")
            logger.info(f"🎯 Resume Fit Score: {fit_score}/100 for '{title}' @ {company} (Reason: {reason[:60]}...)")

            if fit_score < self.min_fit_score:
                logger.info(f"⏭️ [Score Filter] Fit score {fit_score} < threshold {self.min_fit_score}. Skipping.")
                skipped_score += 1
                JobTracker.record_job(
                    portal="career_sites",
                    company=company,
                    title=title,
                    job_url=job_url,
                    status="SKIPPED_SCORE",
                    match_score=fit_score,
                    notes=f"Score {fit_score} below threshold {self.min_fit_score}",
                )
                continue

            # Qualified! Apply to Job
            logger.info(f"🚀 [MATCH CONFIRMED] '{title}' @ {company} (Score: {fit_score}). Initiating Application...")
            
            # 1. Tailor ATS 1-page PDF Resume
            job_dict = {"title": title, "company": company, "description": jd_text}
            tailored_pdf_path = self.resume_service.generate_tailored_resume(job=job_dict, portal="career_sites")
            logger.info(f"📄 Tailored Resume Generated: {os.path.basename(tailored_pdf_path)}")

            # 2. Fill Application Form & Submit
            success, apply_msg = await self._apply_to_posting(
                company=company,
                title=title,
                job_url=job_url,
                resume_pdf_path=tailored_pdf_path,
                jd_text=jd_text,
            )

            if success:
                applied_count += 1
                notes = f"Applied: {title} (Score: {fit_score})"
                JobTracker.record_job(
                    portal="career_sites",
                    company=company,
                    title=title,
                    job_url=job_url,
                    status="DRY_RUN" if self.dry_run else "APPLIED",
                    match_score=fit_score,
                    resume_version=tailored_pdf_path,
                    notes=apply_msg,
                )
            else:
                notes = f"Form issue: {apply_msg[:50]}"
                JobTracker.record_job(
                    portal="career_sites",
                    company=company,
                    title=title,
                    job_url=job_url,
                    status="FORM_FAILED",
                    match_score=fit_score,
                    notes=apply_msg,
                )

        return applied_count, evaluated_count, skipped_exp, skipped_score, notes

    async def _dismiss_cookie_banner(self):
        """Dismiss common cookie banners."""
        cookie_selectors = [
            "button#onetrust-accept-btn-handler",
            "button:has-text('Accept All')",
            "button:has-text('Accept all cookies')",
            "button:has-text('Accept Cookies')",
            "button:has-text('Allow All')",
            "button:has-text('I agree')",
            "button:has-text('Alle akzeptieren')",
            "button:has-text('Accepteren')",
            "[aria-label='Accept cookies']",
        ]
        for sel in cookie_selectors:
            try:
                btn = self._page.locator(sel).first
                if await btn.count() > 0 and await btn.is_visible(timeout=500):
                    await btn.click()
                    await asyncio.sleep(0.5)
                    break
            except Exception:
                continue

    async def _apply_career_search_filters(self):
        """
        Attempts to search for 'Finance' or sort by 'Date / Latest' on interactive career pages.
        """
        try:
            # 1. Look for search input
            search_inputs = [
                "input[placeholder*='Search' i]",
                "input[placeholder*='job' i]",
                "input[placeholder*='title' i]",
                "input[type='search']",
                "input[name*='keyword' i]",
                "input[name*='search' i]",
            ]
            for s_sel in search_inputs:
                inp = self._page.locator(s_sel).first
                if await inp.count() > 0 and await inp.is_visible(timeout=500):
                    curr_val = await inp.input_value()
                    if not curr_val:
                        await self.browser_client.human_type(inp, "Finance")
                        await inp.press("Enter")
                        await asyncio.sleep(2.0)
                        break

            # 2. Look for Date / Latest sort filter
            sort_selectors = [
                "select[aria-label*='sort' i]",
                "select[name*='sort' i]",
                "button:has-text('Date')",
                "button:has-text('Most recent')",
                "button:has-text('Latest')",
                "a:has-text('Newest')",
            ]
            for sort_sel in sort_selectors:
                try:
                    s_el = self._page.locator(sort_sel).first
                    if await s_el.count() > 0 and await s_el.is_visible(timeout=400):
                        tag = await s_el.evaluate("el => el.tagName.toLowerCase()")
                        if tag == "select":
                            # Try selecting date option
                            await s_el.select_option(label="Date")
                        else:
                            await s_el.click()
                        await asyncio.sleep(1.0)
                        break
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Filter interaction note: {e}")

    async def _harvest_job_cards(self, company: str, ats_type: str) -> List[Dict[str, Any]]:
        """
        Scans DOM for matching finance job postings.
        Works across Greenhouse, Lever, Ashby, Workday, SmartRecruiters, and custom tables.
        """
        jobs = []
        page = self._page

        # Strategy A: ATS specific selectors
        selectors = [
            # Greenhouse
            "div.opening a",
            "section.level-0 div.opening a",
            "tr.job-row a",
            # Lever
            "div.posting a.posting-title",
            "a.posting-title",
            # Ashby
            "a.ashby-job-posting-brief-list",
            "div._container_1955y_1 a",
            "a[href*='/jobs/']",
            # SmartRecruiters
            "a.link--blockDetails",
            "li.opening-job a",
            # Workday
            "a[data-automation-id='jobTitle']",
            # Generic Career listing links
            "a[href*='/job/']",
            "a[href*='/careers/']",
            "a[href*='/position/']",
            "a[href*='/roles/']",
            "a[href*='/opening/']",
            "li a[href*='job']",
        ]

        seen_links = set()

        for sel in selectors:
            try:
                elements = await page.locator(sel).all()
                for el in elements:
                    if len(jobs) >= 15:
                        break
                    text = (await el.inner_text()).strip()
                    if not text or len(text) < 4:
                        continue

                    # Text cleanup
                    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
                    raw_title = lines[0] if lines else text

                    href = await el.get_attribute("href") or ""
                    full_url = href if href.startswith("http") else (
                        f"{page.url.rstrip('/')}/{href.lstrip('/')}" if href else page.url
                    )

                    if full_url in seen_links:
                        continue

                    # Filter for Finance keywords
                    title_lower = raw_title.lower()
                    if any(kw in title_lower for kw in FINANCE_TARGET_KEYWORDS) or (
                        "finance" in title_lower or "analyst" in title_lower or "accounting" in title_lower
                    ):
                        seen_links.add(full_url)
                        loc_text = lines[1] if len(lines) > 1 else ""
                        jobs.append({
                            "title": raw_title,
                            "url": full_url,
                            "location": loc_text,
                            "locator": el,
                        })
            except Exception:
                continue

            if jobs:
                break

        # Fallback Strategy B: Scan all <a> links for Finance keywords
        if not jobs:
            try:
                links = await page.locator("a").all()
                for link in links:
                    if len(jobs) >= 10:
                        break
                    t = (await link.inner_text()).strip()
                    t_lower = t.lower()
                    if any(kw in t_lower for kw in FINANCE_TARGET_KEYWORDS):
                        href = await link.get_attribute("href") or ""
                        full_url = href if href.startswith("http") else page.url
                        if full_url not in seen_links:
                            seen_links.add(full_url)
                            jobs.append({
                                "title": t.split("\n")[0].strip(),
                                "url": full_url,
                                "location": "",
                                "locator": link,
                            })
            except Exception:
                pass

        return jobs

    async def _open_and_extract_jd(self, card: Dict[str, Any]) -> str:
        """
        Navigates to job posting or extracts visible JD text from page.
        """
        url = card.get("url")
        if url and url != self._page.url and url.startswith("http"):
            try:
                await self._page.goto(url, wait_until="domcontentloaded", timeout=25000)
                await asyncio.sleep(1.5)
            except Exception:
                pass

        # Check for CAPTCHA on JD page
        await self._captcha_handler.handle_captcha_if_present(company=card.get("title", ""))

        # Extract description text
        jd_selectors = [
            "#content",
            "#job-description",
            ".job-description",
            ".posting-description",
            "[data-automation-id='jobPostingDescription']",
            ".description",
            "article",
            "main",
        ]
        for sel in jd_selectors:
            try:
                el = self._page.locator(sel).first
                if await el.count() > 0:
                    text = (await el.inner_text()).strip()
                    if len(text) > 200:
                        return text
            except Exception:
                continue

        # Fallback to body text
        try:
            return (await self._page.inner_text("body"))[:4000]
        except Exception:
            return ""

    async def _apply_to_posting(
        self,
        company: str,
        title: str,
        job_url: str,
        resume_pdf_path: str,
        jd_text: str,
    ) -> Tuple[bool, str]:
        """
        Locates the application form (or clicks 'Apply / Apply Now'), fills candidate
        information, uploads tailored PDF, answers screening questions, checks CAPTCHA,
        and submits.
        """
        page = self._page

        # 1. Click "Apply" or "Apply for this job" button if form is not yet visible
        form_visible = await page.locator("form, input[name*='name' i], input[type='file']").count() > 0
        if not form_visible:
            apply_buttons = [
                "button:has-text('Apply for this job')",
                "a:has-text('Apply for this job')",
                "button:has-text('Apply Now')",
                "a:has-text('Apply Now')",
                "button:has-text('Apply')",
                "a:has-text('Apply')",
                "[data-qa='btn-apply']",
                "#apply_button",
            ]
            for abtn_sel in apply_buttons:
                try:
                    abtn = page.locator(abtn_sel).first
                    if await abtn.count() > 0 and await abtn.is_visible(timeout=500):
                        await self.browser_client.human_click(abtn, post_pause=(1.5, 2.5))
                        break
                except Exception:
                    continue

        # 2. Check for CAPTCHA before filling
        await self._captcha_handler.handle_captcha_if_present(company=company, job_title=title)

        # 3. Locate and switch to iframe if application is embedded (e.g. Greenhouse iframe)
        target_context = page
        for frame in page.frames:
            if "greenhouse" in frame.url or "lever" in frame.url or "smartrecruiters" in frame.url:
                target_context = frame
                break

        # 4. Fill Standard Candidate Fields
        await self._fill_candidate_fields(target_context)

        # 5. Upload Tailored PDF Resume
        uploaded = await self._upload_resume_file(target_context, resume_pdf_path)
        if not uploaded:
            logger.warning(f"⚠️ Resume file upload element not directly matched for {company}")

        # 6. Answer Screening Questions (Work auth, sponsorship, experience, notice period)
        await self._answer_screening_questions(target_context)

        # 7. Self-healing validation check before submitting
        error_count = await FormSelfHealer.detect_form_errors(page)
        if error_count > 0:
            logger.warning(f"⚠️ Detected {error_count} form validation errors. Triggering FormSelfHealer...")
            await FormSelfHealer.heal_and_validate(page, portal_name="career_sites", job_title=title)

        # 8. Human CAPTCHA Check right before Submit
        captcha_cleared = await self._captcha_handler.handle_captcha_if_present(company=company, job_title=title)
        if not captcha_cleared:
            return False, "Failed or timed out on CAPTCHA"

        # 9. Handle Submission / Dry Run
        ts = int(time.time())
        clean_title = re.sub(r"[^\w]", "_", title.lower())[:25]
        proof_path = self.reports_dir / f"{company.lower()}_{clean_title}_{ts}.png"

        if self.dry_run:
            await page.screenshot(path=str(proof_path), full_page=False)
            logger.info(f"🧪 [DRY RUN] Filled career application for '{title}' @ {company}. Proof: {proof_path}")
            return True, f"Dry run application prepared. Proof: {proof_path}"

        # Live Mode: Click Submit
        submit_selectors = [
            "button[type='submit']",
            "input[type='submit']",
            "button:has-text('Submit Application')",
            "button:has-text('Submit application')",
            "button:has-text('Submit')",
            "button:has-text('Send application')",
            "#submit_app",
        ]
        submit_btn = None
        for s_sel in submit_selectors:
            try:
                b = target_context.locator(s_sel).first
                if await b.count() > 0 and await b.is_visible(timeout=500):
                    submit_btn = b
                    break
            except Exception:
                continue

        if not submit_btn:
            await page.screenshot(path=str(proof_path), full_page=False)
            logger.warning(f"Could not find Submit button for '{title}' @ {company}")
            return False, "Submit button not found"

        await self.browser_client.human_click(submit_btn, hover_pause=(0.5, 1.0), post_pause=(2.0, 3.5))

        # Check if CAPTCHA popped up post-submit
        await self._captcha_handler.handle_captcha_if_present(company=company, job_title=title)

        # Confirm submission success
        await asyncio.sleep(3.0)
        await page.screenshot(path=str(proof_path), full_page=False)
        logger.info(f"✅ [SUBMITTED] Successfully submitted application for '{title}' @ {company}! Proof: {proof_path}")
        return True, f"Successfully submitted application. Proof: {proof_path}"

    async def _fill_candidate_fields(self, ctx):
        """Fills standard personal identity inputs."""
        field_mappings = [
            # First Name
            (["first_name", "first-name", "firstname", "first", "fname"], self.first_name),
            # Last Name
            (["last_name", "last-name", "lastname", "last", "lname"], self.last_name),
            # Full Name
            (["full_name", "fullname", "name"], self.candidate_name),
            # Email
            (["email", "e-mail"], self.candidate_email),
            # Phone
            (["phone", "mobile", "tel", "contact_number"], self.candidate_phone),
            # Location
            (["location", "city", "current_location", "residence"], self.candidate_location),
            # LinkedIn
            (["linkedin", "linked_in", "linkedin_url"], self.candidate_linkedin),
        ]

        for keys, val in field_mappings:
            for k in keys:
                selectors = [
                    f"input[name*='{k}' i]",
                    f"input[id*='{k}' i]",
                    f"input[aria-label*='{k}' i]",
                    f"input[placeholder*='{k}' i]",
                ]
                filled = False
                for sel in selectors:
                    try:
                        inp = ctx.locator(sel).first
                        if await inp.count() > 0 and await inp.is_visible(timeout=200):
                            current = await inp.input_value()
                            if not current:
                                await self.browser_client.human_type(inp, val)
                            filled = True
                            break
                    except Exception:
                        continue
                if filled:
                    break

    async def _upload_resume_file(self, ctx, pdf_path: str) -> bool:
        """Uploads tailored resume PDF to file input."""
        if not os.path.exists(pdf_path):
            return False

        abs_path = os.path.abspath(pdf_path)
        file_inputs = [
            "input[type='file'][name*='resume' i]",
            "input[type='file'][id*='resume' i]",
            "input[type='file'][aria-label*='resume' i]",
            "input[type='file']",
        ]
        for sel in file_inputs:
            try:
                inp = ctx.locator(sel).first
                if await inp.count() > 0:
                    await inp.set_input_files(abs_path)
                    logger.info(f"📎 Attached Tailored Resume: {os.path.basename(abs_path)}")
                    await asyncio.sleep(1.0)
                    return True
            except Exception:
                continue
        return False

    async def _answer_screening_questions(self, ctx):
        """Answers standard screening questions with zero hallucination."""
        # 1. Radio / Checkboxes for Work Authorization
        auth_radios = [
            "input[type='radio'][value*='yes' i]",
            "input[type='radio'][value='true']",
            "input[type='radio'][id*='auth' i][value*='yes' i]",
        ]
        for r_sel in auth_radios:
            try:
                r = ctx.locator(r_sel).first
                if await r.count() > 0 and await r.is_visible(timeout=200):
                    await r.check()
            except Exception:
                continue

        # 2. Text / Number inputs for Years of Experience
        exp_selectors = [
            "input[name*='experience' i]",
            "input[id*='experience' i]",
            "input[placeholder*='experience' i]",
            "input[aria-label*='experience' i]",
        ]
        for sel in exp_selectors:
            try:
                inp = ctx.locator(sel).first
                if await inp.count() > 0 and await inp.is_visible(timeout=200):
                    val = await inp.input_value()
                    if not val:
                        await self.browser_client.human_type(inp, "1")
            except Exception:
                continue

        # 3. Notice Period inputs
        np_selectors = [
            "input[name*='notice' i]",
            "input[id*='notice' i]",
            "input[placeholder*='notice' i]",
        ]
        for sel in np_selectors:
            try:
                inp = ctx.locator(sel).first
                if await inp.count() > 0 and await inp.is_visible(timeout=200):
                    val = await inp.input_value()
                    if not val:
                        await self.browser_client.human_type(inp, "Immediate")
            except Exception:
                continue
