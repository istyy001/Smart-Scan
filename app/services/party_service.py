"""
Smart Scan Party & Customer Management Service
Handles customer alias normalization, phonetic/spelling deduplication, and party merging.
"""
from typing import Optional, List, Dict
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Customer, CustomerAlias, SalesEntry


def normalize_customer_name(raw_name: str, db: Session) -> str:
    """
    Resolve a customer name to its canonical master name via CustomerAlias mapping.
    If no alias exists, checks existing Customer records for case-insensitive match.
    """
    if not raw_name:
        return ""
    cleaned = raw_name.strip()
    if not cleaned:
        return ""

    # Rule: There is no party named "Rim" - handwriting that looks like "Rim" is "R.M"
    lower_cleaned = cleaned.lower()
    if lower_cleaned in ["rim", "rm"]:
        cleaned = "R.M"
    elif lower_cleaned.startswith("rim "):
        cleaned = "R.M " + cleaned[4:].strip()
    elif lower_cleaned.startswith("rm "):
        cleaned = "R.M " + cleaned[3:].strip()

    # 1. Check CustomerAlias table
    alias = db.query(CustomerAlias).filter(
        func.lower(CustomerAlias.alias_name) == cleaned.lower()
    ).first()
    if alias:
        return alias.canonical_name

    # 2. Check existing Customer records for exact or case-insensitive match
    existing_customer = db.query(Customer).filter(
        func.lower(Customer.name) == cleaned.lower()
    ).first()
    if existing_customer:
        return existing_customer.name

    return cleaned


def get_all_canonical_customers(db: Session) -> List[Customer]:
    """Return all master Customer entities ordered alphabetically."""
    return db.query(Customer).order_by(Customer.name).all()


def get_customer_aliases_map(db: Session) -> Dict[str, str]:
    """Return dictionary mapping lowercased alias names to canonical names."""
    aliases = db.query(CustomerAlias).all()
    return {a.alias_name.lower(): a.canonical_name for a in aliases}


def merge_customers(db: Session, source_name: str, target_name: str) -> dict:
    """
    Consolidate source_name party into target_name party:
    1. Updates all historical SalesEntry records to target_name & target_customer.id.
    2. Records source_name as an alias of target_name in CustomerAlias.
    3. Remaps any previous aliases that pointed to source_name to point to target_name.
    4. Deletes the duplicate Customer record for source_name.
    5. Returns summary of updated records.
    """
    src = (source_name or "").strip()
    tgt = (target_name or "").strip()

    if not src:
        raise ValueError("Source party name (to be merged) is required.")
    if not tgt:
        raise ValueError("Target master party name (to keep) is required.")
    if src.lower() == tgt.lower():
        raise ValueError("Source and target party names cannot be identical.")

    # 1. Retrieve or create target customer
    target_customer = db.query(Customer).filter(
        func.lower(Customer.name) == tgt.lower()
    ).first()

    source_customer = db.query(Customer).filter(
        func.lower(Customer.name) == src.lower()
    ).first()

    if not target_customer:
        target_customer = Customer(
            name=tgt,
            address=source_customer.address if source_customer else "",
            ledger_page=source_customer.ledger_page if source_customer else ""
        )
        db.add(target_customer)
        db.flush()
    else:
        # If target has no address but source does, inherit it
        if not target_customer.address and source_customer and source_customer.address:
            target_customer.address = source_customer.address

    # 2. Re-link SalesEntry records
    src_id = source_customer.id if source_customer else None

    # Query entries where customer_name matches src (case-insensitive) OR customer_id matches src_id
    entries_query = db.query(SalesEntry).filter(
        (func.lower(SalesEntry.customer_name) == src.lower()) |
        (SalesEntry.customer_id == src_id if src_id else False)
    )
    entries_to_update = entries_query.all()
    updated_count = len(entries_to_update)

    for entry in entries_to_update:
        entry.customer = target_customer
        entry.customer_name = target_customer.name
        entry.customer_id = target_customer.id
        if not entry.address and target_customer.address:
            entry.address = target_customer.address

    # 3. Create or update CustomerAlias for source_name
    existing_alias = db.query(CustomerAlias).filter(
        func.lower(CustomerAlias.alias_name) == src.lower()
    ).first()

    if existing_alias:
        existing_alias.canonical_name = target_customer.name
        existing_alias.customer_id = target_customer.id
    else:
        new_alias = CustomerAlias(
            alias_name=src,
            canonical_name=target_customer.name,
            customer_id=target_customer.id
        )
        db.add(new_alias)

    # 4. Cascade existing aliases that were pointing to src -> now point to target_customer
    db.query(CustomerAlias).filter(
        func.lower(CustomerAlias.canonical_name) == src.lower()
    ).update(
        {
            "canonical_name": target_customer.name,
            "customer_id": target_customer.id
        },
        synchronize_session=False
    )

    # 5. Remove source Customer entity if it exists
    if source_customer:
        source_customer.entries = []
        db.flush()
        db.delete(source_customer)


    db.commit()

    return {
        "success": True,
        "updated_count": updated_count,
        "source_name": src,
        "target_name": target_customer.name,
        "message": f"Successfully consolidated '{src}' into '{target_customer.name}'. Re-linked {updated_count} sales entries."
    }


CANONICAL_PARTIES = [
    {
        "name": "Cash Sale (Factory)",
        "address": "Factory",
        "ledger_page": "own",
        "aliases": ["cash", "cash sale", "নগদ", "factory sale"]
    },
    {
        "name": "R.M Green Flare",
        "address": "Shibrampur",
        "ledger_page": "R",
        "aliases": ["rm green flare", "rim green flare", "r.m green flexe", "green flare"]
    },
    {
        "name": "R.M Politech",
        "address": "Shibchar / Shibrampur",
        "ledger_page": "M",
        "aliases": ["rm politech", "rim politech", "r.m polytech", "rm polytech", "rim polytech", "politech", "kim politics"]
    },
    {
        "name": "Akij Jute Mills",
        "address": "Mukshedpur",
        "ledger_page": "own",
        "aliases": ["akij mills", "akij jute", "akij"]
    },
    {
        "name": "Sheikh Imran",
        "address": "Bhanga",
        "ledger_page": "R",
        "aliases": ["sk imran", "imran", "sheik imran"]
    },
    {
        "name": "Kashem Manzil",
        "address": "Faridpur",
        "ledger_page": "M",
        "aliases": ["kazim monzil", "kasem manzil", "kashem monzil", "kazem manzil"]
    },
    {
        "name": "C.K. E.E",
        "address": "Magura",
        "ledger_page": "M",
        "aliases": ["c.r. e.e", "cr ee", "ck ee", "c.k.ee", "c.r.ee"]
    },
    {
        "name": "Professor Babul",
        "address": "Faridpur",
        "ledger_page": "M",
        "aliases": ["prof babul", "babul"]
    },
    {
        "name": "Dr. Parvez Sazzat",
        "address": "Faridpur",
        "ledger_page": "R",
        "aliases": ["parvez sazzat", "dr parvez", "dr. parvez"]
    },
    {
        "name": "Unimass / Seraj",
        "address": "Gulshan, Dhaka",
        "ledger_page": "M",
        "aliases": ["unimass seraj", "seraj"]
    },
    {
        "name": "Unimass / Mannan & Co",
        "address": "Gulshan, Dhaka",
        "ledger_page": "M",
        "aliases": ["unimass mannan", "mannan & co"]
    },
    {
        "name": "Kabir Hossain",
        "address": "Kashiani",
        "ledger_page": "M",
        "aliases": ["kabir"]
    },
    {
        "name": "Ziya Haider",
        "address": "Faridpur",
        "ledger_page": "M",
        "aliases": ["ziya", "zia haider"]
    },
    {
        "name": "Salim",
        "address": "Faridpur",
        "ledger_page": "own",
        "aliases": ["md salim", "md. salim"]
    },
    {
        "name": "Rahim",
        "address": "Faridpur",
        "ledger_page": "own",
        "aliases": ["rahim store", "abdur rahim"]
    },
    {
        "name": "Morshed",
        "address": "Faridpur",
        "ledger_page": "own",
        "aliases": []
    },
    {
        "name": "Ab. Mannan",
        "address": "Faridpur",
        "ledger_page": "M",
        "aliases": ["abdul mannan"]
    },
    {
        "name": "M.R.A",
        "address": "Faridpur",
        "ledger_page": "own",
        "aliases": ["mra"]
    },
    {
        "name": "Boromolla-12",
        "address": "Faridpur",
        "ledger_page": "own",
        "aliases": ["boromolla", "doronmola-12"]
    },
    {
        "name": "Desco",
        "address": "Faridpur",
        "ledger_page": "own",
        "aliases": []
    }
]


def seed_canonical_parties(db: Session, overwrite: bool = False):
    """
    Seed canonical customers and alias mappings into the database.
    If overwrite is True, clears existing customer/alias data first.
    """
    if overwrite:
        db.query(CustomerAlias).delete()
        db.query(Customer).delete()
        db.commit()

    for p in CANONICAL_PARTIES:
        existing = db.query(Customer).filter(func.lower(Customer.name) == p["name"].lower()).first()
        if not existing:
            cust = Customer(
                name=p["name"],
                address=p.get("address", ""),
                ledger_page=p.get("ledger_page", "")
            )
            db.add(cust)
            db.flush()
        else:
            cust = existing
            if not cust.address and p.get("address"):
                cust.address = p["address"]
            if not cust.ledger_page and p.get("ledger_page"):
                cust.ledger_page = p["ledger_page"]

        for alias_str in p.get("aliases", []):
            existing_alias = db.query(CustomerAlias).filter(
                func.lower(CustomerAlias.alias_name) == alias_str.lower()
            ).first()
            if not existing_alias:
                alias_obj = CustomerAlias(
                    alias_name=alias_str,
                    canonical_name=cust.name,
                    customer_id=cust.id
                )
                db.add(alias_obj)

    db.commit()


def delete_customer(db: Session, customer_id: int) -> dict:
    """
    Delete a customer entity and its aliases. Unlinks linked sales entries.
    """
    cust = db.query(Customer).filter(Customer.id == customer_id).first()
    if not cust:
        raise ValueError(f"Customer ID {customer_id} not found.")

    name = cust.name
    # Unlink any existing sales entries
    db.query(SalesEntry).filter(SalesEntry.customer_id == customer_id).update(
        {"customer_id": None},
        synchronize_session=False
    )
    # Delete aliases
    db.query(CustomerAlias).filter(CustomerAlias.customer_id == customer_id).delete(
        synchronize_session=False
    )
    db.delete(cust)
    db.commit()
    return {"success": True, "message": f"Customer '{name}' deleted successfully."}

