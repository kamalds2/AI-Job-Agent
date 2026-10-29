"""
Global Career Sites Loader & Seeder Service.
Manages the Excel database of top Startups and MNC career pages across:
Germany, Europe (UK, Netherlands, Ireland, France, Switzerland),
UAE (Dubai/Abu Dhabi), Saudi Arabia, Australia, New Zealand, and Philippines.

Reads, updates, and automatically seeds 'data/global_career_sites.xlsx' with
100+ verified tech startups, fintechs, and multinational companies.
"""
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.config.settings import BASE_DIR

logger = logging.getLogger(__name__)

DEFAULT_EXCEL_PATH = BASE_DIR / "data" / "global_career_sites.xlsx"

# ── Curated 100+ Verified Global Startups & MNCs in Target Regions ─────────────
SEED_COMPANIES = [
    # ── 1. GERMANY & EUROPE (Berlin, Munich, Frankfurt, London, Amsterdam, Dublin) ──
    {"company": "N26", "url": "https://n26.com/en-eu/careers", "country": "Germany", "category": "Fintech / Digital Bank", "ats": "Greenhouse"},
    {"company": "Trade Republic", "url": "https://traderepublic.com/en-de/careers", "country": "Germany", "category": "Fintech / WealthTech", "ats": "Ashby"},
    {"company": "Delivery Hero", "url": "https://careers.deliveryhero.com/global/en", "country": "Germany", "category": "Tech / Q-Commerce", "ats": "Workday"},
    {"company": "Personio", "url": "https://www.personio.com/careers/", "country": "Germany", "category": "HR Tech / SaaS", "ats": "Greenhouse"},
    {"company": "Celonis", "url": "https://www.celonis.com/careers/", "country": "Germany", "category": "Enterprise AI / Process Mining", "ats": "Greenhouse"},
    {"company": "Flix", "url": "https://www.flixbus.com/company/jobs", "country": "Germany", "category": "TravelTech / Scaleup", "ats": "Workday"},
    {"company": "Zalando", "url": "https://jobs.zalando.com/en/", "country": "Germany", "category": "E-Commerce / MNC", "ats": "Custom"},
    {"company": "Raisin", "url": "https://www.raisin.com/careers/", "country": "Germany", "category": "Fintech / Savings & Investments", "ats": "Greenhouse"},
    {"company": "Taxfix", "url": "https://taxfix.de/en/careers/", "country": "Germany", "category": "Fintech / Tax Automation", "ats": "Greenhouse"},
    {"company": "Scalable Capital", "url": "https://scalable.capital/en/careers", "country": "Germany", "category": "Fintech / Robo-Advisor", "ats": "Ashby"},
    {"company": "Billie", "url": "https://www.billie.io/en/careers", "country": "Germany", "category": "Fintech / B2B BNPL", "ats": "Greenhouse"},
    {"company": "Moss", "url": "https://www.getmoss.com/en/careers", "country": "Germany", "category": "Fintech / Corporate Cards", "ats": "Greenhouse"},
    {"company": "HelloFresh", "url": "https://careers.hellofresh.com/", "country": "Germany", "category": "FoodTech / MNC", "ats": "Greenhouse"},
    {"company": "Solaris", "url": "https://www.solarisgroup.com/en/careers/", "country": "Germany", "category": "Fintech / Banking-as-a-Service", "ats": "Greenhouse"},
    {"company": "Siemens", "url": "https://jobs.siemens.com/careers", "country": "Germany", "category": "Engineering & Finance / MNC", "ats": "Custom"},
    {"company": "Allianz", "url": "https://careers.allianz.com/en_US.html", "country": "Germany", "category": "Financial Services / Insurance", "ats": "Workday"},
    {"company": "SAP", "url": "https://jobs.sap.com/", "country": "Germany", "category": "Enterprise Software / MNC", "ats": "SuccessFactors"},
    {"company": "Deutsche Bank", "url": "https://careers.db.com/", "country": "Germany", "category": "Investment Banking / MNC", "ats": "Taleo"},
    {"company": "BMW Group", "url": "https://www.bmwgroup.jobs/de/en.html", "country": "Germany", "category": "Automotive / Corporate Finance", "ats": "Custom"},
    {"company": "Revolut", "url": "https://www.revolut.com/careers/", "country": "UK & Europe", "category": "Fintech / Global NeoBank", "ats": "Lever"},
    {"company": "Wise", "url": "https://wise.com/careers/", "country": "UK & Europe", "category": "Fintech / Cross-Border Payments", "ats": "Greenhouse"},
    {"company": "Monzo", "url": "https://monzo.com/careers/", "country": "UK & Europe", "category": "Fintech / Digital Bank", "ats": "Greenhouse"},
    {"company": "Adyen", "url": "https://careers.adyen.com/", "country": "Netherlands", "category": "Fintech / Global Payments", "ats": "Greenhouse"},
    {"company": "Klarna", "url": "https://www.klarna.com/careers/", "country": "Sweden & Europe", "category": "Fintech / BNPL", "ats": "Workday"},
    {"company": "Checkout.com", "url": "https://www.checkout.com/careers", "country": "UK & Europe", "category": "Fintech / Cloud Payments", "ats": "Greenhouse"},
    {"company": "Mollie", "url": "https://jobs.mollie.com/", "country": "Netherlands", "category": "Fintech / Payment Processing", "ats": "Greenhouse"},
    {"company": "Bunq", "url": "https://www.bunq.com/jobs", "country": "Netherlands", "category": "Fintech / NeoBank", "ats": "Greenhouse"},
    {"company": "Starling Bank", "url": "https://www.starlingbank.com/careers/", "country": "UK & Europe", "category": "Fintech / Digital Banking", "ats": "Lever"},
    {"company": "GoCardless", "url": "https://gocardless.com/about/careers/", "country": "UK & Europe", "category": "Fintech / Bank Payments", "ats": "Greenhouse"},
    {"company": "SumUp", "url": "https://www.sumup.com/en-gb/careers/", "country": "UK & Europe", "category": "Fintech / Merchant POS", "ats": "Greenhouse"},
    {"company": "Booking.com", "url": "https://careers.booking.com/", "country": "Netherlands", "category": "TravelTech / MNC", "ats": "Workday"},
    {"company": "ASML", "url": "https://www.asml.com/en/careers", "country": "Netherlands", "category": "Semiconductor / Finance", "ats": "Workday"},
    {"company": "Deliveroo", "url": "https://careers.deliveroo.co.uk/", "country": "UK & Europe", "category": "Tech / Scaleup", "ats": "Greenhouse"},
    {"company": "Qonto", "url": "https://qonto.com/en/careers", "country": "France & Europe", "category": "Fintech / Business Banking", "ats": "Lever"},

    # ── 2. UNITED ARAB EMIRATES (Dubai & Abu Dhabi) ──────────────────────────
    {"company": "Careem", "url": "https://www.careem.com/careers/", "country": "UAE", "category": "SuperApp / Tech Scaleup", "ats": "Greenhouse"},
    {"company": "Tabby", "url": "https://tabby.ai/careers", "country": "UAE", "category": "Fintech / BNPL Unicorn", "ats": "Ashby"},
    {"company": "Tamara UAE", "url": "https://tamara.co/en-ae/careers", "country": "UAE", "category": "Fintech / Shopping & Payments", "ats": "Lever"},
    {"company": "Sarwa", "url": "https://www.sarwa.co/careers", "country": "UAE", "category": "Fintech / WealthTech & Investment", "ats": "Greenhouse"},
    {"company": "Hub71", "url": "https://www.hub71.com/careers/", "country": "UAE", "category": "Tech Ecosystem / Venture", "ats": "Custom"},
    {"company": "Astra Tech", "url": "https://astratech.com/careers/", "country": "UAE", "category": "Consumer Tech / Botim SuperApp", "ats": "Custom"},
    {"company": "Bayzat", "url": "https://www.bayzat.com/careers/", "country": "UAE", "category": "Fintech / HR & Payroll", "ats": "Greenhouse"},
    {"company": "Tarabut", "url": "https://tarabut.com/careers", "country": "UAE", "category": "Fintech / Open Banking", "ats": "Greenhouse"},
    {"company": "Huspy", "url": "https://careers.huspy.com/", "country": "UAE", "category": "PropTech / Mortgages", "ats": "Ashby"},
    {"company": "Noon", "url": "https://noon.talentlyft.com/", "country": "UAE", "category": "E-Commerce / MNC", "ats": "Custom"},
    {"company": "Emirates NBD", "url": "https://www.emiratesnbd.com/en/careers", "country": "UAE", "category": "Banking & Financial Services", "ats": "Oracle Cloud"},
    {"company": "First Abu Dhabi Bank", "url": "https://www.bankfab.com/en-ae/about-fab/careers", "country": "UAE", "category": "Investment Banking / MNC", "ats": "SuccessFactors"},
    {"company": "Mashreq Bank", "url": "https://www.mashreq.com/en/uae/about-us/careers/", "country": "UAE", "category": "Digital Banking / Finance", "ats": "Workday"},
    {"company": "Majid Al Futtaim", "url": "https://careers.majidalfuttaim.com/", "country": "UAE", "category": "Conglomerate / Corporate Finance", "ats": "SuccessFactors"},
    {"company": "Chalhoub Group", "url": "https://careers.chalhoubgroup.com/", "country": "UAE", "category": "Retail & Luxury / Finance", "ats": "SmartRecruiters"},
    {"company": "Al Maryah Community Bank", "url": "https://mbank.ae/careers/", "country": "UAE", "category": "Digital Banking", "ats": "Custom"},
    {"company": "TruKKer", "url": "https://trukker.com/careers/", "country": "UAE", "category": "Logistics Tech / Scaleup", "ats": "Lever"},

    # ── 3. SAUDI ARABIA (Riyadh, Jeddah, Khobar) ──────────────────────────────
    {"company": "Tamara", "url": "https://tamara.co/en-sa/careers", "country": "Saudi Arabia", "category": "Fintech / First Saudi Unicorn", "ats": "Lever"},
    {"company": "Jahez", "url": "https://careers.jahez.net/", "country": "Saudi Arabia", "category": "Q-Commerce / Public Tech", "ats": "Custom"},
    {"company": "HungerStation", "url": "https://hungerstation.com/sa-en/careers", "country": "Saudi Arabia", "category": "Food Delivery / Tech", "ats": "Workday"},
    {"company": "STC Pay", "url": "https://www.stcpay.com.sa/careers", "country": "Saudi Arabia", "category": "Fintech / Digital Bank", "ats": "Custom"},
    {"company": "Foodics", "url": "https://www.foodics.com/careers/", "country": "Saudi Arabia", "category": "Fintech / Restaurant POS", "ats": "Greenhouse"},
    {"company": "Lean Technologies", "url": "https://www.leantech.me/careers", "country": "Saudi Arabia", "category": "Fintech / Open Banking API", "ats": "Ashby"},
    {"company": "Geidea", "url": "https://geidea.net/careers/", "country": "Saudi Arabia", "category": "Fintech / POS Payments", "ats": "Lever"},
    {"company": "D360 Bank", "url": "https://d360.com/careers", "country": "Saudi Arabia", "category": "Fintech / Sharia Digital Bank", "ats": "Greenhouse"},
    {"company": "Lendo", "url": "https://lendo.sa/careers", "country": "Saudi Arabia", "category": "Fintech / P2B Invoice Financing", "ats": "Custom"},
    {"company": "Hala", "url": "https://hala.com/careers", "country": "Saudi Arabia", "category": "Fintech / SME Financial Solutions", "ats": "Lever"},
    {"company": "Elm", "url": "https://careers.elm.sa/", "country": "Saudi Arabia", "category": "GovTech & Digital Services", "ats": "Oracle Cloud"},
    {"company": "Riyad Bank", "url": "https://www.riyadbank.com/en/about-us/careers", "country": "Saudi Arabia", "category": "Banking & Wealth Management", "ats": "SuccessFactors"},
    {"company": "Al Rajhi Bank", "url": "https://careers.alrajhibank.com.sa/", "country": "Saudi Arabia", "category": "Islamic Banking / MNC", "ats": "Taleo"},
    {"company": "Bupa Arabia", "url": "https://careers.bupa.com.sa/", "country": "Saudi Arabia", "category": "Healthcare Finance / Insurance", "ats": "SuccessFactors"},

    # ── 4. AUSTRALIA (Sydney, Melbourne, Brisbane) ───────────────────────────
    {"company": "Canva", "url": "https://www.canva.com/careers/", "country": "Australia", "category": "Design Tech / Global Unicorn", "ats": "Greenhouse"},
    {"company": "Airwallex", "url": "https://www.airwallex.com/careers", "country": "Australia", "category": "Fintech / Global Cross-Border", "ats": "Greenhouse"},
    {"company": "Atlassian", "url": "https://www.atlassian.com/company/careers", "country": "Australia", "category": "Enterprise Software / MNC", "ats": "Custom"},
    {"company": "Afterpay", "url": "https://careers.afterpay.com/", "country": "Australia", "category": "Fintech / BNPL Block", "ats": "SmartRecruiters"},
    {"company": "Judo Bank", "url": "https://www.judo.bank/careers", "country": "Australia", "category": "Challenger SME Bank", "ats": "Workday"},
    {"company": "Zip Co", "url": "https://zip.co/au/careers", "country": "Australia", "category": "Fintech / Payments", "ats": "Greenhouse"},
    {"company": "Employment Hero", "url": "https://employmenthero.com/careers/", "country": "Australia", "category": "HR Tech & Payroll / Scaleup", "ats": "Lever"},
    {"company": "SafetyCulture", "url": "https://safetyculture.com/careers/", "country": "Australia", "category": "Operations Tech / Unicorn", "ats": "Greenhouse"},
    {"company": "Culture Amp", "url": "https://www.cultureamp.com/about/careers", "country": "Australia", "category": "HR Analytics / Scaleup", "ats": "Greenhouse"},
    {"company": "Finder", "url": "https://www.finder.com.au/careers", "country": "Australia", "category": "Fintech / Comparison Platform", "ats": "Lever"},
    {"company": "Macquarie Group", "url": "https://www.macquarie.com/au/en/careers.html", "country": "Australia", "category": "Global Investment Bank", "ats": "Workday"},
    {"company": "Commonwealth Bank", "url": "https://www.commbank.com.au/about-us/careers.html", "country": "Australia", "category": "Banking / MNC", "ats": "Workday"},
    {"company": "ANZ Australia", "url": "https://www.anz.com.au/careers/", "country": "Australia", "category": "Banking & Institutional Finance", "ats": "Workday"},
    {"company": "Westpac", "url": "https://www.westpac.com.au/about-westpac/careers/", "country": "Australia", "category": "Banking / MNC", "ats": "Taleo"},
    {"company": "Superhero", "url": "https://www.superhero.com.au/careers", "country": "Australia", "category": "Fintech / Share Trading & Super", "ats": "Custom"},

    # ── 5. NEW ZEALAND (Auckland, Wellington, Christchurch) ──────────────────
    {"company": "Xero", "url": "https://www.xero.com/about/careers/", "country": "New Zealand", "category": "Fintech / Cloud Accounting", "ats": "Workday"},
    {"company": "Sharesies", "url": "https://www.sharesies.nz/careers", "country": "New Zealand", "category": "Fintech / WealthTech & Investing", "ats": "Lever"},
    {"company": "Pushpay", "url": "https://pushpay.com/careers/", "country": "New Zealand", "category": "Fintech / Non-profit Payments", "ats": "Greenhouse"},
    {"company": "Trade Me", "url": "https://www.trademe.co.nz/c/careers", "country": "New Zealand", "category": "E-Commerce & Marketplaces", "ats": "Workday"},
    {"company": "Rocket Lab", "url": "https://www.rocketlabusa.com/careers/", "country": "New Zealand & USA", "category": "Aerospace / Financial Analyst", "ats": "Greenhouse"},
    {"company": "Fisher & Paykel", "url": "https://careers.fphcare.com/", "country": "New Zealand", "category": "Healthcare / Corporate Finance", "ats": "Workday"},
    {"company": "Halter", "url": "https://www.halter.co.nz/careers", "country": "New Zealand", "category": "AgriTech / Hardware & Software", "ats": "Ashby"},
    {"company": "Vista Group", "url": "https://vistagroup.co/careers", "country": "New Zealand", "category": "Cinema Tech / Public", "ats": "Workday"},
    {"company": "ASB Bank", "url": "https://www.asb.co.nz/careers", "country": "New Zealand", "category": "Banking / Finance", "ats": "Workday"},
    {"company": "ANZ New Zealand", "url": "https://www.anz.co.nz/about-us/careers/", "country": "New Zealand", "category": "Banking / Financial Services", "ats": "Workday"},

    # ── 6. PHILIPPINES (Manila, BGC, Makati, Cebu) ───────────────────────────
    {"company": "GCash (Mynt)", "url": "https://www.gcash.com/careers", "country": "Philippines", "category": "Fintech / #1 Mobile Wallet Unicorn", "ats": "Workday"},
    {"company": "Maya", "url": "https://www.maya.ph/careers", "country": "Philippines", "category": "Fintech / Digital Bank & Payments", "ats": "SmartRecruiters"},
    {"company": "Tonik Bank", "url": "https://tonikbank.com/careers", "country": "Philippines", "category": "Fintech / Pure Digital Bank", "ats": "Lever"},
    {"company": "PayMongo", "url": "https://www.paymongo.com/careers", "country": "Philippines", "category": "Fintech / Online Payments API", "ats": "Ashby"},
    {"company": "Sprout Solutions", "url": "https://sprout.ph/careers/", "country": "Philippines", "category": "HR Tech & Payroll / SaaS", "ats": "Greenhouse"},
    {"company": "Kumu", "url": "https://www.kumu.ph/careers/", "country": "Philippines", "category": "Social Tech / Scaleup", "ats": "Lever"},
    {"company": "Coins.ph", "url": "https://coins.ph/careers", "country": "Philippines", "category": "Fintech / Digital Currency", "ats": "Greenhouse"},
    {"company": "Ayala Corporation", "url": "https://www.ayala.com/careers", "country": "Philippines", "category": "Conglomerate / Corporate Finance", "ats": "SuccessFactors"},
    {"company": "JG Summit", "url": "https://www.jgsummit.com.ph/careers", "country": "Philippines", "category": "Conglomerate / Financial Strategy", "ats": "Workday"},
    {"company": "BDO Unibank", "url": "https://www.bdo.com.ph/careers", "country": "Philippines", "category": "Banking / Largest Bank", "ats": "Custom"},
    {"company": "BPI", "url": "https://www.bpi.com.ph/about-bpi/careers", "country": "Philippines", "category": "Banking & Asset Management", "ats": "SuccessFactors"},
    {"company": "Aboitiz Equity Ventures", "url": "https://aboitiz.com/careers/", "country": "Philippines", "category": "Equity Ventures / Holding Co.", "ats": "SuccessFactors"},
]


def seed_default_excel(target_path: Optional[Path] = None) -> Path:
    """
    Creates and styles 'data/global_career_sites.xlsx' with 100+ top curated companies.
    """
    file_path = Path(target_path or DEFAULT_EXCEL_PATH)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Global Career Sites"

    headers = [
        "Company Name",
        "Career Site URL",
        "Country / Region",
        "Category",
        "ATS Type",
        "Status",
        "Applied Roles Count",
        "Last Evaluated",
        "Notes",
    ]

    ws.append(headers)

    # Styling colors
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    regular_font = Font(name="Calibri", size=10)
    border_side = Side(style="thin", color="CBD5E1")
    thin_border = Border(left=border_side, right=border_side, top=border_side, bottom=border_side)

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    # Insert seeded records
    for comp in SEED_COMPANIES:
        row_data = [
            comp["company"],
            comp["url"],
            comp["country"],
            comp["category"],
            comp["ats"],
            "PENDING",
            0,
            "",
            "Curated for Meesala Srinivas Rao (MBA Finance Fresher)",
        ]
        ws.append(row_data)

    # Style data rows and auto-fit column widths
    for row in ws.iter_rows(min_row=2, max_row=len(SEED_COMPANIES) + 1, min_col=1, max_col=len(headers)):
        for cell in row:
            cell.font = regular_font
            cell.border = thin_border
            if cell.column in [3, 4, 5, 6, 7]:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 48)

    ws.freeze_panes = "A2"
    wb.save(file_path)
    logger.info(f"✅ Created and seeded global career sites database with {len(SEED_COMPANIES)} companies at: {file_path}")
    return file_path


def load_career_sites(
    excel_path: Optional[str] = None,
    country: Optional[str] = None,
    category: Optional[str] = None,
    max_count: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Loads target career sites from the Excel workbook.
    If the file does not exist, automatically creates and seeds it.
    """
    path = Path(excel_path) if excel_path else DEFAULT_EXCEL_PATH
    if not path.exists():
        seed_default_excel(path)

    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active

    headers = [cell.value for cell in ws[1]]
    records = []

    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not row or not row[0]:
            continue

        company = str(row[0]).strip()
        url = str(row[1]).strip() if len(row) > 1 and row[1] else ""
        c_country = str(row[2]).strip() if len(row) > 2 and row[2] else ""
        c_category = str(row[3]).strip() if len(row) > 3 and row[3] else ""
        ats = str(row[4]).strip() if len(row) > 4 and row[4] else "Custom"
        status = str(row[5]).strip() if len(row) > 5 and row[5] else "PENDING"
        applied_count = int(row[6]) if len(row) > 6 and row[6] is not None and str(row[6]).isdigit() else 0
        last_eval = str(row[7]).strip() if len(row) > 7 and row[7] else ""
        notes = str(row[8]).strip() if len(row) > 8 and row[8] else ""

        # Filter by country if specified
        if country and country.lower() not in c_country.lower():
            continue

        # Filter by category if specified
        if category and category.lower() not in c_category.lower():
            continue

        records.append({
            "row_idx": row_idx,
            "company": company,
            "url": url,
            "country": c_country,
            "category": c_category,
            "ats": ats,
            "status": status,
            "applied_count": applied_count,
            "last_eval": last_eval,
            "notes": notes,
        })

        if max_count and len(records) >= max_count:
            break

    logger.info(f"📂 Loaded {len(records)} career sites from {path.name}")
    return records


def update_career_site_status(
    company_name: str,
    status: str,
    applied_increment: int = 0,
    notes: str = "",
    excel_path: Optional[str] = None,
) -> bool:
    """
    Updates the execution status and timestamp of a company record in the Excel database.
    """
    path = Path(excel_path) if excel_path else DEFAULT_EXCEL_PATH
    if not path.exists():
        return False

    try:
        wb = openpyxl.load_workbook(path)
        ws = wb.active

        updated = False
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

        for row in ws.iter_rows(min_row=2):
            cell_company = str(row[0].value or "").strip().lower()
            if cell_company == company_name.strip().lower():
                # Status col (6)
                row[5].value = status
                # Applied Roles Count col (7)
                curr_count = int(row[6].value or 0) if str(row[6].value or "").isdigit() else 0
                row[6].value = curr_count + applied_increment
                # Last Evaluated col (8)
                row[7].value = now_str
                # Notes col (9)
                if notes:
                    row[8].value = notes[:100]
                updated = True
                break

        if updated:
            wb.save(path)
            return True
        return False
    except Exception as e:
        logger.warning(f"Note updating career site status for '{company_name}': {e}")
        return False
