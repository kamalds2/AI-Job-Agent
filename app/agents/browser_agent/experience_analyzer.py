"""
Dynamic Candidate-Aware Experience Analyzer for Job Board & Portal Agents.
Enforces experience brackets dynamically based on the active candidate profile:
  - Tech / Engineering (Kamal): 0-2 years (accepts freshers, 0-2, 1-2, 2, 2+ years; rejects >= 3 yrs & Senior/Lead/Architect)
  - Finance (Srinivas): 0-1 years / MBA Fresher (accepts freshers, 0-1, 1-2, associates, analysts; rejects >= 3 yrs & Senior/VP)
"""
import os
import re
from typing import Dict, Optional

from app.config import settings
from app.config.candidates import get_active_candidate


class ExperienceAnalyzer:
    """Universal Candidate-Aware Experience Analyzer."""

    STRICT_SENIOR_TITLE_KEYWORDS = [
        r"\bsenior\b", r"\bsr\.?\b", r"\blead\b", r"\bprincipal\b",
        r"\bdirector\b", r"\bvp\b", r"\bvice\s+president\b",
        r"\bhead\s+of\b", r"\bchief\b", r"\bcxo\b", r"\bcfo\b", r"\bcto\b",
        r"\bavp\b", r"\bdgm\b", r"\bgm\b", r"\barchitect\b", r"\bstaff\b",
        r"\bmanager\b", r"\bgeneral\s*manager\b"
    ]

    EXPLICIT_FRESHER_SIGNALS = [
        r"\b0\s*(?:to|-|–|—)\s*1\s*(?:years?|yrs?)\b",
        r"\b0\s*(?:to|-|–|—)\s*2\s*(?:years?|yrs?)\b",
        r"\b0\s*\+\s*(?:years?|yrs?)\b",
        r"\b1\s*(?:year|yr)\b",
        r"\b2\s*(?:years?|yrs?)\b",
        r"\b2\s*\+\s*(?:years?|yrs?)\b",
        r"\bfreshers?\b",
        r"\bintern(?:ship)?\b",
        r"\bentry\s*level\b",
        r"\bjunior\b",
        r"\btrainee\b",
        r"\bgraduate\b",
        r"\bassociate\b",
        r"\bmba\s*fresher\b",
        r"\bfresher\s*mba\b",
        r"\bno\s*experience\s*(?:required|needed)\b",
        r"\bearly\s*career\b",
    ]

    @classmethod
    def _get_max_exp_allowed(cls) -> float:
        """Resolve maximum experience threshold from candidate profile."""
        try:
            cand = get_active_candidate()
            if cand:
                # If candidate allows 0-2 years, max threshold before hard rejection is >= 3 years
                return 2.5 if cand.experience_years_numeric >= 1.5 else 1.5
        except Exception:
            pass
        exp_str = getattr(settings, "CANDIDATE_EXPERIENCE_YEARS", "0-2 years").lower()
        if "2" in exp_str:
            return 2.5
        return 1.5

    @classmethod
    def analyze_title(cls, job_title: str) -> Dict:
        title_lower = (job_title or "").lower()

        # If title explicitly indicates fresher/junior/trainee/intern/associate, it is ELIGIBLE!
        for f_pat in [r"\btrainee\b", r"\bintern\b", r"\binternship\b", r"\bfresher\b", r"\bjunior\b", r"\bassociate\b", r"\bentry\s*level\b", r"\b0\s*-\s*1\b", r"\b0\s*-\s*2\b"]:
            if re.search(f_pat, title_lower):
                return {"eligible": True, "reason": "Title explicitly indicates Fresher / Junior / Associate level", "exp_years": 1.0}

        # Check for strict senior title keywords (e.g. Senior Analyst, VP, Lead, Director, Architect)
        for pat in cls.STRICT_SENIOR_TITLE_KEYWORDS:
            m = re.search(pat, title_lower)
            if m:
                # Allow if associate or junior is also in title (e.g. "Associate Project Manager" or "Junior Architect")
                if not any(f in title_lower for f in ["associate", "junior", "trainee", "intern", "entry"]):
                    return {
                        "eligible": False,
                        "reason": f"Job Title contains senior keyword '{m.group(0)}'",
                        "exp_years": 0.0,
                    }

        # Check for explicit >= 3+ years in title (e.g. "Software Engineer (3+ years)")
        m_num = re.search(r"\b([3-9]|\d{2,})\s*\+\s*(?:years?|yrs?)\b", title_lower)
        if m_num:
            return {
                "eligible": False,
                "reason": f"Title requires '{m_num.group(0)}' experience",
                "exp_years": 0.0,
            }

        max_exp = cls._get_max_exp_allowed()
        return {"eligible": True, "reason": f"Title eligible ({max_exp} yrs bracket)", "exp_years": 1.5}

    @classmethod
    def analyze(cls, job_title: str, job_description: str) -> Dict:
        # 1. Check title first
        title_res = cls.analyze_title(job_title)
        if not title_res["eligible"]:
            return title_res

        desc_lower = (job_description or "").lower()

        # 2. Check if JD has explicit Fresher / Early Career indicators
        for f_pat in cls.EXPLICIT_FRESHER_SIGNALS:
            if re.search(f_pat, desc_lower):
                return {
                    "eligible": True,
                    "reason": f"Job matches early-career criteria (found '{f_pat}')",
                    "exp_years": 1.5,
                }

        # 3. Check for hard senior requirement (>= 3 years)
        max_exp = cls._get_max_exp_allowed()
        min_reject_num = 3 if max_exp >= 2.0 else 2

        # Check for explicit requirement of >= min_reject_num years
        senior_exp_patterns = [
            rf"\b(?:minimum|min|at\s+least|requires?|required|requiring)\s+(?:of\s+)?([{min_reject_num}-9]|\d{{2,}})\s*(?:\+|(?:to|-|–|—)\s*\d+)?\s*(?:years?|yrs?|yr)\s+(?:of\s+)?(?:relevant\s+|work\s+|professional\s+|industry\s+)?(?:experience|exp)\b",
            rf"\b(?:experience|exp)\s*(?:required)?\s*[:\-–]\s*([{min_reject_num}-9]|\d{{2,}})\s*(?:\+|(?:to|-|–|—)\s*\d+)?\s*(?:years?|yrs?|yr)\b",
            rf"\b([{min_reject_num}-9]|\d{{2,}})\s*\+\s*(?:years?|yrs?|yr)\s+(?:of\s+)?(?:relevant\s+|work\s+|corporate\s+)?(?:experience|exp)\b",
            rf"\b([{min_reject_num}-9]|\d{{2,}})\s*(?:to|-|–|—)\s*\d+\s*(?:years?|yrs?|yr)\s+(?:of\s+)?(?:relevant\s+|work\s+|corporate\s+)?(?:experience|exp)\b",
        ]

        for req_pat in senior_exp_patterns:
            m = re.search(req_pat, desc_lower)
            if m:
                matched_str = m.group(0)
                # If also has fresher signals, do not discard
                if not any(re.search(f, matched_str) for f in cls.EXPLICIT_FRESHER_SIGNALS):
                    return {
                        "eligible": False,
                        "reason": f"Job requires '{matched_str}' (Exceeds {max_exp} yrs bracket)",
                        "exp_years": 0.0,
                    }

        return {"eligible": True, "reason": f"Eligible for {max_exp} yrs candidate bracket", "exp_years": 1.5}


# Backward compatibility alias
FinanceExperienceAnalyzer = ExperienceAnalyzer
