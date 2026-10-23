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
    def absolute_resume_path(self) -> Path:
        path = Path(self.master_resume_path)
        if not path.is_absolute():
            path = BASE_DIR / path
        return path

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "first_name": self.first_name,
            "last_name": self.last_name,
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
    master_resume_path="resumes/Kamal_Kumar_Java_AI_Developer_ATS.pdf",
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

_CANDIDATE_REGISTRY: Dict[str, CandidateProfile] = {
    "kamal": DEFAULT_KAMAL,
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

    logger.info(
        f"🎯 Active candidate switched to: [{profile.id.upper()}] {profile.name} "
        f"({profile.experience_years}) | Resume: {profile.master_resume_path}"
    )
    return profile
