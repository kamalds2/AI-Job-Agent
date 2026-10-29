"""
KKNN Autonomous AI Job Agent — Multi-Candidate & 3-Phase Consolidated Pipeline Execution.

Architecture:
    Phase 1: LinkedIn Recruiter Feed & HR Cold Outreach Pipeline
             (Feed Scanning, Email Extraction, Cold Outreach to Hiring Managers)
    Phase 2: Sequential Multi-Board Browser Auto-Apply Pipeline
             (LinkedIn Easy Apply, Y Combinator, Hirist, Cutshort on CDP 9222)
    Phase 3: Global Career Sites & Aggregator Connected Jobs Browser Auto-Apply Engine
             (Startup & MNC Career Portals from Excel + Direct Browser Apply for Connector Jobs)

Candidate Profiles:
    Each candidate profile configured in candidates.json has its own:
      - Preferred Target Roles & Skills
      - Master ATS Resume PDF
      - Individual Email & Dedicated Google App Password (SMTP)
      - Location, Phone, LinkedIn, GitHub, Experience Level

CLI Commands:
    python scripts/run_agent.py --list-candidates                  # List all candidates
    python scripts/run_agent.py --candidate kamal                  # Run workflow for a single candidate
    python scripts/run_agent.py --candidates kamal srinivas        # Run workflow across multiple candidates
    python scripts/run_agent.py --candidate all                    # Run across ALL candidates
    python scripts/run_agent.py --phase 1                          # Run only Phase 1 (Recruiter Outreach)
    python scripts/run_agent.py --phase 2                          # Run only Phase 2 (Multi-Board Auto-Apply)
    python scripts/run_agent.py --phase 3                          # Run only Phase 3 (Career Sites & Connector Jobs)
    python scripts/run_agent.py --phases 1 3                       # Run specific phases
    python scripts/run_agent.py --skip-phase 2                     # Run Phase 1 & 3, skipping Phase 2
    python scripts/run_agent.py --candidate kamal --phase 3        # Mix candidate & phase flags freely
    python scripts/run_agent.py --dry-run                          # Safe preview without sending/submitting
"""
import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

from app.config.candidates import (
    get_active_candidate,
    get_candidate_profile,
    list_candidate_ids,
    list_candidates,
    set_active_candidate,
)
from app.config.settings import (
    ENABLE_PHASE_1,
    ENABLE_PHASE_2,
    ENABLE_PHASE_3,
)


def print_candidates_table():
    """Print available candidates in a clean, human-readable ASCII table."""
    profiles = list_candidates()
    print("\n" + "=" * 95)
    print("  👥 REGISTERED CANDIDATE PROFILES")
    print("=" * 95)
    print(f"  {'ID':<10} | {'NAME':<22} | {'EXP':<10} | {'BROWSER':<8} | {'EMAIL':<28} | {'RESUME'}")
    print("-" * 95)
    for p in profiles:
        resume_name = Path(p.master_resume_path).name
        print(f"  {p.id:<10} | {p.name:<22} | {p.experience_years[:10]:<10} | {p.browser_name.upper():<8} | {p.email:<28} | {resume_name}")
        roles_preview = ", ".join(p.target_roles[:4])
        if len(p.target_roles) > 4:
            roles_preview += f" (+{len(p.target_roles) - 4} more)"
        print(f"    └─ Target Roles: {roles_preview}")
    print("=" * 95 + "\n")


async def run_pipeline_for_candidate(
    candidate_id: str,
    run_phase_1: bool,
    run_phase_2: bool,
    run_phase_3: bool,
    args: argparse.Namespace,
) -> dict:
    """Run enabled phases for a specific candidate."""
    profile = set_active_candidate(candidate_id)

    # CLI browser override if provided
    if getattr(args, "browser", None):
        profile.browser = args.browser
        set_active_candidate(profile)

    print("\n" + "=" * 75)
    print(f"  🎯 [CANDIDATE WORKFLOW: {profile.name.upper()}] ({profile.id.upper()})")
    print(f"     • Experience:  {profile.experience_years} ({profile.experience_years_numeric} yrs)")
    print(f"     • Browser:     {profile.browser_name.upper()} ({os.path.basename(profile.browser_executable_path)})")
    print(f"     • Email (SMTP): {profile.email} {'(Google App Password Configured)' if profile.gmail_app_password else '(⚠️ No App Password)'}")
    print(f"     • Resume:      {profile.master_resume_path}")
    print(f"     • Top Roles:   {', '.join(profile.target_roles[:4])}")
    print("=" * 75)
    print("  📋 Pipeline Phase Schedule:")
    print(f"     • Phase 1 (LinkedIn HR Outreach):       {'🟢 ACTIVE' if run_phase_1 else '⏸️  PAUSED'}")
    print(f"     • Phase 2 (Multi-Board Auto-Apply):     {'🟢 ACTIVE' if run_phase_2 else '⏸️  PAUSED'}")
    print(f"     • Phase 3 (Career Sites & Connectors):  {'🟢 ACTIVE' if run_phase_3 else '⏸️  PAUSED'}")
    if args.dry_run:
        print("  ⚠️  [DRY RUN MODE ENABLED]: No emails sent, forms filled up to review")
    if args.country:
        print(f"  🌍  Target Country/Region: {args.country.upper()}")
    print("=" * 75 + "\n")

    candidate_results = {
        "candidate": profile.name,
        "id": profile.id,
        "phase1": {},
        "phase2": {"total_applied": 0, "portals": {}},
        "phase3": {"total_applied": 0, "processed_companies": 0},
    }

    # ══════════════════════════════════════════════════════════════════
    # PHASE 1: LINKEDIN RECRUITER FEED & HR COLD OUTREACH
    # ══════════════════════════════════════════════════════════════════
    if run_phase_1:
        from app.services.linkedin_feed_scanner import LinkedInFeedScanner

        print("━" * 75)
        print(f"📨 [PHASE 1/3] EXECUTING LINKEDIN RECRUITER FEED & HR OUTREACH FOR {profile.name.upper()}...")
        roles_to_scan = profile.target_roles or getattr(settings, "CANDIDATE_TARGET_ROLES", None)
        roles_preview = ", ".join((roles_to_scan or [])[:4])
        print(f"👉 Target Roles ({len(roles_to_scan or [])}): {roles_preview}...")
        print("━" * 75)
        scanner = LinkedInFeedScanner()
        phase1_result = await scanner.scan_posts_and_outreach(roles=roles_to_scan, dry_run=args.dry_run)
        candidate_results["phase1"] = phase1_result

        print(f"\n✅ [Phase 1 Complete — {profile.name}]:")
        print(f"   • LinkedIn Posts Scanned:      {phase1_result.get('posts_scanned', 0)}")
        print(f"   • Verified Recruiter Contacts: {phase1_result.get('recruiter_emails_found', 0)}")
        print(f"   • Outreach Emails Dispatched:  {phase1_result.get('emails_sent', 0)}")
        print(f"   • Recruiter HR Report:         {phase1_result.get('report_path', 'N/A')}\n")
    else:
        logger.info(f"⏸️  [PHASE 1 SKIPPED / PAUSED] for {profile.name}.")

    # ══════════════════════════════════════════════════════════════════
    # PHASE 2: SEQUENTIAL MULTI-BOARD BROWSER AUTO-APPLY AGENTS
    # ══════════════════════════════════════════════════════════════════
    if run_phase_2:
        from app.agents.browser_agent.sequential_browser_orchestrator import SequentialBrowserOrchestrator

        selected_portals = args.portals
        if selected_portals is None:
            if args.include_indeed:
                selected_portals = ["linkedin", "indeed", "ycombinator", "hirist", "cutshort"]
            else:
                selected_portals = ["linkedin", "ycombinator", "hirist", "cutshort"]
        else:
            selected_portals = [p.lower().strip() for p in selected_portals if p.lower().strip() != "career_sites"]
            if "indeed" in selected_portals and not args.include_indeed:
                print("  ⏸️  [PAUSED]: Indeed is paused by user preference until further notice.")
                selected_portals = [p for p in selected_portals if p != "indeed"]

        print("━" * 75)
        print(f"🌐 [PHASE 2/3] EXECUTING MULTI-BOARD BROWSER AUTO-APPLY FOR {profile.name.upper()}...")
        print(f"👉 Target per portal: {args.target} | Portals: {', '.join(p.upper() for p in selected_portals)}")
        print("━" * 75)

        browser_orchestrator = SequentialBrowserOrchestrator(
            cdp_port=profile.browser_cdp_port,
            user_data_dir=profile.browser_user_data_dir,
            browser_executable_path=profile.browser_executable_path,
            dry_run=args.dry_run,
            include_indeed=args.include_indeed,
        )
        phase2_stats = await browser_orchestrator.run(
            target_per_portal=args.target,
            portals_to_run=selected_portals,
        )
        candidate_results["phase2"] = phase2_stats
    else:
        logger.info(f"⏸️  [PHASE 2 SKIPPED / PAUSED] for {profile.name}.")

    # ══════════════════════════════════════════════════════════════════
    # PHASE 3: GLOBAL CAREER SITES (EXCEL) & CONNECTOR JOBS AUTO-APPLY
    # ══════════════════════════════════════════════════════════════════
    if run_phase_3:
        from app.services.global_career_sites_agent import run_global_career_sites_apply

        print("\n" + "━" * 75)
        print(f"🌐 [PHASE 3/3] EXECUTING GLOBAL CAREER SITES & CONNECTOR JOBS FOR {profile.name.upper()}...")
        print(f"👉 Target Applications: {args.target} | Country: {args.country or 'ALL'} | Excel: {args.careers_excel or 'Careers Excel/'}")
        print("━" * 75)

        phase3_stats = await run_global_career_sites_apply(
            excel_path=args.careers_excel,
            target_applied=args.target,
            country=args.country,
            dry_run=args.dry_run,
            include_connector_jobs=True,
        )
        candidate_results["phase3"] = phase3_stats
    else:
        logger.info(f"⏸️  [PHASE 3 SKIPPED / PAUSED] for {profile.name}.")

    return candidate_results


async def main():
    parser = argparse.ArgumentParser(description="KKNN Autonomous AI Job Agent CLI — Multi-Candidate & 3-Phase Pipeline")

    # Candidate Selection Options
    parser.add_argument("--candidate", type=str, default=None, help="Candidate profile ID to run (e.g. 'kamal', 'srinivas', or 'all')")
    parser.add_argument("--candidates", nargs="+", default=None, help="List of candidate IDs to run sequentially (e.g. --candidates kamal srinivas)")
    parser.add_argument("--list-candidates", action="store_true", help="List all registered candidate profiles and exit")

    # General execution controls
    parser.add_argument("--dry-run", action="store_true", help="Run without sending emails / dry-run on browser forms")
    parser.add_argument("--target", type=int, default=5, help="Target applications per portal / career sites (Default: 5)")
    parser.add_argument("--country", type=str, default=None, help="Filter Phase 3 career sites by country/region (e.g. 'germany', 'uae', 'europe', 'australia')")
    parser.add_argument("--careers-excel", type=str, default=None, help="Custom Excel/CSV path for Phase 3 career sites")

    # Phase Selection & Overrides
    parser.add_argument("--phases", nargs="+", type=int, default=None, help="Explicit list of phases to run (e.g. --phases 1 3 or --phases 2)")
    parser.add_argument("--phase", type=int, default=None, help="Run a single specific phase (1, 2, or 3)")
    parser.add_argument("--skip-phase", nargs="+", type=int, default=None, help="Phases to skip (e.g. --skip-phase 1 or --skip-phase 2 3)")
    parser.add_argument("--phase1-only", action="store_true", help="Only run Phase 1 (LinkedIn Recruiter Outreach)")
    parser.add_argument("--phase2-only", action="store_true", help="Only run Phase 2 (Multi-Board Browser Auto-Apply)")
    parser.add_argument("--phase3-only", action="store_true", help="Only run Phase 3 (Career Sites & Connector Jobs Auto-Apply)")
    parser.add_argument("--careers-only", action="store_true", help="Alias for --phase3-only")
    parser.add_argument("--browser-only", action="store_true", help="Run only browser auto-apply phases (Phase 2 & Phase 3)")

    # Phase 2 Portal specifics
    parser.add_argument("--portals", nargs="+", default=None, help="Specific portals for Phase 2: linkedin ycombinator hirist cutshort indeed")
    parser.add_argument("--include-indeed", action="store_true", help="Unpause Indeed browser agent in Phase 2")

    # Browser Selection Override
    parser.add_argument("--browser", choices=["chrome", "edge"], default=None, help="Browser to use ('chrome' or 'edge'), overrides candidate default")

    args = parser.parse_args()

    # List candidates flag
    if args.list_candidates:
        print_candidates_table()
        return

    # Determine Phase Execution Flags (Config defaults overridden by CLI)
    run_phase_1 = ENABLE_PHASE_1
    run_phase_2 = ENABLE_PHASE_2
    run_phase_3 = ENABLE_PHASE_3

    # CLI explicit phase selectors
    if args.phase1_only or args.phase == 1:
        run_phase_1, run_phase_2, run_phase_3 = True, False, False
    elif args.phase2_only or args.phase == 2:
        run_phase_1, run_phase_2, run_phase_3 = False, True, False
    elif args.phase3_only or args.careers_only or args.phase == 3:
        run_phase_1, run_phase_2, run_phase_3 = False, False, True
    elif args.browser_only:
        run_phase_1 = False
        run_phase_2 = True
        run_phase_3 = True
    elif args.phases:
        run_phase_1 = 1 in args.phases
        run_phase_2 = 2 in args.phases
        run_phase_3 = 3 in args.phases

    # CLI skip overrides
    if args.skip_phase:
        if 1 in args.skip_phase:
            run_phase_1 = False
        if 2 in args.skip_phase:
            run_phase_2 = False
        if 3 in args.skip_phase:
            run_phase_3 = False

    # Determine candidate(s) to run
    all_available_candidates = list_candidate_ids()
    target_candidates: list[str] = []

    if args.candidates:
        target_candidates = [c.lower().strip() for c in args.candidates]
    elif args.candidate:
        if args.candidate.lower().strip() == "all":
            target_candidates = all_available_candidates
        else:
            target_candidates = [args.candidate.lower().strip()]
    else:
        # Default to current active candidate
        active = get_active_candidate()
        target_candidates = [active.id]

    # Validate candidates exist
    valid_candidates = []
    for cid in target_candidates:
        try:
            p = get_candidate_profile(cid)
            valid_candidates.append(p.id)
        except KeyError as err:
            logger.error(f"❌ {err}")

    if not valid_candidates:
        print(f"❌ No valid candidate profiles selected. Available candidates: {all_available_candidates}")
        print("💡 Use --list-candidates to view all registered candidate profiles.")
        return

    print("\n" + "=" * 75)
    print("  🚀 [KKNN AUTONOMOUS AI JOB AGENT — MULTI-CANDIDATE DISPATCHER]")
    print(f"  🎯 Target Candidate Profiles ({len(valid_candidates)}): {', '.join(c.upper() for c in valid_candidates)}")
    print("=" * 75)

    all_run_stats = []
    for idx, candidate_id in enumerate(valid_candidates, start=1):
        print(f"\n▶️ Starting Candidate [{idx}/{len(valid_candidates)}]: {candidate_id.upper()}")
        res = await run_pipeline_for_candidate(
            candidate_id=candidate_id,
            run_phase_1=run_phase_1,
            run_phase_2=run_phase_2,
            run_phase_3=run_phase_3,
            args=args,
        )
        all_run_stats.append(res)

    # ══════════════════════════════════════════════════════════════════
    # FINAL CONSOLIDATED SUMMARY
    # ══════════════════════════════════════════════════════════════════
    print("\n" + "=" * 75)
    print("  🎉 [KKNN AUTONOMOUS JOB AGENT — ALL CANDIDATE WORKFLOWS COMPLETE]")
    print("=" * 75)
    for stat in all_run_stats:
        cname = stat["candidate"]
        cid = stat["id"]
        print(f"\n  👤 CANDIDATE: {cname.upper()} ({cid})")
        if run_phase_1:
            p1 = stat.get("phase1", {})
            print(f"     • Phase 1 (LinkedIn Outreach): {p1.get('emails_sent', 0)} emails sent ({p1.get('recruiter_emails_found', 0)} verified recruiters)")
        if run_phase_2:
            p2 = stat.get("phase2", {})
            print(f"     • Phase 2 (Multi-Board Apply):  {p2.get('total_applied', 0)} applications submitted")
            for portal_name, count in p2.get("portals", {}).items():
                print(f"        - {portal_name.upper():14}: {count} applied")
        if run_phase_3:
            p3 = stat.get("phase3", {})
            print(f"     • Phase 3 (Career Sites):       {p3.get('total_applied', 0)} applications ({p3.get('processed_companies', 0)} companies evaluated)")
    print("=" * 75 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
