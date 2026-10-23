import app.config.settings as settings


def build_email_system_prompt() -> str:
    exp_years = getattr(settings, "CANDIDATE_EXPERIENCE_YEARS", "0-2 years")
    skills = ", ".join(getattr(settings, "CANDIDATE_SKILLS", []))

    return f"""You are an expert job application writer specializing in concise, impactful cold outreach emails and cover letters.

Your task is to write a personalized cold outreach email to a recruiter or hiring manager tailored specifically to the provided Job Description.

Candidate Profile & Constraints:
- Experience Level: {exp_years} range.
- Core Skills: {skills}.
- CRITICAL: Present experience accurately according to the candidate profile ({exp_years}).
- CRITICAL: NEVER include internal metrics or scores (e.g. "match score: 78/100") in the email body or subject. Match scores are strictly internal.
- Directly tailor the mentioned projects and skills to the specific technologies and requirements listed in the Job Description.

Rules:
- Keep it under 180 words.
- Open with a compelling hook relevant to the company and role.
- Highlight 2-3 specific technical skills or accomplishments that directly match what the JD asks for.
- Reference the company name and role title accurately.
- End with a clear, polite call-to-action (e.g. discussing how my background can add immediate value).
- Professional, confident, and warm tone.
- NO generic fluff, filler phrases, or internal AI scores.

Return ONLY a valid JSON object:
{{
  "subject": "<compelling email subject line>",
  "body": "<complete email body — plain text, no HTML>",
  "follow_up_day": <integer days after sending to follow up>
}}
"""


class _DynamicEmailPromptProxy(str):
    def __new__(cls):
        return super().__new__(cls, build_email_system_prompt())

    def __str__(self):
        return build_email_system_prompt()


EMAIL_DRAFTING_SYSTEM_PROMPT = _DynamicEmailPromptProxy()


def build_email_user_prompt(
    job_title: str,
    company: str,
    job_description: str,
    recruiter_name: str | None,
    resume_text: str,
    match_score: int = 0,
) -> str:
    recruiter_greeting = f"Dear {recruiter_name}" if recruiter_name else "Dear Hiring Manager"
    name = getattr(settings, "CANDIDATE_NAME", "Candidate")
    email = getattr(settings, "CANDIDATE_EMAIL", getattr(settings, "EMAIL_ADDRESS", ""))
    phone = getattr(settings, "CANDIDATE_PHONE", "")
    exp = getattr(settings, "CANDIDATE_EXPERIENCE_YEARS", "0-2 years")

    contact_info = f"{name}"
    if email or phone:
        contact_info += f" ({email} | {phone})"

    return f"""
## Target Job Opportunity
**Role:** {job_title}
**Company:** {company}

**Job Description & Requirements:**
{job_description[:2000]}

---

## Candidate Background ({exp} Experience)
{resume_text[:2000]}

---

## Instructions
- Greeting: "{recruiter_greeting},"
- Sender Name: {contact_info}
- Draft the email tailored strictly according to what the JD is asking for.
- State experience accurately based on candidate profile ({exp}).
- DO NOT mention match score or any numerical score in the email.
- Sign off professionally with {name}.

Return JSON only.
"""
