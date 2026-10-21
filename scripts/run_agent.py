"""
KKNN Autonomous AI Job Agent — 3-Phase Consolidated Pipeline Execution.

Architecture:
    Phase 1: LinkedIn Recruiter Feed & HR Cold Outreach Pipeline
             (Feed Scanning, Email Extraction, Cold Outreach to Hiring Managers)
    Phase 2: Sequential Multi-Board Browser Auto-Apply Pipeline
             (LinkedIn Easy Apply, Y Combinator, Hirist, Cutshort on CDP 9222)
    Phase 3: Global Career Sites & Aggregator Connected Jobs Browser Auto-Apply Engine
             (Startup & MNC Career Portals from Excel + Direct Browser Apply for Connector Jobs)

Config Toggles (in app/config/settings.py or .env):
    ENABLE_PHASE_1=true/false
    ENABLE_PHASE_2=true/false
    ENABLE_PHASE_3=true/false

Usage:
    python scripts/run_agent.py                  # Runs all enabled phases from config
    python scripts/run_agent.py --phase 1        # Run only Phase 1 (Recruiter Outreach)
    python scripts/run_agent.py --phase 2        # Run only Phase 2 (Multi-Board Auto-Apply)
    python scripts/run_agent.py --phase 3        # Run only Phase 3 (Career Sites & Connector Jobs)
    python scripts/run_agent.py --phases 1 3     # Run selected phases
    python scripts/run_agent.py --skip-phase 2   # Run Phase 1 & 3, skipping Phase 2
    python scripts/run_agent.py --dry-run        # Safe preview across all phases
    python scripts/run_agent.py --target 10      # Target applications per phase/portal
    python scripts/run_agent.py --country uae    # Country filter for Phase 3 career sites
"""
import argparse
import asyncio
import logging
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

from app.config.settings import (
    CANDIDATE_EXPERIENCE_YEARS,
    CANDIDATE_NAME,
    ENABLE_PHASE_1,
    ENABLE_PHASE_2,
    ENABLE_PHASE_3,
)


async def main():
    parser = argparse.ArgumentParser(description="KKNN Autonomous AI Job Agent CLI — 3-Phase Pipeline")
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

    args = parser.parse_args()

    # Determine Phase Execution Flags (Config boolean defaults overridden by CLI)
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

    print("\n" + "=" * 70)
    print("  🌐 [KKNN AUTONOMOUS JOB ASSISTANT — 3-PHASE PIPELINE]")
    print(f"  🎯 [CANDIDATE: {CANDIDATE_NAME.upper()} — SOFTWARE / JAVA & AI DEVELOPER ({CANDIDATE_EXPERIENCE_YEARS.upper()})]")
    print("=" * 70)
    print("  📋 Active Pipeline Schedule:")
    print(f"     • Phase 1 (LinkedIn HR Outreach):       {'🟢 ACTIVE' if run_phase_1 else '⏸️  PAUSED'}")
    print(f"     • Phase 2 (Multi-Board Auto-Apply):     {'🟢 ACTIVE' if run_phase_2 else '⏸️  PAUSED'}")
    print(f"     • Phase 3 (Career Sites & Connectors):  {'🟢 ACTIVE' if run_phase_3 else '⏸️  PAUSED'}")
    if args.dry_run:
        print("  ⚠️  [DRY RUN MODE ENABLED]: No emails sent, forms filled up to review")
    if args.country:
        print(f"  🌍  Target Country/Region: {args.country.upper()}")
    print("=" * 70 + "\n")

    phase1_result = {}
    phase2_stats = {"total_applied": 0, "portals": {}}
    phase3_stats = {"total_applied": 0, "processed_companies": 0}

    # ══════════════════════════════════════════════════════════════════
    # PHASE 1: LINKEDIN RECRUITER FEED & HR COLD OUTREACH
    # ══════════════════════════════════════════════════════════════════
    if run_phase_1:
        from app.services.linkedin_feed_scanner import LinkedInFeedScanner

        print("━" * 70)
        print("📨 [PHASE 1/3] EXECUTING LINKEDIN RECRUITER FEED & HR COLD OUTREACH...")
        print("━" * 70)
        scanner = LinkedInFeedScanner()
        phase1_result = await scanner.scan_posts_and_outreach(dry_run=args.dry_run)

        print(f"\n✅ [Phase 1 Complete] LinkedIn Recruiter Outreach:")
        print(f"   • LinkedIn Posts Scanned:      {phase1_result.get('posts_scanned', 0)}")
        print(f"   • Verified Recruiter Contacts: {phase1_result.get('recruiter_emails_found', 0)}")
        print(f"   • Outreach Emails Dispatched:  {phase1_result.get('emails_sent', 0)}")
        print(f"   • Recruiter HR Report:         {phase1_result.get('report_path', 'N/A')}\n")
    else:
        logger.info("⏸️  [PHASE 1 SKIPPED / PAUSED]: LinkedIn Recruiter Outreach paused per configuration.")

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

        print("━" * 70)
        print("🌐 [PHASE 2/3] EXECUTING MULTI-BOARD BROWSER AUTO-APPLY AGENTS...")
        print(f"👉 Target per portal: {args.target} | Portals: {', '.join(p.upper() for p in selected_portals)}")
        print("━" * 70)

        browser_orchestrator = SequentialBrowserOrchestrator(
            dry_run=args.dry_run,
            include_indeed=args.include_indeed,
        )
        phase2_stats = await browser_orchestrator.run(
            target_per_portal=args.target,
            portals_to_run=selected_portals,
        )
    else:
        logger.info("⏸️  [PHASE 2 SKIPPED / PAUSED]: Multi-Board Browser Auto-Apply paused per configuration.")

    # ══════════════════════════════════════════════════════════════════
    # PHASE 3: GLOBAL CAREER SITES (EXCEL) & CONNECTOR JOBS AUTO-APPLY
    # ══════════════════════════════════════════════════════════════════
    if run_phase_3:
        from app.services.global_career_sites_agent import run_global_career_sites_apply

        print("\n" + "━" * 70)
        print("🌐 [PHASE 3/3] EXECUTING GLOBAL CAREER SITES & CONNECTOR JOBS AUTO-APPLY...")
        print(f"👉 Target Applications: {args.target} | Country: {args.country or 'ALL'} | Excel: {args.careers_excel or 'Careers Excel/'}")
        print("━" * 70)

        phase3_stats = await run_global_career_sites_apply(
            excel_path=args.careers_excel,
            target_applied=args.target,
            country=args.country,
            dry_run=args.dry_run,
            include_connector_jobs=True,
        )
    else:
        logger.info("⏸️  [PHASE 3 SKIPPED / PAUSED]: Global Career Sites & Connector Jobs paused per configuration.")

    # ══════════════════════════════════════════════════════════════════
    # FINAL CONSOLIDATED SUMMARY
    # ══════════════════════════════════════════════════════════════════
    print("\n" + "=" * 70)
    print("  🎉 [KKNN AUTONOMOUS JOB AGENT — RUN FINISHED SUCCESSFULLY]")
    print("=" * 70)
    if run_phase_1:
        print(f"  • Phase 1 (LinkedIn HR Outreach):   {phase1_result.get('emails_sent', 0)} cold emails to HR ({phase1_result.get('recruiter_emails_found', 0)} verified)")
    if run_phase_2:
        print(f"  • Phase 2 (Multi-Board Auto-Apply): {phase2_stats.get('total_applied', 0)} applications submitted")
        for portal_name, count in phase2_stats.get("portals", {}).items():
            print(f"     ✅ {portal_name.upper():16}: {count} applied")
    if run_phase_3:
        print(f"  • Phase 3 (Career Sites & Conns):   {phase3_stats.get('total_applied', 0)} applied ({phase3_stats.get('processed_companies', 0)} companies evaluated)")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
