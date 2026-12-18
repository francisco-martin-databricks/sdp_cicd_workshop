"""
Synthetic healthcare price-transparency data generator.

Writes four landing feeds to a Unity Catalog volume, shaped like the public
CMS Transparency in Coverage (TiC) machine-readable files:

  rates/                    negotiated rates, one JSON line per in-network item
                            (nested `negotiated_rates` array), one file per payer
  plans/                    reporting plans per payer (table-of-contents style)
  providers_cdc/            provider directory change feed (UPSERT / DELETE)
  reference/billing_codes/  billing code reference (CSV)

Every batch is one monthly publication. The same seed + batch always produces
the same files, so rehearsals and live runs show identical numbers.

All data is synthetic:
  * payer, plan, provider and organization names are invented
  * NPIs start with 9 (real NPIs start with 1 or 2), TINs start with 00-
  * billing code descriptions are generic wording written for this project

Run as a job task (see resources/data_generator.job.yml) or locally:
  python generate_data.py --local_dir /tmp/landing --mode reset
"""

import argparse
import csv
import io
import json
import os
import re
import random
import shutil
from datetime import date, datetime, timedelta

# --------------------------------------------------------------------------
# Reference data (synthetic)
# --------------------------------------------------------------------------

# (billing_code_type, billing_code, description, category, typical_min, typical_max)
BILLING_CODES = [
    # Office visits
    ("CPT", "99202", "New patient office visit, straightforward", "Office Visit", 70, 140),
    ("CPT", "99203", "New patient office visit, low complexity", "Office Visit", 100, 190),
    ("CPT", "99204", "New patient office visit, moderate complexity", "Office Visit", 150, 280),
    ("CPT", "99205", "New patient office visit, high complexity", "Office Visit", 200, 360),
    ("CPT", "99211", "Established patient visit, minimal", "Office Visit", 20, 50),
    ("CPT", "99212", "Established patient visit, straightforward", "Office Visit", 50, 110),
    ("CPT", "99213", "Established patient visit, low complexity", "Office Visit", 80, 170),
    ("CPT", "99214", "Established patient visit, moderate complexity", "Office Visit", 120, 240),
    ("CPT", "99215", "Established patient visit, high complexity", "Office Visit", 170, 320),
    # Preventive
    ("CPT", "99385", "Preventive visit, new patient, age 18-39", "Preventive", 120, 250),
    ("CPT", "99386", "Preventive visit, new patient, age 40-64", "Preventive", 140, 280),
    ("CPT", "99395", "Preventive visit, established patient, age 18-39", "Preventive", 110, 230),
    ("CPT", "99396", "Preventive visit, established patient, age 40-64", "Preventive", 130, 260),
    ("HCPCS", "G0438", "Annual wellness visit, initial", "Preventive", 130, 260),
    ("HCPCS", "G0439", "Annual wellness visit, subsequent", "Preventive", 90, 190),
    # Imaging
    ("CPT", "70450", "CT scan of head, without contrast", "Imaging", 150, 900),
    ("CPT", "70553", "MRI of brain, with and without contrast", "Imaging", 500, 2500),
    ("CPT", "71046", "Chest X-ray, two views", "Imaging", 30, 150),
    ("CPT", "72148", "MRI of lower spine, without contrast", "Imaging", 350, 1800),
    ("CPT", "73721", "MRI of knee, without contrast", "Imaging", 350, 1700),
    ("CPT", "74177", "CT scan of abdomen and pelvis, with contrast", "Imaging", 300, 2000),
    ("CPT", "76700", "Ultrasound of abdomen, complete", "Imaging", 120, 600),
    ("CPT", "77067", "Screening mammogram, both breasts", "Imaging", 100, 350),
    # Lab
    ("CPT", "80048", "Basic metabolic blood panel", "Lab", 8, 60),
    ("CPT", "80053", "Comprehensive metabolic blood panel", "Lab", 10, 80),
    ("CPT", "80061", "Cholesterol (lipid) panel", "Lab", 12, 90),
    ("CPT", "83036", "Hemoglobin A1c test", "Lab", 10, 70),
    ("CPT", "84443", "Thyroid stimulating hormone test", "Lab", 15, 90),
    ("CPT", "85025", "Complete blood count with differential", "Lab", 8, 60),
    ("CPT", "81001", "Urinalysis with microscopy", "Lab", 4, 35),
    ("CPT", "87086", "Urine culture, colony count", "Lab", 10, 60),
    ("CPT", "82306", "Vitamin D level test", "Lab", 25, 150),
    # Surgery and procedures
    ("CPT", "27447", "Total knee replacement", "Surgery", 15000, 40000),
    ("CPT", "27130", "Total hip replacement", "Surgery", 15000, 40000),
    ("CPT", "29881", "Knee arthroscopy with meniscus repair", "Surgery", 2500, 9000),
    ("CPT", "47562", "Laparoscopic gallbladder removal", "Surgery", 4000, 14000),
    ("CPT", "49505", "Inguinal hernia repair", "Surgery", 2500, 9000),
    ("CPT", "66984", "Cataract removal with lens implant", "Surgery", 1500, 5000),
    ("CPT", "45378", "Diagnostic colonoscopy", "Surgery", 800, 3500),
    ("CPT", "43239", "Upper GI endoscopy with biopsy", "Surgery", 900, 3800),
    ("CPT", "63030", "Lower back disc surgery (laminotomy)", "Surgery", 6000, 22000),
    ("HCPCS", "G0121", "Screening colonoscopy, average risk", "Surgery", 700, 3000),
    # Anesthesia
    ("CPT", "00142", "Anesthesia for eye lens surgery", "Anesthesia", 200, 900),
    ("CPT", "00790", "Anesthesia for upper abdominal laparoscopy", "Anesthesia", 500, 2000),
    ("CPT", "00810", "Anesthesia for lower intestinal endoscopy", "Anesthesia", 250, 1000),
    ("CPT", "01402", "Anesthesia for knee replacement", "Anesthesia", 600, 2500),
    # Behavioral health
    ("CPT", "90791", "Psychiatric diagnostic evaluation", "Behavioral Health", 120, 300),
    ("CPT", "90832", "Psychotherapy, 30 minutes", "Behavioral Health", 60, 130),
    ("CPT", "90834", "Psychotherapy, 45 minutes", "Behavioral Health", 80, 170),
    ("CPT", "90837", "Psychotherapy, 60 minutes", "Behavioral Health", 100, 220),
    ("CPT", "90847", "Family psychotherapy with patient", "Behavioral Health", 90, 200),
    ("CPT", "90853", "Group psychotherapy", "Behavioral Health", 25, 80),
    # Physical therapy
    ("CPT", "97110", "Therapeutic exercise, 15 minutes", "Physical Therapy", 25, 70),
    ("CPT", "97112", "Neuromuscular re-education, 15 minutes", "Physical Therapy", 28, 72),
    ("CPT", "97140", "Manual therapy, 15 minutes", "Physical Therapy", 25, 65),
    ("CPT", "97161", "Physical therapy evaluation, low complexity", "Physical Therapy", 70, 160),
    ("CPT", "97530", "Therapeutic activities, 15 minutes", "Physical Therapy", 28, 75),
    # Drugs and injections
    ("HCPCS", "J0696", "Antibiotic injection (ceftriaxone), 250 mg", "Drugs & Injections", 3, 25),
    ("HCPCS", "J1885", "Pain relief injection (ketorolac), 15 mg", "Drugs & Injections", 2, 15),
    ("HCPCS", "J3301", "Steroid injection (triamcinolone), 10 mg", "Drugs & Injections", 3, 20),
    # Durable medical equipment
    ("HCPCS", "E0601", "CPAP device, monthly rental", "Durable Medical Equipment", 40, 180),
    ("HCPCS", "A4253", "Blood glucose test strips, box of 50", "Durable Medical Equipment", 15, 60),
]

# Provider specialties that can bill each category
CATEGORY_SPECIALTIES = {
    "Office Visit": ["Family Medicine", "Internal Medicine", "Pediatrics", "Cardiology", "Orthopedic Surgery"],
    "Preventive": ["Family Medicine", "Internal Medicine", "Pediatrics"],
    "Imaging": ["Radiology", "Imaging Center", "Hospital"],
    "Lab": ["Clinical Laboratory", "Hospital"],
    "Surgery": ["Orthopedic Surgery", "General Surgery", "Gastroenterology", "Ophthalmology",
                "Ambulatory Surgery Center", "Hospital"],
    "Anesthesia": ["Anesthesiology"],
    "Behavioral Health": ["Behavioral Health", "Psychiatry"],
    "Physical Therapy": ["Physical Therapy"],
    "Drugs & Injections": ["Family Medicine", "Internal Medicine", "Orthopedic Surgery", "Hospital"],
    "Durable Medical Equipment": ["Medical Equipment Supplier"],
}

CATEGORY_SETTING = {
    "Office Visit": "office", "Preventive": "office", "Imaging": "outpatient", "Lab": "outpatient",
    "Surgery": "outpatient", "Anesthesia": "outpatient", "Behavioral Health": "office",
    "Physical Therapy": "office", "Drugs & Injections": "office", "Durable Medical Equipment": "home",
}

# (specialty, weight, is_organization, credential)
SPECIALTIES = [
    ("Family Medicine", 14, False, "MD"), ("Internal Medicine", 12, False, "MD"),
    ("Pediatrics", 7, False, "MD"), ("Cardiology", 5, False, "MD"),
    ("Orthopedic Surgery", 6, False, "MD"), ("General Surgery", 4, False, "MD"),
    ("Gastroenterology", 4, False, "MD"), ("Ophthalmology", 3, False, "MD"),
    ("Radiology", 6, False, "MD"), ("Anesthesiology", 6, False, "MD"),
    ("Behavioral Health", 8, False, "LCSW"), ("Psychiatry", 4, False, "MD"),
    ("Physical Therapy", 6, False, "PT"),
    ("Hospital", 3, True, None), ("Ambulatory Surgery Center", 3, True, None),
    ("Imaging Center", 3, True, None), ("Clinical Laboratory", 3, True, None),
    ("Medical Equipment Supplier", 3, True, None),
]

PAYER_NAMES = [
    "Aldermoor Health Plan", "Brightwater Benefits", "Cobalt Ridge Health", "Driftwood Mutual Health",
    "Elmstead Health Alliance", "Foxglove Care Plans", "Granite Hollow Health", "Heronmere Health",
]
PLAN_PRODUCTS = ["PPO", "HMO", "EPO", "POS"]
PLAN_TIERS = ["Gold", "Silver", "Bronze", "Platinum"]
NETWORK_WORDS = ["Select", "Choice", "Open Access", "Value", "Premier", "Community"]

CITIES = [
    ("Denver", "CO"), ("Austin", "TX"), ("Columbus", "OH"), ("Raleigh", "NC"), ("Phoenix", "AZ"),
    ("Nashville", "TN"), ("Portland", "OR"), ("Tampa", "FL"), ("Minneapolis", "MN"),
    ("Sacramento", "CA"), ("Atlanta", "GA"), ("Kansas City", "MO"),
]
FIRST_NAMES = ["Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Avery", "Quinn", "Jamie", "Drew",
               "Robin", "Sam", "Cameron", "Reese", "Hayden", "Parker", "Emerson", "Rowan", "Sage", "Blake"]
LAST_NAMES = ["Rivera", "Chen", "Patel", "Okafor", "Nguyen", "Garcia", "Kowalski", "Haddad", "Silva",
              "Johansson", "Moreau", "Tanaka", "Murphy", "Fischer", "Santos", "Kim", "Novak", "Reyes",
              "Abbott", "Lindqvist"]
ORG_WORDS = ["Summit", "Riverside", "Lakeview", "Pinecrest", "Northgate", "Valley", "Harbor", "Meadow",
             "Clearwater", "Oakridge"]
ORG_SUFFIX = {
    "Hospital": "Regional Hospital", "Ambulatory Surgery Center": "Surgery Center",
    "Imaging Center": "Imaging", "Clinical Laboratory": "Diagnostics Lab",
    "Medical Equipment Supplier": "Home Medical Supply",
}

ISSUE_TYPES = ["zero_or_negative_rate", "invalid_npi", "invalid_billing_code", "expired_rate", "placeholder_rate"]


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def rng_for(seed, batch, feed):
    return random.Random(f"{seed}-{batch}-{feed}")


def publication_date(start_month, batch):
    year, month = (int(x) for x in start_month.split("-"))
    month_index = (year * 12 + month - 1) + (batch - 1)
    return date(month_index // 12, month_index % 12 + 1, 1)


def new_npi(rng, used):
    while True:
        npi = "9" + "".join(str(rng.randint(0, 9)) for _ in range(9))
        if npi not in used:
            used.add(npi)
            return npi


def new_tin(rng):
    return f"00-{rng.randint(1000000, 9999999)}"


# --------------------------------------------------------------------------
# World state (rebuilt deterministically from batch 1 to N)
# --------------------------------------------------------------------------

class World:
    def __init__(self, args):
        self.args = args
        self.used_npis = set()
        self.codes = {}       # billing_code -> dict
        self.plans = {}       # plan_id -> dict
        self.providers = {}   # npi -> dict (active only)
        self.rates = {}       # (plan_id, billing_code, npi) -> dict
        self.payers = []      # list of dicts
        self.groups = []      # (organization_name, tin, city, state)

    # ---- batch 1 -------------------------------------------------------
    def initialize(self, pub):
        a = self.args
        rng = rng_for(a.seed, 1, "world")

        for code_type, code, desc, cat, lo, hi in BILLING_CODES:
            self.codes[code] = dict(billing_code_type=code_type, billing_code=code, description=desc,
                                    category=cat, typical_min_rate=float(lo), typical_max_rate=float(hi),
                                    effective_date=pub.isoformat())

        multipliers = [0.86, 0.95, 1.04, 1.13, 1.24, 0.91, 1.08, 1.18]
        rng.shuffle(multipliers)
        for i in range(a.num_payers):
            payer_id = f"P{i + 1:03d}"
            name = PAYER_NAMES[i % len(PAYER_NAMES)]
            self.payers.append(dict(payer_id=payer_id, name=name, multiplier=multipliers[i % len(multipliers)]))
            short = name.split()[0]
            for j in range(a.plans_per_payer):
                plan_id = f"{payer_id}-PL{j + 1:02d}"
                self.plans[plan_id] = dict(
                    payer_id=payer_id, reporting_entity_name=name, plan_id=plan_id,
                    plan_name=f"{short} {PLAN_TIERS[j % len(PLAN_TIERS)]} {PLAN_PRODUCTS[(i + j) % len(PLAN_PRODUCTS)]}",
                    plan_id_type="HIOS" if j % 2 == 0 else "EIN",
                    plan_market_type="group" if j % 3 != 2 else "individual",
                    network_name=f"{short} {NETWORK_WORDS[(i + j) % len(NETWORK_WORDS)]} Network",
                )

        group_suffixes = ["Medical Group", "Physicians", "Health Partners", "Clinic"]
        for k in range(40):
            city, state = CITIES[k % len(CITIES)]
            name = f"{ORG_WORDS[k % len(ORG_WORDS)]} {group_suffixes[k // len(ORG_WORDS) % len(group_suffixes)]}"
            self.groups.append((name, new_tin(rng), city, state))

        for _ in range(a.num_providers):
            self._add_provider(rng)

        for plan_id in self.plans:
            self._add_plan_rates(rng, plan_id, pub)

    def _add_provider(self, rng):
        names = [s[0] for s in SPECIALTIES]
        weights = [s[1] for s in SPECIALTIES]
        specialty = rng.choices(names, weights=weights)[0]
        _, _, is_org, credential = next(s for s in SPECIALTIES if s[0] == specialty)
        npi = new_npi(rng, self.used_npis)
        if is_org:
            city, state = rng.choice(CITIES)
            org = f"{rng.choice(ORG_WORDS)} {ORG_SUFFIX[specialty]}"
            rec = dict(npi=npi, provider_name=org, provider_type="organization", specialty=specialty,
                       organization_name=org, tin=new_tin(rng), city=city, state=state)
        else:
            org, tin, city, state = rng.choice(self.groups)
            rec = dict(npi=npi, provider_name=f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}, {credential}",
                       provider_type="individual", specialty=specialty, organization_name=org, tin=tin,
                       city=city, state=state)
        rec["zip"] = f"{rng.randint(10000, 99999)}"
        rec["provider_multiplier"] = round(rng.uniform(0.9, 1.15), 3)
        self.providers[npi] = rec
        return rec

    def _eligible(self, category):
        allowed = set(CATEGORY_SPECIALTIES[category])
        return sorted(n for n, p in self.providers.items() if p["specialty"] in allowed)

    def _new_rate(self, rng, plan_id, code, npi, pub):
        c, p = self.codes[code], self.providers[npi]
        payer = next(x for x in self.payers if x["payer_id"] == self.plans[plan_id]["payer_id"])
        institutional = p["specialty"] in ("Hospital", "Ambulatory Surgery Center")
        value = rng.uniform(c["typical_min_rate"], c["typical_max_rate"])
        value *= payer["multiplier"] * p["provider_multiplier"] * (1.3 if institutional else 1.0)
        expiration = "9999-12-31" if rng.random() < 0.8 else date(pub.year + rng.choice([1, 2]), 12, 31).isoformat()
        return dict(negotiated_rate=round(value, 2),
                    negotiated_type="negotiated" if rng.random() < 0.85 else "fee schedule",
                    billing_class="institutional" if institutional else "professional",
                    service_setting="inpatient" if (institutional and c["category"] == "Surgery" and rng.random() < 0.4)
                    else CATEGORY_SETTING[c["category"]],
                    expiration_date=expiration)

    def _add_plan_rates(self, rng, plan_id, pub):
        a = self.args
        codes = sorted(self.codes)
        chosen = rng.sample(codes, min(a.codes_per_plan, len(codes)))
        for code in sorted(chosen):
            pool = self._eligible(self.codes[code]["category"])
            if not pool:
                continue
            k = min(len(pool), rng.randint(a.min_rates_per_code, a.max_rates_per_code))
            for npi in rng.sample(pool, k):
                self.rates[(plan_id, code, npi)] = self._new_rate(rng, plan_id, code, npi, pub)

    # ---- batch N > 1 ---------------------------------------------------
    def advance(self, batch, pub):
        """Apply one month of changes. Returns the change records for this batch."""
        a = self.args
        rng = rng_for(a.seed, batch, "changes")

        # Billing code reference: a few typical ranges are updated each month
        code_changes = []
        for code in rng.sample(sorted(self.codes), 3):
            c = self.codes[code]
            bump = rng.uniform(1.03, 1.08)
            c["typical_min_rate"] = round(c["typical_min_rate"] * bump, 2)
            c["typical_max_rate"] = round(c["typical_max_rate"] * bump, 2)
            c["effective_date"] = pub.isoformat()
            code_changes.append(dict(c))

        # Plans: one or two plans change name, network or market type
        for plan_id in rng.sample(sorted(self.plans), rng.randint(1, 2)):
            plan = self.plans[plan_id]
            change = rng.choice(["network", "rename", "market"])
            if change == "network":
                short = plan["reporting_entity_name"].split()[0]
                current = plan["network_name"]
                options = [w for w in NETWORK_WORDS if f" {w} " not in f" {current} "]
                plan["network_name"] = f"{short} {rng.choice(options)} Network"
            elif change == "rename":
                plan["plan_name"] = plan["plan_name"] + " Plus" if not plan["plan_name"].endswith("Plus") \
                    else plan["plan_name"].replace(" Plus", " Advantage")
            else:
                plan["plan_market_type"] = "individual" if plan["plan_market_type"] == "group" else "group"

        # Providers: ~60% updates, ~30% inserts, ~10% deletes
        n = a.provider_changes_per_batch
        n_upd, n_ins = round(n * 0.6), round(n * 0.3)
        n_del = n - n_upd - n_ins
        active = sorted(self.providers)
        touched = rng.sample(active, n_upd + n_del)
        provider_changes = []
        for npi in touched[:n_upd]:
            p = self.providers[npi]
            change = rng.choice(["relocate", "organization", "specialty"])
            if change == "relocate" or p["provider_type"] == "organization":
                p["city"], p["state"] = rng.choice([c for c in CITIES if c[1] != p["state"]])
                p["zip"] = f"{rng.randint(10000, 99999)}"
            elif change == "organization":
                p["organization_name"], p["tin"], p["city"], p["state"] = rng.choice(self.groups)
            else:
                related = {"Family Medicine": "Internal Medicine", "Internal Medicine": "Family Medicine",
                           "Behavioral Health": "Psychiatry", "Psychiatry": "Behavioral Health",
                           "General Surgery": "Gastroenterology", "Gastroenterology": "General Surgery"}
                if p["specialty"] in related:
                    p["specialty"] = related[p["specialty"]]
                else:
                    p["city"], p["state"] = rng.choice([c for c in CITIES if c[1] != p["state"]])
            provider_changes.append(("UPSERT", dict(p)))
        for npi in touched[n_upd:]:
            provider_changes.append(("DELETE", dict(self.providers.pop(npi))))
            for key in [k for k in self.rates if k[2] == npi]:
                del self.rates[key]
        new_providers = [self._add_provider(rng) for _ in range(n_ins)]
        for p in new_providers:
            provider_changes.append(("UPSERT", dict(p)))

        # Rates: renegotiations, dropped rates, and new rates for new providers
        keys = sorted(self.rates)
        for key in rng.sample(keys, round(len(keys) * 0.08)):
            r = self.rates[key]
            r["negotiated_rate"] = round(r["negotiated_rate"] * rng.uniform(0.95, 1.08), 2)
        for key in rng.sample(keys, round(len(keys) * 0.02)):
            self.rates.pop(key, None)
        plan_ids = sorted(self.plans)
        for p in new_providers:
            cat_codes = sorted(c for c, v in self.codes.items()
                               if p["specialty"] in CATEGORY_SPECIALTIES[v["category"]])
            for code in rng.sample(cat_codes, min(3, len(cat_codes))):
                for plan_id in rng.sample(plan_ids, 2):
                    self.rates[(plan_id, code, p["npi"])] = self._new_rate(rng, plan_id, code, p["npi"], pub)

        return code_changes, provider_changes


# --------------------------------------------------------------------------
# Output builders
# --------------------------------------------------------------------------

def build_rate_items(world, batch, pub):
    """Return {payer_id: [in-network item dicts]} with injected data quality issues."""
    a = world.args
    rng = rng_for(a.seed, batch, "issues")
    pub_s = pub.isoformat()

    # Flatten to rate rows first so issues can be injected per exploded row
    rows = []
    for (plan_id, code, npi), r in sorted(world.rates.items()):
        rows.append(dict(plan_id=plan_id, billing_code=code, npi=npi, orig_npi=npi, **r))

    n_bad = round(len(rows) * a.bad_record_pct / 100.0)
    counts = {t: 0 for t in ISSUE_TYPES}
    per_type = {t: n_bad // len(ISSUE_TYPES) + (1 if i < n_bad % len(ISSUE_TYPES) else 0)
                for i, t in enumerate(ISSUE_TYPES)}

    # Row-level issues mutate distinct existing rows
    row_issue_types = [t for t in ISSUE_TYPES if t != "invalid_billing_code"]
    picks = rng.sample(range(len(rows)), sum(per_type[t] for t in row_issue_types))
    cursor = 0
    for t in row_issue_types:
        for idx in picks[cursor:cursor + per_type[t]]:
            row = rows[idx]
            if t == "zero_or_negative_rate":
                row["negotiated_rate"] = 0.0 if rng.random() < 0.5 else -round(rng.uniform(1, 500), 2)
            elif t == "invalid_npi":
                row["npi"] = rng.choice([None, row["npi"][:9], "9" + "ABCDEFGHI"[rng.randint(0, 8)] + row["npi"][2:]])
            elif t == "expired_rate":
                row["expiration_date"] = (pub - timedelta(days=rng.randint(30, 400))).isoformat()
            elif t == "placeholder_rate":
                row["negotiated_rate"] = rng.choice([999999.99, 9999999.99, 1000000.00, 123456.78])
            counts[t] += 1
        cursor += per_type[t]

    # Item-level issue: extra in-network items with a malformed billing code
    bad_code_rows = []
    untouched = sorted(set(range(len(rows))) - set(picks))
    remaining = per_type["invalid_billing_code"]
    while remaining > 0:
        template = rows[rng.choice(untouched)]
        bad_code = rng.choice(["ABC", "9921", "99A13", "7045O", "J12"])
        for _ in range(min(remaining, rng.randint(1, 3))):
            bad = dict(template)
            bad["billing_code"] = bad_code
            bad["billing_code_type"] = "CPT"
            bad_code_rows.append(bad)
            remaining -= 1
            counts["invalid_billing_code"] += 1

    # Group rows into in-network items (one per plan + billing code)
    items = {}
    for row in rows + bad_code_rows:
        code = world.codes.get(row["billing_code"])
        code_type = row.get("billing_code_type") or (code["billing_code_type"] if code else "CPT")
        key = (row["plan_id"], code_type, row["billing_code"])
        item = items.get(key)
        if item is None:
            plan = world.plans[row["plan_id"]]
            item = dict(reporting_entity_name=plan["reporting_entity_name"], payer_id=plan["payer_id"],
                        plan_id=row["plan_id"], last_updated_on=pub_s, billing_code_type=code_type,
                        billing_code=row["billing_code"], billing_code_version=str(pub.year),
                        negotiation_arrangement="ffs", negotiated_rates=[])
            items[key] = item
        provider = world.providers.get(row["orig_npi"])
        item["negotiated_rates"].append(dict(
            provider_npi=row["npi"], tin=provider["tin"] if provider else "00-0000000",
            negotiated_type=row["negotiated_type"], negotiated_rate=row["negotiated_rate"],
            billing_class=row["billing_class"], service_setting=row["service_setting"],
            expiration_date=row["expiration_date"]))

    by_payer = {}
    for key in sorted(items, key=lambda k: (k[0], k[1], k[2])):
        item = items[key]
        by_payer.setdefault(item["payer_id"], []).append(item)
    total_rows = len(rows) + len(bad_code_rows)
    return by_payer, counts, total_rows


def plan_records(world, pub):
    out = {}
    for plan_id in sorted(world.plans):
        p = world.plans[plan_id]
        out.setdefault(p["payer_id"], []).append(dict(
            reporting_entity_name=p["reporting_entity_name"], payer_id=p["payer_id"], plan_id=plan_id,
            plan_name=p["plan_name"], plan_id_type=p["plan_id_type"], plan_market_type=p["plan_market_type"],
            network_name=p["network_name"], last_updated_on=pub.isoformat()))
    return out


def provider_records(changes, pub):
    out = []
    base = datetime(pub.year, pub.month, pub.day, 6, 0, 0)
    for i, (operation, p) in enumerate(changes):
        rec = {k: v for k, v in p.items() if k != "provider_multiplier"}
        rec["operation"] = operation
        rec["sequence_ts"] = (base + timedelta(seconds=37 * i)).isoformat(sep=" ")
        out.append(rec)
    return out


def billing_code_csv(codes):
    buf = io.StringIO()
    fields = ["billing_code_type", "billing_code", "description", "category",
              "typical_min_rate", "typical_max_rate", "effective_date"]
    writer = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for c in codes:
        writer.writerow({k: c[k] for k in fields})
    return buf.getvalue()


# --------------------------------------------------------------------------
# I/O
# --------------------------------------------------------------------------

def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return len(text.encode("utf-8"))


def jsonl(records):
    return "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records)


def existing_batches(root):
    folder = os.path.join(root, "providers_cdc")
    if not os.path.isdir(folder):
        return []
    found = []
    for name in os.listdir(folder):
        m = re.search(r"batch_(\d+)", name)
        if m:
            found.append(int(m.group(1)))
    return sorted(found)


def clear_landing(root):
    if not os.path.isdir(root):
        return
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)


def generate(args, root):
    if args.mode == "reset":
        clear_landing(root)
        batch = 1
    elif args.batch_id not in ("", "auto"):
        batch = int(args.batch_id)
    else:
        done = existing_batches(root)
        batch = (max(done) + 1) if done else 1

    # Rebuild the world from batch 1 up to the requested batch
    world = World(args)
    pub = publication_date(args.start_month, 1)
    world.initialize(pub)
    code_changes = [dict(c) for c in world.codes.values()]
    provider_changes = [("UPSERT", dict(p)) for p in world.providers.values()]
    for b in range(2, batch + 1):
        pub = publication_date(args.start_month, b)
        code_changes, provider_changes = world.advance(b, pub)

    tag = f"batch_{batch:03d}_{pub.strftime('%Y-%m')}"
    written = {}

    by_payer, issues, total_rate_rows = build_rate_items(world, batch, pub)
    for payer_id, items in by_payer.items():
        written[f"rates/{payer_id}_{tag}.json"] = write_text(
            os.path.join(root, "rates", f"{payer_id}_{tag}.json"), jsonl(items))

    for payer_id, plans in plan_records(world, pub).items():
        written[f"plans/{payer_id}_{tag}.json"] = write_text(
            os.path.join(root, "plans", f"{payer_id}_{tag}.json"), jsonl(plans))

    providers = provider_records(provider_changes, pub)
    written[f"providers_cdc/providers_{tag}.json"] = write_text(
        os.path.join(root, "providers_cdc", f"providers_{tag}.json"), jsonl(providers))

    written[f"reference/billing_codes/billing_codes_{tag}.csv"] = write_text(
        os.path.join(root, "reference", "billing_codes", f"billing_codes_{tag}.csv"), billing_code_csv(code_changes))

    ops = {}
    for p in providers:
        ops[p["operation"]] = ops.get(p["operation"], 0) + 1
    summary = dict(
        batch_id=batch, publication_date=pub.isoformat(), seed=args.seed,
        rate_rows_after_explode=total_rate_rows,
        rate_items=sum(len(v) for v in by_payer.values()),
        injected_issues=issues,
        expected_dropped_by_initial_rules=issues["zero_or_negative_rate"] + issues["invalid_npi"]
        + issues["invalid_billing_code"],
        expected_warned_not_expired=issues["expired_rate"],
        placeholder_rates_caught_only_by_new_rule=issues["placeholder_rate"],
        plans=len(world.plans), provider_changes=ops, billing_code_rows=len(code_changes),
        files={k: v for k, v in sorted(written.items())},
        total_bytes=sum(written.values()),
    )
    write_text(os.path.join(root, "_generator_log", f"{tag}.json"), json.dumps(summary, indent=2))
    return summary


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Synthetic price-transparency data generator")
    p.add_argument("--catalog", default="")
    p.add_argument("--schema", default="")
    p.add_argument("--volume", default="landing")
    p.add_argument("--mode", choices=["reset", "incremental"], default="incremental")
    p.add_argument("--batch_id", default="auto")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--start_month", default="2026-01")
    p.add_argument("--num_payers", type=int, default=5)
    p.add_argument("--plans_per_payer", type=int, default=4)
    p.add_argument("--codes_per_plan", type=int, default=40)
    p.add_argument("--min_rates_per_code", type=int, default=3)
    p.add_argument("--max_rates_per_code", type=int, default=12)
    p.add_argument("--num_providers", type=int, default=1000)
    p.add_argument("--provider_changes_per_batch", type=int, default=50)
    p.add_argument("--bad_record_pct", type=float, default=5.0)
    p.add_argument("--local_dir", default="", help="Write to a local folder instead of a UC volume")
    args, _ = p.parse_known_args(argv)
    return args


def main(argv=None):
    args = parse_args(argv)
    if args.local_dir:
        root = args.local_dir
    else:
        if not args.catalog or not args.schema:
            raise SystemExit("--catalog and --schema are required when writing to a volume")
        from pyspark.sql import SparkSession
        spark = SparkSession.builder.getOrCreate()
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{args.catalog}`.`{args.schema}`")
        spark.sql(f"CREATE VOLUME IF NOT EXISTS `{args.catalog}`.`{args.schema}`.`{args.volume}`")
        root = f"/Volumes/{args.catalog}/{args.schema}/{args.volume}"

    summary = generate(args, root)
    print(f"Landing path: {root}")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
