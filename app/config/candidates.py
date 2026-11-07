"""
Multi-Candidate Profile Management System.

Supports managing and switching between multiple candidate profiles dynamically.
Each candidate has their own:
  - Personal Details (Name, Phone, Email, Location, LinkedIn, GitHub)
  - Dedicated Google App Password (for email alerts, cold emails, HR outreach)
  - Target Roles & Core Skills
  - Experience level & numeric range
  - Master ATS Resume PDF
  - Salary expectations (Current & Expected CTC) and Notice Period

Candidates can be defined directly in `candidates.json` at the project root or via code.
"""
from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
CANDIDATES_JSON_PATH = BASE_DIR / "candidates.json"


@dataclass
class CandidateProfile:
    id: str
    name: str
    first_name: str = ""
    last_name: str = ""
    phone: str = ""
    email: str = ""
    gmail_app_password: str = ""
    linkedin: str = ""
    github: str = ""
    location: str = "Hyderabad, India"
    target_locations: List[str] = field(default_factory=lambda: ["Remote", "India", "Hyderabad", "Bangalore", "Chennai"])
    experience_years: str = "0-2 years"
    experience_years_numeric: float = 1.5
    current_ctc: str = "Fresher / 0 LPA"
    expected_ctc: str = "8-12 LPA"
    notice_period: str = "Immediate"
    master_resume_path: str = "resumes/Kamal_Kumar_Java_AI_Developer_ATS.pdf"
    browser: str = "chrome"  # "chrome" | "edge"
    target_roles: List[str] = field(default_factory=list)
    skills: List[str] = field(default_factory=list)

    def __post_init__(self):
        # Auto-compute first and last name if not provided
        if not self.first_name and self.name:
            parts = self.name.strip().split()
            if len(parts) == 1:
                self.first_name = parts[0]
                self.last_name = ""
            elif len(parts) >= 2:
                # If name is "Doddi Kamal Kumar", first_name can be "Kamal" if "Kamal" is middle, or parts[-2] / parts[0]
                # Default convention: if "Doddi Kamal Kumar", parts[1] is preferred given first_name="Kamal", last_name="Doddi"
                if "doddi" in parts[0].lower() and len(parts) > 1:
                    self.first_name = parts[1]
                    self.last_name = parts[0]
                else:
                    self.first_name = parts[0]
                    self.last_name = " ".join(parts[1:])

    @property
    def candidate_resume_dir(self) -> Path:
        """Dedicated folder for candidate's resume files."""
        # Check resumes/<candidate_id> or resumes/<name_with_underscores>
        dir1 = BASE_DIR / "resumes" / self.id
        if dir1.exists() and dir1.is_dir():
            return dir1
        sanitized_name = self.name.replace(" ", "_")
        dir2 = BASE_DIR / "resumes" / sanitized_name
        if dir2.exists() and dir2.is_dir():
            return dir2
        # Auto-create resumes/<candidate_id> if it doesn't exist yet
        dir1.mkdir(parents=True, exist_ok=True)
        return dir1

    @property
    def absolute_resume_path(self) -> Path:
        path = Path(self.master_resume_path)
        if not path.is_absolute():
            path = BASE_DIR / path

        # 1. If path is an existing file, use it
        if path.is_file():
            return path

        # 2. If path is a directory, look for any PDF inside
        if path.is_dir():
            pdfs = sorted(path.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
            if pdfs:
                return pdfs[0]

        # 3. Check candidate's dedicated resume folder resumes/<id>/ or resumes/<name>/
        cand_dir = self.candidate_resume_dir
        pdfs = sorted(cand_dir.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
        if pdfs:
            return pdfs[0]

        return path

    @property
    def browser_name(self) -> str:
        b = (self.browser or "chrome").lower().strip()
        if "edge" in b or "msedge" in b:
            return "edge"
        return "chrome"

    @property
    def browser_cdp_port(self) -> int:
        """Port for Chrome DevTools Protocol (CDP). 9223 for Edge, 9222 for Chrome."""
        return 9223 if self.browser_name == "edge" else 9222

    @property
    def browser_executable_path(self) -> str:
        """Resolve path to Chrome or Edge executable on Windows."""
        if self.browser_name == "edge":
            edge_candidates = [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
            ]
            return next((p for p in edge_candidates if os.path.exists(p)), edge_candidates[0])
        else:
            chrome_candidates = [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
            ]
            return next((p for p in chrome_candidates if os.path.exists(p)), chrome_candidates[0])

    @property
    def browser_user_data_dir(self) -> str:
        """Dedicated user data dir for session persistence."""
        if self.browser_name == "edge":
            return os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\User Data\AgentProfile")
        return os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data\AgentProfile")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "browser": self.browser_name,
            "phone": self.phone,
            "email": self.email,
            "gmail_app_password": self.gmail_app_password,
            "linkedin": self.linkedin,
            "github": self.github,
            "location": self.location,
            "target_locations": self.target_locations,
            "experience_years": self.experience_years,
            "experience_years_numeric": self.experience_years_numeric,
            "current_ctc": self.current_ctc,
            "expected_ctc": self.expected_ctc,
            "notice_period": self.notice_period,
            "master_resume_path": self.master_resume_path,
            "target_roles": self.target_roles,
            "skills": self.skills,
        }


# ── Built-in Default Profiles ─────────────────────────────────────────────
DEFAULT_KAMAL = CandidateProfile(
    id="kamal",
    name="Doddi Kamal Kumar",
    first_name="Kamal",
    last_name="Doddi",
    phone="+91-9398872099",
    email="kamalkumar.doddi@gmail.com",
    gmail_app_password=os.getenv("GMAIL_APP_PASSWORD", "zmegvkwckuontetj"),
    linkedin="https://linkedin.com/in/kamal-doddi-6422b7279",
    github="https://github.com/kamalds2",
    location="Hyderabad, India",
    target_locations=["Remote", "India", "Hyderabad", "Bangalore", "Chennai"],
    experience_years="0-2 years",
    experience_years_numeric=1.5,
    current_ctc="Fresher / 0 LPA",
    expected_ctc="8-12 LPA",
    notice_period="Immediate",
    master_resume_path="resumes/kamal/Kamal_Kumar_Java_AI_Developer_ATS.pdf",
    browser="chrome",
    target_roles=[
        "Junior Java Developer",
        "Associate Software Engineer",
        "Java Developer",
        "Backend Developer",
        "Junior Backend Developer",
        "Spring Boot Developer",
        "Software Engineer (0-2 years)",
        "Entry Level Software Engineer",
        "Full Stack Developer",
        "AI Engineer",
        "Python Developer",
        "API Developer",
    ],
    skills=[
        "Java",
        "Spring Boot",
        "Spring Framework",
        "Microservices",
        "Python",
        "FastAPI",
        "REST API",
        "AWS",
        "Docker",
        "Kubernetes",
        "SQL",
        "PostgreSQL",
        "MySQL",
        "LangChain",
        "LangGraph",
        "AI Agents",
        "Git",
        "CI/CD",
    ],
)

DEFAULT_SRINIVAS = CandidateProfile(
    id="srinivas",
    name="Meesala Srinivas Rao",
    first_name="Srinivas",
    last_name="Meesala",
    phone="+91-9398646162",
    email="srinivasrao6162@gmail.com",
    gmail_app_password="sxibsuygjxebjbrm",
    linkedin="https://linkedin.com/in/meesala-srinivas-rao",
    github="",
    location="Hyderabad, Telangana",
    target_locations=["Hyderabad", "Bangalore", "Mumbai", "Pune", "Chennai", "Delhi NCR", "India", "Remote"],
    experience_years="0-1 years (MBA Finance Fresher)",
    experience_years_numeric=1.0,
    current_ctc="Fresher",
    expected_ctc="6-10 LPA",
    notice_period="Immediate",
    master_resume_path="resumes/srinivas/resume.pdf",
    browser="edge",
    target_roles=[
        "Financial Analyst",
        "Investment Banking Analyst",
        "Equity Research Analyst",
        "Credit Analyst",
        "Credit Analyst (Banking)",
        "Wealth Management / Portfolio Analyst",
        "Portfolio Analyst",
        "Financial Research Associate",
        "Investment Analyst",
        "Credit Risk Analyst",
        "Corporate Finance Analyst",
        "FP&A Associate",
        "Treasury Analyst",
        "Commercial Banking Analyst",
        "Junior Valuation Analyst",
        "Financial Data Analyst",
        "Accounts & Finance Associate",
    ],
    skills=[
        "Financial Analysis",
        "Ratio Analysis",
        "Investment Analysis",
        "Portfolio Management",
        "Corporate Accounting",
        "Financial Modeling",
        "Equity Research",
        "Credit Analysis",
        "Risk Assessment",
        "Valuation",
        "Financial Statement Analysis",
        "P&L and Balance Sheet Evaluation",
        "Cash Flow Analysis",
        "Capital Budgeting",
        "Working Capital Management",
        "Financial Reporting",
        "MS Excel",
        "MS Word",
    ],
)

_CANDIDATE_REGISTRY: Dict[str, CandidateProfile] = {
    "kamal": DEFAULT_KAMAL,
    "srinivas": DEFAULT_SRINIVAS,
}
_ACTIVE_CANDIDATE_ID: str = "kamal"


def load_candidate_profiles() -> Dict[str, CandidateProfile]:
    """Load candidates from candidates.json, falling back to defaults."""
    global _CANDIDATE_REGISTRY, _ACTIVE_CANDIDATE_ID

    if CANDIDATES_JSON_PATH.exists():
        try:
            with open(CANDIDATES_JSON_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)

            candidates_data = data.get("candidates", {})
            loaded: Dict[str, CandidateProfile] = {}

            for cid, cdict in candidates_data.items():
                cdict["id"] = cid
                # Prefer .env password if candidate matches current email in .env
                if cid == "kamal" and os.getenv("GMAIL_APP_PASSWORD"):
                    cdict["gmail_app_password"] = os.getenv("GMAIL_APP_PASSWORD")

                profile = CandidateProfile(**cdict)
                loaded[cid] = profile

            if loaded:
                _CANDIDATE_REGISTRY = loaded
                if "active_candidate" in data and data["active_candidate"] in loaded:
                    _ACTIVE_CANDIDATE_ID = data["active_candidate"]
                logger.debug(f"Loaded {len(_CANDIDATE_REGISTRY)} candidate profile(s) from candidates.json")
        except Exception as e:
            logger.warning(f"Could not parse candidates.json ({e}) — using default profiles")

    if "kamal" not in _CANDIDATE_REGISTRY:
        _CANDIDATE_REGISTRY["kamal"] = DEFAULT_KAMAL
    if "srinivas" not in _CANDIDATE_REGISTRY:
        _CANDIDATE_REGISTRY["srinivas"] = DEFAULT_SRINIVAS

    return _CANDIDATE_REGISTRY


def list_candidates() -> List[CandidateProfile]:
    """Return all available candidate profiles."""
    load_candidate_profiles()
    return list(_CANDIDATE_REGISTRY.values())


def list_candidate_ids() -> List[str]:
    """Return all available candidate IDs."""
    load_candidate_profiles()
    return list(_CANDIDATE_REGISTRY.keys())


def get_candidate_profile(candidate_id: Optional[str] = None) -> CandidateProfile:
    """Retrieve candidate profile by ID or active candidate."""
    load_candidate_profiles()
    target_id = (candidate_id or _ACTIVE_CANDIDATE_ID or "kamal").lower().strip()
    if target_id not in _CANDIDATE_REGISTRY:
        # Check by name substring
        for cid, profile in _CANDIDATE_REGISTRY.items():
            if target_id in cid or target_id in profile.name.lower():
                return profile
        raise KeyError(
            f"Candidate '{candidate_id}' not found. Available candidates: {list(_CANDIDATE_REGISTRY.keys())}"
        )
    return _CANDIDATE_REGISTRY[target_id]


def get_active_candidate() -> CandidateProfile:
    """Return the currently active candidate profile."""
    return get_candidate_profile(_ACTIVE_CANDIDATE_ID)


def set_active_candidate(candidate_id_or_profile: Union[str, CandidateProfile]) -> CandidateProfile:
    """
    Switch active candidate dynamically and sync with app.config.settings and os.environ.
    """
    global _ACTIVE_CANDIDATE_ID

    load_candidate_profiles()

    if isinstance(candidate_id_or_profile, CandidateProfile):
        profile = candidate_id_or_profile
        _CANDIDATE_REGISTRY[profile.id] = profile
        _ACTIVE_CANDIDATE_ID = profile.id
    else:
        profile = get_candidate_profile(candidate_id_or_profile)
        _ACTIVE_CANDIDATE_ID = profile.id

    # Sync to os.environ
    os.environ["CANDIDATE_NAME"] = profile.name
    os.environ["CANDIDATE_PHONE"] = profile.phone
    os.environ["CANDIDATE_EMAIL"] = profile.email
    os.environ["EMAIL_ADDRESS"] = profile.email
    if profile.gmail_app_password:
        os.environ["GMAIL_APP_PASSWORD"] = profile.gmail_app_password
    os.environ["CANDIDATE_LINKEDIN"] = profile.linkedin
    os.environ["CANDIDATE_GITHUB"] = profile.github
    os.environ["CANDIDATE_LOCATION"] = profile.location
    os.environ["CANDIDATE_EXPERIENCE_YEARS"] = profile.experience_years
    os.environ["BROWSER_TYPE"] = profile.browser_name
    os.environ["BROWSER_EXECUTABLE_PATH"] = profile.browser_executable_path
    os.environ["BROWSER_USER_DATA_DIR"] = profile.browser_user_data_dir

    # Dynamically sync to app.config.settings
    if "app.config.settings" in sys.modules:
        settings = sys.modules["app.config.settings"]
        settings.CANDIDATE_NAME = profile.name
        settings.CANDIDATE_PHONE = profile.phone
        settings.CANDIDATE_EMAIL = profile.email
        settings.EMAIL_ADDRESS = profile.email
        if profile.gmail_app_password:
            settings.GMAIL_APP_PASSWORD = profile.gmail_app_password
        settings.CANDIDATE_LINKEDIN = profile.linkedin
        settings.CANDIDATE_GITHUB = profile.github
        settings.CANDIDATE_LOCATION = profile.location
        settings.CANDIDATE_TARGET_LOCATIONS = profile.target_locations
        settings.CANDIDATE_EXPERIENCE_YEARS = profile.experience_years
        settings.CANDIDATE_TARGET_ROLES = profile.target_roles
        settings.CANDIDATE_SKILLS = profile.skills
        settings.MASTER_RESUME_PATH = profile.absolute_resume_path
        settings.BROWSER_TYPE = profile.browser_name
        settings.BROWSER_EXECUTABLE_PATH = profile.browser_executable_path
        settings.BROWSER_USER_DATA_DIR = profile.browser_user_data_dir

    # Persist active candidate to candidates.json if exists
    if CANDIDATES_JSON_PATH.exists():
        try:
            with open(CANDIDATES_JSON_PATH, "r", encoding="utf-8") as f:
                cdata = json.load(f)
            cdata["active_candidate"] = profile.id
            with open(CANDIDATES_JSON_PATH, "w", encoding="utf-8") as f:
                json.dump(cdata, f, indent=2)
        except Exception as e:
            logger.debug(f"Could not persist active_candidate to candidates.json: {e}")

    logger.info(
        f"🎯 Active candidate switched to: [{profile.id.upper()}] {profile.name} "
        f"({profile.experience_years}) | Browser: {profile.browser_name.upper()} | Resume: {profile.master_resume_path}"
    )
    return profile
