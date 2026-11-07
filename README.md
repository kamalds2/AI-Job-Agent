# 🤖 AI Job Agent (Resume Tailoring & Application Workflow Automation)

> **Intelligent AI-powered career assistant and application workflow automation platform** — designed to streamline the modern job search through precision candidate-job matching, automated ATS-compliant PDF resume tailoring with **Google Gemini**, verified recruiter outreach, and browser-assisted application workflow automation on live Chrome via CDP.

---

## ⚖️ Platform Compliance, Ethical Use & Terms of Service

> [!IMPORTANT]
> **Personal Workflow Tooling & Educational Automation Only**
> - **Workflow Automation, Not a Client Service**: This repository is developed and maintained strictly as an open-source personal productivity tool, candidate-job matching engine, and application workflow assistant. It is **never** offered, licensed, or sold as a commercial "LinkedIn auto-apply service" for clients or third parties.
> - **Platform Terms of Service Compliance**: Automating interactions on platforms such as LinkedIn is subject to their respective Terms of Service and User Agreements (such as LinkedIn User Agreement Section 8.2). All automation workflows provided here are intended for personal developer experimentation, local workflow assistance, and research. Users are solely responsible for adhering to platform guidelines, respecting rate limits, and maintaining personal oversight (human-in-the-loop) during application submissions.
> - **Quality Over Spam**: The core mission of this project is **deep resume customization and authentic relevance** — ensuring every application submitted is genuinely tailored to the job description, rather than blasting generic, high-volume spam.

---

## 📋 Table of Contents
- [Compliance & Ethical Use](#️-platform-compliance-ethical-use--terms-of-service)
- [Architecture Overview](#-architecture-overview)
- [3-Phase Pipeline Architecture](#-3-phase-pipeline-architecture)
  - [Phase 1: Recruiter Opportunity Discovery & Outreach Workflow](#phase-1-recruiter-opportunity-discovery--outreach-workflow)
  - [Phase 2: Multi-Board Application Workflow Automation](#phase-2-multi-board-application-workflow-automation)
  - [Phase 3: Global Career Sites & Connector Ingestion](#phase-3-global-career-sites--connector-ingestion)
- [Multi-Candidate Profile Architecture](#-multi-candidate-profile-architecture)
- [Browser Workflow Engine (CDP Port 9222)](#-browser-workflow-engine-cdp-port-9222)
- [AI Engine & 429 Rate Limit Resilience](#-ai-engine--429-rate-limit-resilience)
- [Quick Start & Setup](#-quick-start--setup)
- [CLI Command-Line Interface](#-cli-command-line-interface)
- [Configuration Reference](#-configuration-reference)
- [Deduplication & Excel Reporting](#-deduplication--excel-reporting)

---

## 🏗️ Architecture Overview

```
                        APScheduler / Manual CLI Trigger
                                      ↓
      ┌───────────────────────────────────────────────────────────────┐
      │               Multi-Candidate Profile Switcher                │
      │         (--candidate kamal / srinivas / --candidates ...)     │
      └───────────────────────────────┬───────────────────────────────┘
                                      │
            ┌─────────────────────────┼─────────────────────────┐
            ↓                         ↓                         ↓
 ┌──────────────────────┐  ┌──────────────────────┐  ┌──────────────────────┐
 │       PHASE 1        │  │       PHASE 2        │  │       PHASE 3        │
 │ Recruiter Discovery  │  │ Multi-Board Workflow │  │ Global Career Sites  │
 │ & Resume Outreach    │  │ Automation (CDP 9222)│  │ & Connectors (Excel) │
 └──────────┬───────────┘  └──────────┬───────────┘  └──────────┬───────────┘
            │                         │                         │
            ├► Hiring Post Feed       ├► LinkedIn Easy Apply    ├► MNC / Startup
            ├► Recruiter DNS Check    │  Workflow Assistant     │  Directory Crawler
            ├► Tailored ATS PDF       ├► Y Combinator Startup   ├► ATS Direct Forms
            ├► Gemini Pitch Note      ├► Hirist Tech Feed       ├► Form Self-Healer
            └► Gmail SMTP Dispatch    ├► Cutshort Matching Jobs └► Delivery Tracker
                                      └► (Optional) Indeed/Well
                                      │
                                      ▼
                        Shared Deduplication Engine
                         (data/applied_jobs.json)
                                      ↓
                        Consolidated Excel Report
                        (reports/JobReport.xlsx)
```

---

## 🚀 3-Phase Pipeline Architecture

### Phase 1: Recruiter Opportunity Discovery & Outreach Workflow
- **Hiring Post Discovery**: Identifies publicly posted recruiter updates matching target tech stacks (Java, Spring Boot, Backend, Full Stack, Python, AI Agents) with strict 0–2 years experience criteria.
- **Email Extraction & DNS/MX Validation**: Parses recruiter contact inboxes directly from post copy; generates and tests candidate corporate formats (`hr@...`, `talent@...`, `careers@...`) via live DNS queries to eliminate bouncebacks.
- **ATS Tailored PDF Generation**: Dynamically formats customized, ATS-friendly 1-page PDF resumes using ReportLab based on extracted job requirements.
- **Gemini Outreach Drafting**: Drafts persuasive, role-tailored introduction notes highlighting matching competencies and immediate availability.
- **Direct SMTP Dispatch**: Sends tailored applications with PDF attached via authenticated Gmail SSL SMTP, carbon-copying the candidate.
- **Outreach Reporting**: Compiles and emails a formatted `.xlsx` summary report to the candidate upon phase completion.

### Phase 2: Multi-Board Application Workflow Automation
Assists job seekers by automating repetitive form navigation and questionnaire drafting across top job portals via the candidate's existing Google Chrome instance on Chrome DevTools Protocol (`CDP Port 9222`):
- **LinkedIn Easy Apply Workflow Assistant**:
  - **All-India Geolocation**: Binds search queries to `geoId=102713980` to prevent queries from defaulting to localized city IP radiuses.
  - **Tiered Timeframe Progression**: First evaluates the **Past 24 Hours** (`f_TPR=r86400`); if zero jobs exist on Page 1, gracefully expands to **Past Week** (`f_TPR=r604800`) with `f_AL=true` (Easy Apply filter).
  - **Modern 2026 Dialog Compatibility**: Accurately targets accessible `div[role="dialog"]` and `div[aria-modal="true"]` modal trees, overcoming hashed/obfuscated CSS classes.
  - **Multi-Step Form Assistance**:
    1. *Contact Information*: Verifies pre-filled email, country code (`+91`), and mobile number.
    2. *Resume Selection*: Selects the topmost tailored resume radio button or uploads the latest generated ATS PDF.
    3. *Intelligent Questionnaire Answering*: Solves multi-choice, radio groups, and text fields according to candidate profile rules (0–2 years experience $\rightarrow$ Yes, 6-day work from office $\rightarrow$ Yes, face-to-face interview $\rightarrow$ Yes, expected CTC $\rightarrow$ 800000, notice period $\rightarrow$ 0 / Immediate).
    4. *Review & Submit*: Clicks through Review $\rightarrow$ Submits Application $\rightarrow$ Dismisses post-submission confirmation modals ("Application sent", "Done", $\times$).
- **Y Combinator / Work at a Startup Assistant**:
  - Filters high-growth startup engineering roles matching 0–2 yrs experience.
  - Drafts and injects bespoke founder pitch notes emphasizing scalability and AI automation.
- **Hirist Tech Workflow Assistant**:
  - Automates application flows across matched feed URLs (`https://www.hirist.tech/jobfeed?minexp=0&maxexp=1&sort=date&posting=2`).
- **Cutshort Workflow Assistant**:
  - Configures 0–2 years experience and 1-day hiring activity filters, applying directly to verified engineering roles.
- **(Optional) Indeed & Wellfound Assistants**: Can be enabled on demand.

### Phase 3: Global Career Sites & Connector Ingestion
- **Spreadsheet-Driven Ingestion**: Crawls career URLs from Excel / CSV spreadsheets across global startups, MNCs, and aggregators.
- **Connector Job Workflow**: Detects supported ATS systems (Greenhouse, Lever, Ashby, Workday) and automatically fills standard application fields with self-healing validation checks.

---

## 👥 Multi-Candidate Profile Architecture

Manage multiple job seekers dynamically without altering source code. Profiles are stored in `candidates.json`:

```json
{
  "active_candidate": "kamal",
  "candidates": {
    "kamal": {
      "id": "kamal",
      "name": "Doddi Kamal Kumar",
      "first_name": "Kamal",
      "last_name": "Doddi",
      "browser": "chrome",
      "phone": "+91-9398872099",
      "email": "kamalkumar.doddi@gmail.com",
      "gmail_app_password": "your_app_password",
      "location": "Hyderabad, India",
      "experience_years": "0-2 years",
      "experience_years_numeric": 1.5,
      "current_ctc": "Fresher / 0 LPA",
      "expected_ctc": "8-12 LPA",
      "notice_period": "Immediate",
      "master_resume_path": "resumes/kamal/Kamal_Kumar_Java_AI_Developer_ATS.pdf",
      "target_roles": [
        "Junior Java Developer",
        "Associate Software Engineer",
        "Java Developer",
        "Backend Developer",
        "Spring Boot Developer"
      ],
      "skills": ["Java", "Spring Boot", "Microservices", "Python", "FastAPI", "AWS", "Docker", "AI Agents"]
    }
  }
}
```

---

## 🌐 Browser Workflow Engine (CDP Port 9222)

The platform connects to a real, authenticated Google Chrome or Microsoft Edge browser session via remote debugging:

1. **Launch Chrome with Remote Debugging Enabled**:
   ```powershell
   & "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="C:\Project\AI-Job-Agent\chrome_profile"
   ```
2. **Log into Target Portals Once**:
   Log into your accounts in this browser instance. Cookies and sessions persist indefinitely in `chrome_profile/`.
3. **Assisted Workflow Lifecycle**:
   The agent attaches to CDP port 9222, executes search queries, populates pre-configured candidate details, selects ATS-tailored resumes, and completes application steps with high fidelity — cleanly disconnecting **without closing or terminating your personal browser session**.

---

## 🧠 AI Engine & 429 Rate Limit Resilience

The agent integrates a resilient `GeminiClient` with production-grade throttling and failover:

- **Sliding-Window Rate Limiter**: Enforces a minimum interval of 4.5 seconds between consecutive API calls and limits requests to a maximum of 12 requests per rolling 60-second window, keeping usage strictly below Google's 15 RPM free-tier threshold.
- **Instant Model Cooldown on 429**: When a preview model (`gemini-3.6-flash`) encounters an HTTP 429 rate limit:
  1. The model is marked on cooldown for 180 seconds across all client instances.
  2. The agent **immediately fails over** with zero delay to high-quota fallback models (`gemini-flash-lite-latest`, `gemini-2.0-flash`, `gemini-1.5-flash`).
  3. Subsequent requests automatically skip the cooled-down model, eliminating 75-second stalling loops.
- **Deterministic Template Fallback**: Guarantees zero application blocking even during network outages.

---

## ⚡ Quick Start & Setup

### 1. Clone & Set Up Virtual Environment
```bash
git clone https://github.com/kamalds2/AI-Job-Agent.git
cd AI-Job-Agent

# Create and activate virtual environment (Python 3.11+)
python -m venv .venv
.\.venv\Scripts\activate   # On Windows
# source .venv/bin/activate # On Linux/macOS

# Install dependencies
pip install -r requirements.txt
playwright install chromium
```

### 2. Configure Environment (`.env`)
Create a `.env` file in the project root:
```ini
# LLM Configuration
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.6-flash

# Active Candidate SMTP Credentials
EMAIL_ADDRESS=kamalkumar.doddi@gmail.com
GMAIL_APP_PASSWORD=your_16_char_google_app_password

# Phase Configuration Defaults
ENABLE_PHASE_1=true
ENABLE_PHASE_2=true
ENABLE_PHASE_3=false
```

---

## 💻 CLI Command-Line Interface

`scripts/run_agent.py` provides complete control over candidates, phases, target counts, and portals:

```bash
# Run all enabled phases for default active candidate
python scripts/run_agent.py

# List all registered candidate profiles
python scripts/run_agent.py --list-candidates

# Run for a specific candidate
python scripts/run_agent.py --candidate kamal

# Run multiple candidates sequentially
python scripts/run_agent.py --candidates kamal srinivas

# Phase Selection Overrides
python scripts/run_agent.py --phase 1                # Phase 1 only (Recruiter Outreach & Tailored Resume)
python scripts/run_agent.py --phase 2                # Phase 2 only (Browser Application Workflow)
python scripts/run_agent.py --phase 3                # Phase 3 only (Global Career Sites)
python scripts/run_agent.py --phases 1 2             # Run Phase 1 and 2
python scripts/run_agent.py --skip-phase 1           # Skip Phase 1

# Phase 2 Portal Specifics & Targets
python scripts/run_agent.py --phase 2 --target 5 --portals linkedin
python scripts/run_agent.py --phase 2 --portals linkedin ycombinator hirist cutshort
python scripts/run_agent.py --phase 2 --include-indeed

# Safe Preview / Dry-Run Mode
python scripts/run_agent.py --dry-run
python scripts/run_agent.py --phase 2 --dry-run --target 2

# Phase 3 Career Sites Filtered by Country
python scripts/run_agent.py --phase 3 --country india --careers-excel "Careers Excel/Global_Tech_Careers.xlsx"
```

---

## ⚙️ Configuration Reference

| Environment Variable / Setting | Default | Description |
|---|---|---|
| `ENABLE_PHASE_1` | `true` | Enables Recruiter Feed scanning & tailored resume outreach |
| `ENABLE_PHASE_2` | `true` | Enables Multi-Board Application Workflow Automation via CDP |
| `ENABLE_PHASE_3` | `false` | Enables Global Career Sites & Connector Ingestion |
| `GEMINI_MODEL` | `gemini-3.6-flash` | Primary Gemini model (auto-fails over to `gemini-flash-lite-latest`) |
| `GEMINI_API_KEY` | - | Primary Google Gemini API Key |
| `GMAIL_APP_PASSWORD` | - | Google 16-character App Password for SMTP |
| `MATCH_SCORE_THRESHOLD` | `70` | Minimum score required to trigger tailored resume & outreach |
| `LOG_LEVEL` | `INFO` | Console & file logging verbosity (`DEBUG`, `INFO`, `WARNING`) |

---

## 📊 Deduplication & Excel Reporting

- **Deduplication Engine (`data/applied_jobs.json`)**: Tracks every applied job URL, company name, role title, and timestamp. Prevents duplicate submissions across repeat executions.
- **Excel Reporting (`reports/`)**: Automatically writes timestamped reports:
  - `reports/Recruiter_HR_Report_YYYY-MM-DD.xlsx`: Recruiter contact details, post links, sent status, and DNS verification logs.
  - `reports/JobReport.xlsx`: Comprehensive log of all discovered and submitted jobs.

---

## 📄 License
MIT License. Developed and maintained by [Kamal Kumar](https://github.com/kamalds2).
