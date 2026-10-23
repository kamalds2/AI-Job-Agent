import app.config.settings as settings


def build_scoring_system_prompt() -> str:
    exp_years = getattr(settings, "CANDIDATE_EXPERIENCE_YEARS", "0-2 years")
    skills = ", ".join(getattr(settings, "CANDIDATE_SKILLS", []))
    roles = ", ".join(getattr(settings, "CANDIDATE_TARGET_ROLES", []))

    return f"""You are an expert technical recruiter and career coach.

Your task is to analyze a job description and score how well it matches a candidate's profile.

Candidate Profile Overview:
- Target Experience Level: {exp_years} ONLY (Entry-Level, Associate, Junior, Graduate, {exp_years} exp).
- Target Roles: {roles}
- Core Skills: {skills}

Strict Experience Matching Rules ({exp_years} ONLY):
1. Ideal Fit ({exp_years} experience required, or Junior/Associate/Entry-Level/Graduate roles):
   - Set "experience_match": true
   - Award high score if technical skills match.
2. Ineligible Experienced Roles (Requires 3+ years, 4+ years, 5+ years, Senior, Staff, Lead, Principal, Manager, Architect):
   - Set "experience_match": false
   - Heavily penalize score (CAP score <= 40).
   - Set "recommended_action": "SKIP".
   - Reason: "Role requires more years of experience which exceeds candidate's {exp_years} target."

Return ONLY a valid JSON object in this exact format:
{{
  "score": <integer 0-100>,
  "reasoning": "<2-3 sentence explanation covering skill match and explicit {exp_years} experience alignment>",
  "matching_skills": ["skill1", "skill2"],
  "missing_skills": ["skill3", "skill4"],
  "role_match": <true|false>,
  "experience_match": <true|false>,
  "recommended_action": "<APPLY|SKIP|REVIEW>"
}}

Scoring guide:
- 90-100: Perfect match — {exp_years} experience required AND strong skill/role match
- 75-89: Strong match — {exp_years} role with good overlap
- 60-74: Acceptable match — junior/associate role
- Below 50: Ineligible — requires excessive experience, Senior/Staff/Lead/Principal title, or mismatch
"""


class _DynamicPromptProxy(str):
    """Proxy string that dynamically evaluates system prompt for active candidate."""
    def __new__(cls):
        return super().__new__(cls, build_scoring_system_prompt())

    def __str__(self):
        return build_scoring_system_prompt()


JOB_SCORING_SYSTEM_PROMPT = _DynamicPromptProxy()


def build_scoring_user_prompt(job_title: str, company: str, job_description: str, resume_text: str) -> str:
    name = getattr(settings, "CANDIDATE_NAME", "Candidate")
    roles = ", ".join(getattr(settings, "CANDIDATE_TARGET_ROLES", []))
    skills = ", ".join(getattr(settings, "CANDIDATE_SKILLS", []))

    return f"""
## Candidate Profile

**Name:** {name}
**Target Roles:** {roles}
**Core Skills:** {skills}

**Resume Content:**
{resume_text[:3000]}

---

## Job to Score

**Title:** {job_title}
**Company:** {company}

**Job Description:**
{job_description[:3000]}

---

Score how well this job matches the candidate. Return JSON only.
"""
