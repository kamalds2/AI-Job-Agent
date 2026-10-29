"""
Intelligent Screening Q&A Service for Job Board & Career Sites Auto-Apply.
Answers modal/form screening questions (Years of Experience, Salary/CTC, Notice Period,
Work Authorization, Sponsorship, Degree, Dropdowns, Radios, Text) using:
  1. Candidate Profile Data & Rule-Based Heuristics (instant, 0-latency)
  2. Gemini Multimodal / AI Generation (fallback for bespoke or nuanced questions)
"""
import asyncio
import logging
import os
import re
from typing import Any, Dict, List, Optional, Union

from app.config import settings
from app.config.candidates import get_active_candidate
from app.utils.gemini_client import get_gemini_client

logger = logging.getLogger(__name__)


class ScreeningQAService:
    """Answers job screening questions accurately based on active candidate profile."""

    def __init__(self):
        self.gemini_client = get_gemini_client()

    def _get_candidate(self):
        try:
            return get_active_candidate()
        except Exception:
            return None

    def _rule_based_answer(
        self,
        question: str,
        input_type: str = "text",
        options: Optional[List[str]] = None,
    ) -> Optional[str]:
        """
        Fast, deterministic rule-based answers for common HR/ATS screening questions.
        """
        q = question.lower().strip()
        cand = self._get_candidate()

        exp_numeric = int(cand.experience_years_numeric) if cand else 1
        exp_numeric_str = str(exp_numeric)
        notice = getattr(cand, "notice_period", "Immediate") if cand else "Immediate"
        current_ctc = getattr(cand, "current_ctc", "0 LPA") if cand else "0 LPA"
        expected_ctc = getattr(cand, "expected_ctc", "8-12 LPA") if cand else "8-12 LPA"

        # 0. CONTACT / CANDIDATE IDENTITY
        if "first name" in q:
            return getattr(cand, "first_name", "Kamal") if cand else "Kamal"
        if "last name" in q:
            return getattr(cand, "last_name", "Doddi") if cand else "Doddi"
        if "full name" in q or ("name" in q and "company" not in q and "recruiter" not in q and "user" not in q):
            return getattr(cand, "name", "Doddi Kamal Kumar") if cand else "Doddi Kamal Kumar"
        if "email" in q:
            return getattr(cand, "email", "kamalkumar.doddi@gmail.com") if cand else "kamalkumar.doddi@gmail.com"
        if any(w in q for w in ["phone", "mobile", "cell", "contact number"]):
            ph = getattr(cand, "phone", "+91-9398872099") if cand else "+91-9398872099"
            if input_type in ("number", "numeric", "tel"):
                return ph.replace("+91-", "").replace("+91", "").replace("-", "").strip()
            return ph
        if any(w in q for w in ["linkedin", "linked in"]):
            return getattr(cand, "linkedin", "") if cand else ""
        if any(w in q for w in ["github", "git hub"]):
            return getattr(cand, "github", "") if cand else ""
        if any(w in q for w in ["city", "current city", "current location"]):
            return getattr(cand, "location", "Hyderabad, India") if cand else "Hyderabad, India"

        # 1. NOTICE PERIOD / JOINING TIME
        if any(w in q for w in ["notice", "how soon", "joining period", "start date", "availability"]):
            if options:
                for opt in options:
                    o_low = opt.lower()
                    if any(k in o_low for k in ["immediate", "0-15", "0 to 15", "15 days", "0 days", "immediately"]):
                        return opt
                return options[0]
            if input_type in ("number", "numeric"):
                return "0"
            return notice

        # 2. VISA SPONSORSHIP (Almost always NO for domestic, YES/NO per question)
        if any(w in q for w in ["require sponsorship", "sponsorship now or in the future", "visa sponsorship", "need sponsorship"]):
            if options:
                for opt in options:
                    if opt.lower() in ("no", "not required", "no sponsorship needed", "false"):
                        return opt
            return "No"

        # 3. WORK AUTHORIZATION / LEGALLY AUTHORIZED
        if any(w in q for w in ["legally authorized", "authorized to work", "eligible to work", "right to work"]):
            if options:
                for opt in options:
                    if opt.lower() in ("yes", "authorized", "true"):
                        return opt
            return "Yes"

        # 4. WILLING TO RELOCATE / COMMUTE / WORK ON-SITE
        if any(w in q for w in ["relocate", "relocation", "commute", "on-site", "hybrid", "in-office", "travel"]):
            if options:
                for opt in options:
                    if opt.lower() in ("yes", "willing", "true"):
                        return opt
            return "Yes"

        # 5. BACKGROUND CHECK / DRUG SCREEN
        if any(w in q for w in ["background check", "drug test", "drug screen", "consent to check"]):
            if options:
                for opt in options:
                    if opt.lower() in ("yes", "agree", "consent", "true"):
                        return opt
            return "Yes"

        # 6. AGE REQUIREMENT (18 or older)
        if any(w in q for w in ["18 years", "at least 18", "age of 18", "legal age"]):
            if options:
                for opt in options:
                    if opt.lower() in ("yes", "true"):
                        return opt
            return "Yes"

        # 7. CURRENT CTC / SALARY
        if "current" in q and any(w in q for w in ["salary", "ctc", "compensation", "package", "earnings"]):
            if any(w in q for w in ["lakh", "lpa", "in lac", "in lacs", "lakhs"]):
                return "0" if "fresher" in current_ctc.lower() else "1.5"
            if any(w in q for w in ["monthly", "per month"]):
                return "0" if "fresher" in current_ctc.lower() else "15000"
            if input_type in ("number", "numeric"):
                return "0"
            return current_ctc

        # 8. EXPECTED CTC / SALARY
        if any(w in q for w in ["expected", "desired", "target"]) and any(w in q for w in ["salary", "ctc", "compensation", "package"]):
            # Extract numeric digits from candidate's expected_ctc
            nums = re.findall(r"\d+", expected_ctc)
            first_num = nums[0] if nums else "8"
            if any(w in q for w in ["lakh", "lpa", "in lac", "in lacs", "lakhs"]):
                return first_num
            if any(w in q for w in ["annual", "yearly", "per annum"]) or input_type in ("number", "numeric"):
                try:
                    return str(int(first_num) * 100000)
                except Exception:
                    return "800000"
            return expected_ctc

        # 9. YEARS OF EXPERIENCE (General or Skill-Specific)
        if any(w in q for w in ["years of experience", "how many years", "total experience", "relevant experience", "yoe"]):
            cand_skills = [s.lower() for s in (cand.skills if cand else [])]
            # Check if asking for specific skill
            matched_skill = next((s for s in cand_skills if s in q), None)
            val = exp_numeric_str if matched_skill else (exp_numeric_str if "total" in q or "overall" in q else exp_numeric_str)

            if options:
                # Match options like "0-1 years", "1-2 years", "1+", etc.
                for opt in options:
                    o_low = opt.lower()
                    if f"{val} year" in o_low or f"0-{val}" in o_low or f"1-{val}" in o_low or f"{val}+" in o_low:
                        return opt
                return options[0]
            return val

        # 10. HIGHEST EDUCATION / DEGREE LEVEL
        if any(w in q for w in ["education", "degree", "qualification"]):
            if options:
                pref_degrees = ["bachelor", "master", "b.tech", "mba", "graduate", "b.e."]
                for pref in pref_degrees:
                    for opt in options:
                        if pref in opt.lower():
                            return opt
                return options[0]
            return "Bachelor's Degree"

        # 11. GENDER / EQUAL OPPORTUNITY / DIVERSITY QUESTIONS
        if any(w in q for w in ["gender", "race", "ethnicity", "veteran", "disability"]):
            if options:
                for opt in options:
                    o_low = opt.lower()
                    if any(k in o_low for k in ["decline", "prefer not to say", "not wish to specify", "prefer not to disclose", "i do not wish"]):
                        return opt
                return options[-1]

        # 12. GENERIC YES/NO
        if options and len(options) == 2 and any(o.lower() in ("yes", "no") for o in options):
            # Default to Yes for positive suitability questions unless asking about convictions/sponsorship
            if any(bad in q for bad in ["convict", "crime", "felony", "sponsorship", "disciplinary", "fired"]):
                return next((o for o in options if o.lower() == "no"), options[0])
            return next((o for o in options if o.lower() == "yes"), options[0])

        return None

    async def resolve_question_with_ai(
        self,
        question_text: str,
        input_type: str = "text",
        options: Optional[List[str]] = None,
        job_title: str = "",
        company: str = "",
    ) -> str:
        """
        Async entry point used by FormSubmitter, IndeedBrowserAgent, and CareerSitesBrowserAgent.
        First tries instant rule-based match; falls back to Gemini LLM if ambiguous.
        """
        if not question_text:
            return options[0] if options else "Yes"

        rule_ans = self._rule_based_answer(question=question_text, input_type=input_type, options=options)
        if rule_ans is not None:
            logger.info(f"💡 [Screening QA - Rule] '{question_text[:60]}' -> '{rule_ans}'")
            return rule_ans

        # Fallback: AI Resolution via Gemini
        return await self._resolve_with_gemini(
            question_text=question_text,
            input_type=input_type,
            options=options,
            job_title=job_title,
            company=company,
        )

    def resolve_question(
        self,
        question_text: str,
        input_type: str = "text",
        options: Optional[List[str]] = None,
        job_title: str = "",
        company: str = "",
    ) -> str:
        """Synchronous wrapper for resolve_question_with_ai."""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Direct rule fallback if already in running loop without await
                rule_ans = self._rule_based_answer(question_text, input_type, options)
                return rule_ans or (options[0] if options else "Yes")
            return loop.run_until_complete(
                self.resolve_question_with_ai(question_text, input_type, options, job_title, company)
            )
        except Exception:
            rule_ans = self._rule_based_answer(question_text, input_type, options)
            return rule_ans or (options[0] if options else "Yes")

    async def _resolve_with_gemini(
        self,
        question_text: str,
        input_type: str,
        options: Optional[List[str]],
        job_title: str,
        company: str,
    ) -> str:
        """Calls Gemini with candidate context to produce an accurate, optimal form response."""
        cand = self._get_candidate()
        cand_context = (
            f"Candidate Name: {cand.name if cand else 'Candidate'}\n"
            f"Experience: {cand.experience_years if cand else '0-2 years'} ({cand.experience_years_numeric if cand else 1.5} yrs)\n"
            f"Target Roles: {', '.join(cand.target_roles[:5]) if cand else 'Software Engineer'}\n"
            f"Skills: {', '.join(cand.skills[:15]) if cand else 'Java, Python, SQL'}\n"
            f"Location: {cand.location if cand else 'Hyderabad, India'}\n"
            f"Notice Period: {getattr(cand, 'notice_period', 'Immediate') if cand else 'Immediate'}\n"
            f"Current CTC: {getattr(cand, 'current_ctc', '0 LPA') if cand else '0 LPA'}\n"
            f"Expected CTC: {getattr(cand, 'expected_ctc', '8-12 LPA') if cand else '8-12 LPA'}\n"
            f"Sponsorship Needed: No (Authorized to work: Yes)\n"
        )

        prompt = (
            f"You are an expert AI Job Application Assistant.\n"
            f"Candidate Context:\n{cand_context}\n"
            f"Job Application Context: '{job_title}' at '{company}'\n"
            f"Form Question: '{question_text}'\n"
            f"Input Type: {input_type}\n"
        )
        if options:
            prompt += f"Allowed Options (choose ONLY one exact string from this list): {options}\n"
        prompt += (
            "Instructions:\n"
            "- Return ONLY the final answer value to type or select into the form input.\n"
            "- Do NOT add quotes, markdown, explanations, or prefixes.\n"
            "- For numeric inputs, output only digits (e.g. 1 or 2 or 0).\n"
            "- If options are given, your response MUST exactly match one of the allowed options.\n"
        )

        try:
            # Run in thread executor to not block async loop
            loop = asyncio.get_event_loop()
            res = await loop.run_in_executor(
                None,
                lambda: self.gemini_client.generate_content(prompt=prompt, temperature=0.1, max_output_tokens=60),
            )
            if res and res.strip():
                clean_ans = res.strip().strip('"').strip("'")
                if options:
                    # Match clean_ans against closest option
                    for opt in options:
                        if opt.lower() == clean_ans.lower():
                            return opt
                        if clean_ans.lower() in opt.lower():
                            return opt
                    return options[0]
                logger.info(f"🤖 [Screening QA - AI] '{question_text[:60]}' -> '{clean_ans}'")
                return clean_ans
        except Exception as e:
            logger.debug(f"Gemini QA fallback notice: {e}")

        # Safe fallback
        if options:
            return options[0]
        if input_type in ("number", "numeric"):
            return "1"
        return "Yes"

