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

# ── Gmail ─────────────────────────────────────────────────
GMAIL_CLIENT_ID: Optional[str] = os.getenv("GMAIL_CLIENT_ID")
GMAIL_CLIENT_SECRET: Optional[str] = os.getenv("GMAIL_CLIENT_SECRET")
GMAIL_REFRESH_TOKEN: Optional[str] = os.getenv("GMAIL_REFRESH_TOKEN")
GMAIL_APP_PASSWORD: Optional[str] = os.getenv("GMAIL_APP_PASSWORD")
EMAIL_ADDRESS: Optional[str] = os.getenv("EMAIL_ADDRESS")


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
ENABLE_PHASE_1: bool = os.getenv("ENABLE_PHASE_1", "true").lower() in ("true", "1", "yes")
ENABLE_PHASE_2: bool = os.getenv("ENABLE_PHASE_2", "true").lower() in ("true", "1", "yes")
ENABLE_PHASE_3: bool = os.getenv("ENABLE_PHASE_3", "true").lower() in ("true", "1", "yes")

# ── Resume ────────────────────────────────────────────────
MASTER_RESUME_PATH: Path = BASE_DIR / "resumes" / "Kamal_Kumar_Java_AI_Developer_ATS.pdf"
RESUMES_DIR: Path = BASE_DIR / "resumes"
REPORTS_DIR: Path = BASE_DIR / "reports"

# ── Logging ───────────────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

# ── Candidate Profile (for AI scoring context) ────────────
CANDIDATE_NAME: str = os.getenv("CANDIDATE_NAME", "Doddi Kamal Kumar")
CANDIDATE_PHONE: str = os.getenv("CANDIDATE_PHONE", "+91-9398872099")
CANDIDATE_EMAIL: str = os.getenv("CANDIDATE_EMAIL", os.getenv("EMAIL_ADDRESS", "kamalkumar.doddi@gmail.com"))
CANDIDATE_LINKEDIN: str = os.getenv("CANDIDATE_LINKEDIN", "https://linkedin.com/in/kamal-doddi-6422b7279")
CANDIDATE_LOCATION: str = os.getenv("CANDIDATE_LOCATION", "Hyderabad, India")
CANDIDATE_GITHUB: str = os.getenv("CANDIDATE_GITHUB", "https://github.com/kamalds2")
CANDIDATE_EXPERIENCE_YEARS: str = os.getenv("CANDIDATE_EXPERIENCE_YEARS", "0-2 years")
CANDIDATE_TARGET_ROLES: list[str] = [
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
]
CANDIDATE_TARGET_LOCATIONS: list[str] = ["Remote", "India", "Hyderabad", "Bangalore", "Chennai"]
CANDIDATE_SKILLS: list[str] = [
    "Java", "Spring Boot", "Spring Framework", "Microservices",
    "Python", "FastAPI", "REST API",
    "AWS", "Docker", "Kubernetes",
    "SQL", "PostgreSQL", "MySQL",
    "LangChain", "LangGraph", "AI Agents",
    "Git", "CI/CD",
]
