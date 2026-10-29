"""
CLI Runner for Phase 3: Sequential Multi-Board Browser Auto-Apply Agents (Finance Sector)

Usage:
    python scripts/run_sequential_browser_agents.py --dry-run
    python scripts/run_sequential_browser_agents.py --target 45
    python scripts/run_sequential_browser_agents.py --portals linkedin indeed cutshort
"""
import argparse
import asyncio
import logging
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from app.agents.browser_agent.sequential_browser_orchestrator import SequentialBrowserOrchestrator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


async def main():
    parser = argparse.ArgumentParser(description="Phase 3: Sequential Multi-Board Browser Auto-Apply Agents")
    parser.add_argument("--dry-run", action="store_true", help="Run form fillings up to review step without final submission")
    parser.add_argument("--target", type=int, default=45, help="Target applications per portal (Default: 45)")
    parser.add_argument("--portals", nargs="+", default=None, help="Specific portals to run: linkedin indeed ycombinator hirist cutshort career_sites")
    parser.add_argument("--include-indeed", action="store_true", help="Unpause and include Indeed browser agent")
    args = parser.parse_args()

    selected_portals = args.portals
    if selected_portals is None:
        if args.include_indeed:
            selected_portals = ["linkedin", "indeed", "ycombinator", "hirist", "cutshort", "career_sites"]
        else:
            selected_portals = ["linkedin", "ycombinator", "hirist", "cutshort", "career_sites"]
    else:
        selected_portals = [p.lower().strip() for p in selected_portals]
        if "indeed" in selected_portals and not args.include_indeed:
            print("  ⏸️  [PAUSED]: Indeed is paused by user preference until further notice.")
            print("      (Pass --include-indeed to explicitly unpause Indeed)")
            selected_portals = [p for p in selected_portals if p != "indeed"]

    print("\n" + "=" * 70)
    print("  🌐 [PHASE 3 & 4: SEQUENTIAL MULTI-BOARD & CAREER SITES AUTO-APPLY AGENTS]")
    print("  🎯 [CANDIDATE: MEESALA SRINIVAS RAO — FINANCE & ACCOUNTING]")
    print("  🎯 [EXPERIENCE: STRICT FRESHER / 0-1 YEARS ONLY]")
    print("=" * 70)
    if args.dry_run:
        print("  ⚠️  [DRY RUN MODE ENABLED]: Forms will be filled and reviewed without final submit")
    print(f"  📊 Target Applications Per Portal: {args.target}")
    print(f"  👉 Active Portals: {', '.join(p.upper() for p in selected_portals)}")
    if "indeed" not in selected_portals or not args.include_indeed:
        print("  ⏸️  Indeed Browser Agent: PAUSED (Will NOT run)")
    print("=" * 70 + "\n")

    orchestrator = SequentialBrowserOrchestrator(
        dry_run=args.dry_run,
        include_indeed=args.include_indeed,
    )
    stats = await orchestrator.run(
        target_per_portal=args.target,
        portals_to_run=selected_portals,
    )

    print("\n" + "=" * 70)
    print("  🎉 [SEQUENTIAL MULTI-PORTAL RUN COMPLETE]")
    print("=" * 70)
    print(f"  • Total Applications Submitted: {stats.get('total_applied', 0)}")
    for p, count in stats.get("portals", {}).items():
        print(f"     ✅ {p.upper():15}: {count} applied")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
