import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
ENV_FILE = BASE_DIR / ".env"

load_dotenv(ENV_FILE)

# ── Database ──────────────────────────────────────────────
DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///job_agent.db")

# ── LLM ──────────────────────────────────────────────────
GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY")
GEMINI_API_KEYS_RAW: str = os.getenv("GEMINI_API_KEYS", "")
GEMINI_BACKUP_KEY: Optional[str] = os.getenv("GEMINI_BACKUP_KEY")
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
ANTHROPIC_API_KEY: Optional[str] = os.getenv("ANTHROPIC_API_KEY")
OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY")
CLAUDE_MODEL: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-5")
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini").lower()  # gemini | claude | openai | auto

# ── Job Board Credentials ─────────────────────────────────
JOB_BOARD_EMAIL: str = os.getenv("JOB_BOARD_EMAIL", "kamalkumar.doddi@gmail.com")
JOB_BOARD_PASSWORD: str = os.getenv("JOB_BOARD_PASSWORD", "Dk@052001")

# ── Agent Config ──────────────────────────────────────────
MATCH_SCORE_THRESHOLD: int = int(os.getenv("MATCH_SCORE_THRESHOLD", "65"))
MAX_APPLICATIONS_PER_RUN: int = int(os.getenv("MAX_APPLICATIONS_PER_RUN", "10"))
SCHEDULER_INTERVAL_HOURS: int = int(os.getenv("SCHEDULER_INTERVAL_HOURS", "6"))
DRY_RUN: bool = os.getenv("DRY_RUN", "false").lower() == "true"
MOCK_SCORING: bool = os.getenv("MOCK_SCORING", "false").lower() == "true"

# ── 3-Phase Pipeline Execution Toggles ────────────────────
# Set any phase to False to pause it, while letting other phases continue:
# Phase 1: LinkedIn Recruiter Feed & HR Cold Outreach
# Phase 2: Multi-Board Browser Auto-Apply (LinkedIn, YC, Hirist, Cutshort)
# Phase 3: Global Career Sites (Excel) & Aggregator Connected Jobs Browser Auto-Apply
ENABLE_PHASE_1: bool = os.getenv("ENABLE_PHASE_1", "false").lower() in ("true", "1", "yes")
ENABLE_PHASE_2: bool = os.getenv("ENABLE_PHASE_2", "false").lower() in ("true", "1", "yes")
ENABLE_PHASE_3: bool = os.getenv("ENABLE_PHASE_3", "true").lower() in ("true", "1", "yes")

# ── Resume & Output Paths ─────────────────────────────────
RESUMES_DIR: Path = BASE_DIR / "resumes"
REPORTS_DIR: Path = BASE_DIR / "reports"

# ── Logging ───────────────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

# ── Multi-Candidate Profile Integration ───────────────────
from app.config.candidates import (
    CandidateProfile,
    get_active_candidate,
    get_candidate_profile,
    list_candidate_ids,
    list_candidates,
    set_active_candidate,
)

# Resolve default active candidate profile
_active_profile: CandidateProfile = get_active_candidate()

# Active Candidate Credentials & Profile
CANDIDATE_NAME: str = os.getenv("CANDIDATE_NAME", _active_profile.name)
CANDIDATE_PHONE: str = os.getenv("CANDIDATE_PHONE", _active_profile.phone)
CANDIDATE_EMAIL: str = os.getenv("CANDIDATE_EMAIL", os.getenv("EMAIL_ADDRESS", _active_profile.email))
EMAIL_ADDRESS: Optional[str] = CANDIDATE_EMAIL
GMAIL_APP_PASSWORD: Optional[str] = os.getenv("GMAIL_APP_PASSWORD", _active_profile.gmail_app_password)
CANDIDATE_LINKEDIN: str = os.getenv("CANDIDATE_LINKEDIN", _active_profile.linkedin)
CANDIDATE_LOCATION: str = os.getenv("CANDIDATE_LOCATION", _active_profile.location)
CANDIDATE_GITHUB: str = os.getenv("CANDIDATE_GITHUB", _active_profile.github)
CANDIDATE_EXPERIENCE_YEARS: str = os.getenv("CANDIDATE_EXPERIENCE_YEARS", _active_profile.experience_years)
CANDIDATE_TARGET_ROLES: list[str] = _active_profile.target_roles
CANDIDATE_TARGET_LOCATIONS: list[str] = _active_profile.target_locations
CANDIDATE_SKILLS: list[str] = _active_profile.skills
MASTER_RESUME_PATH: Path = _active_profile.absolute_resume_path
BROWSER_TYPE: str = os.getenv("BROWSER_TYPE", _active_profile.browser_name)
BROWSER_EXECUTABLE_PATH: str = os.getenv("BROWSER_EXECUTABLE_PATH", _active_profile.browser_executable_path)
BROWSER_USER_DATA_DIR: str = os.getenv("BROWSER_USER_DATA_DIR", _active_profile.browser_user_data_dir)
