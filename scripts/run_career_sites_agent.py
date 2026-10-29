"""
CLI Runner for Phase 4: Global Career Sites Browser Auto-Apply Agent.
Targets Startups and MNCs across Germany, UK & Europe, UAE, Australia,
New Zealand, Saudi Arabia, and Philippines.

Usage:
  python scripts/run_career_sites_agent.py
  python scripts/run_career_sites_agent.py --target 10 --dry-run
  python scripts/run_career_sites_agent.py --countries Germany UAE Australia
  python scripts/run_career_sites_agent.py --companies N26 Revolut Canva
"""
import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.agents.browser_agent.career_sites_browser_agent import CareerSitesBrowserAgent
from app.services.career_sites_loader import DEFAULT_EXCEL_PATH, seed_excel_database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("run_career_sites_agent")


async def main():
    parser = argparse.ArgumentParser(description="Phase 4: Global Career Sites Browser Auto-Apply Agent")
    parser.add_argument("--excel", type=str, default=str(DEFAULT_EXCEL_PATH), help="Path to career sites Excel workbook")
    parser.add_argument("--target", type=int, default=5, help="Target number of applications to submit")
    parser.add_argument("--countries", nargs="+", default=None, help="Filter companies by country/region (e.g. Germany UAE Australia)")
    parser.add_argument("--companies", nargs="+", default=None, help="Filter companies by name (e.g. N26 Revolut Canva)")
    parser.add_argument("--max-sites", type=int, default=None, help="Max number of company career sites to inspect")
    parser.add_argument("--min-score", type=int, default=55, help="Minimum resume fit score threshold (default: 55)")
    parser.add_argument("--dry-run", action="store_true", help="Simulate form filling without final submission")
    parser.add_argument("--reseed", action="store_true", help="Force reseed global_career_sites.xlsx with default 100+ companies")

    args = parser.parse_args()

    # Ensure Excel workbook is seeded
    if args.reseed or not os.path.exists(args.excel):
        logger.info(f"🌱 Seeding Excel database at {args.excel}...")
        seed_excel_database(args.excel, force=args.reseed)

    agent = CareerSitesBrowserAgent(
        excel_path=args.excel,
        dry_run=args.dry_run,
        min_fit_score=args.min_score,
    )

    try:
        await agent.initialize()
        results = await agent.run(
            target_applied=args.target,
            countries=args.countries,
            companies=args.companies,
            max_sites=args.max_sites,
        )
        logger.info(f"Execution finished: {results}")
    except KeyboardInterrupt:
        logger.info("Process interrupted by user.")
    except Exception as e:
        logger.error(f"Error during execution: {e}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())
