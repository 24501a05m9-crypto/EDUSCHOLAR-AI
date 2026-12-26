"""
Idempotent seed script for initial scholarship source registry entries.

All entries are inserted with verification_status="UNVERIFIED" and
collection_method="MANUAL_IMPORT". An administrator must verify each live URL,
terms of use, and official API/RSS availability before enabling any collection.

Usage (from backend/):
    .\\.venv\\Scripts\\python.exe scripts/seed_sources.py
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.db.mongodb import database
from app.repositories.source_repository import create_source

INITIAL_SOURCES = [
    {
        "name": "National Scholarship Portal (NSP)",
        "official_url": "https://scholarships.gov.in",
        "organization": "Ministry of Electronics and Information Technology, Government of India",
        "category": "CENTRAL_GOVERNMENT",
        "state": None,
        "description": "Central portal hosting central, UGC/AICTE, and selected state government scholarships.",
        "collection_method": "MANUAL_IMPORT",
        "status": "ACTIVE",
        "verification_status": "UNVERIFIED",
        "admin_notes": "Initial seed entry. Verify live URL and official API/feed availability before enabling collection.",
    },
    {
        "name": "AICTE Scholarship Schemes",
        "official_url": "https://www.aicte-india.org/schemes/students-development-schemes",
        "organization": "All India Council for Technical Education (AICTE)",
        "category": "CENTRAL_GOVERNMENT",
        "state": None,
        "description": "AICTE student development and technical education scholarship schemes.",
        "collection_method": "MANUAL_IMPORT",
        "status": "ACTIVE",
        "verification_status": "UNVERIFIED",
        "admin_notes": "Initial seed entry. Verify live URL and collection permissions manually.",
    },
    {
        "name": "UGC Scholarships and Fellowships",
        "official_url": "https://www.ugc.gov.in",
        "organization": "University Grants Commission (UGC)",
        "category": "CENTRAL_GOVERNMENT",
        "state": None,
        "description": "Higher education scholarships and fellowships administered by UGC.",
        "collection_method": "MANUAL_IMPORT",
        "status": "ACTIVE",
        "verification_status": "UNVERIFIED",
        "admin_notes": "Initial seed entry. Confirm exact scholarship listing page and permitted access method.",
    },
    {
        "name": "myScheme Portal",
        "official_url": "https://www.myscheme.gov.in",
        "organization": "Digital India Corporation, Government of India",
        "category": "CENTRAL_GOVERNMENT",
        "state": None,
        "description": "Unified government scheme discovery portal covering central and state schemes including scholarships.",
        "collection_method": "MANUAL_IMPORT",
        "status": "ACTIVE",
        "verification_status": "UNVERIFIED",
        "admin_notes": "Initial seed entry. Check official API availability and terms before enabling automated access.",
    },
]


def seed() -> None:
    print(f"Target database: {database.name}")
    inserted = 0
    skipped = 0
    for entry in INITIAL_SOURCES:
        result = create_source(entry)
        if isinstance(result, str):
            skipped += 1
            print(f"SKIP ({result}): {entry['name']}")
        else:
            inserted += 1
            print(f"INSERTED (UNVERIFIED): {entry['name']}")
    print(f"Done. Inserted={inserted}, Skipped={skipped}")


if __name__ == "__main__":
    seed()
