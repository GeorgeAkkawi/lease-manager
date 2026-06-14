import json
from datetime import datetime

import anthropic

from .models import LeaseRecord
from .parsers import ParsedContent

# ── Tool schema ───────────────────────────────────────────────────────────────

_S  = lambda t: {"type": [t, "null"]}
_STR = _S("string")
_NUM = _S("number")

_RENT_STEP_SCHEMA = {
    "type": ["array", "null"],
    "items": {
        "type": "object",
        "properties": {
            "period":       _STR,
            "start_date":   _STR,
            "end_date":     _STR,
            "monthly_rent": _NUM,
            "annual_rent":  _NUM,
            "rent_per_sf":  _NUM,
            "notes":        _STR,
        },
    },
}

_RECORD_PROPS = {
    # Parties & Property
    "tenant_name":              _STR,
    "tenant_legal_name":        _STR,
    "landlord_name":            _STR,
    "guarantors":               _STR,
    "property_address":         _STR,
    "property_legal_description": _STR,
    "suite":                    _STR,
    "sf":                       _NUM,
    "usable_sf":                _NUM,
    "load_factor":              _NUM,
    # Term
    "lease_start":              _STR,
    "lease_end":                _STR,
    "total_term_months":        _NUM,
    "possession_date":          _STR,
    "rent_commencement_date":   _STR,
    # Rent
    "monthly_rent":             _NUM,
    "annual_rent":              _NUM,
    "rent_per_sf":              _NUM,
    "rent_escalations":         _STR,
    "escalation_pct":           _NUM,
    "cpi_adjustment":           _STR,
    "percentage_rent":          _STR,
    "late_fee":                 _STR,
    "returned_check_fee":       _STR,
    "rent_schedule":            _RENT_STEP_SCHEMA,
    # Lease Type & Expenses
    "lease_type":               _STR,
    "cam_charges":              _STR,
    "cam_per_sf":               _NUM,
    "cam_reconciliation":       _STR,
    "cam_cap":                  _STR,
    "property_tax":             _STR,
    "property_tax_per_sf":      _NUM,
    "insurance_tenant_share":   _STR,
    "utilities_responsibility":  _STR,
    "janitorial_responsibility": _STR,
    "management_fee":           _STR,
    "admin_fee_on_cam":         _STR,
    # Security & Deposits
    "security_deposit":         _STR,
    "security_deposit_amount":  _NUM,
    "letter_of_credit":         _STR,
    "deposit_return_conditions": _STR,
    "burn_down_schedule":       _STR,
    # Concessions
    "free_rent":                _STR,
    "free_rent_months":         _NUM,
    "free_rent_dates":          _STR,
    "ti_allowance":             _STR,
    "ti_per_sf":                _NUM,
    "ti_disbursement":          _STR,
    "landlord_work":            _STR,
    "concessions":              _STR,
    # Options & Rights
    "renewal_options":          _STR,
    "termination_options":      _STR,
    "expansion_option":         _STR,
    "rofr":                     _STR,
    "rofo":                     _STR,
    "purchase_option":          _STR,
    "contraction_option":       _STR,
    # Use & Operations
    "permitted_use":            _STR,
    "exclusive_use":            _STR,
    "prohibited_uses":          _STR,
    "hours_of_operation":       _STR,
    "signage_rights":           _STR,
    "parking":                  _STR,
    "storage_rights":           _STR,
    "antenna_roof_rights":      _STR,
    # Build Out
    "alteration_approval":      _STR,
    "restoration_requirements": _STR,
    "approved_contractors":     _STR,
    # Assignment
    "assignment_rights":        _STR,
    "subletting_rights":        _STR,
    "recapture_rights":         _STR,
    "profit_sharing_sublease":  _STR,
    "permitted_transfers":      _STR,
    # Insurance
    "tenant_insurance_required": _STR,
    "insurance_minimum_coverage": _STR,
    "landlord_additional_insured": _STR,
    "waiver_of_subrogation":    _STR,
    # Maintenance
    "landlord_maintenance":     _STR,
    "tenant_maintenance":       _STR,
    "hvac_responsibility":      _STR,
    "roof_structure_responsibility": _STR,
    "capex_responsibility":     _STR,
    # Default & Remedies
    "default_cure_periods":     _STR,
    "landlord_remedies":        _STR,
    "tenant_remedies":          _STR,
    "holdover_rent":            _STR,
    "self_help_rights":         _STR,
    # Co-Tenancy
    "anchor_co_tenancy":        _STR,
    "co_tenancy_remedy":        _STR,
    "continuous_operation":     _STR,
    # Subordination
    "snda":                     _STR,
    "estoppel_certificate":     _STR,
    # Casualty
    "casualty_rebuild":         _STR,
    "casualty_termination_rights": _STR,
    "condemnation":             _STR,
    "rent_abatement_casualty":  _STR,
    # Environmental
    "environmental":            _STR,
    # General
    "notice_requirements":      _STR,
    "governing_law":            _STR,
    "force_majeure":            _STR,
    "quiet_enjoyment":          _STR,
    "brokers":                  _STR,
    # Meta
    "status":                   _STR,
    "missing_provisions": {
        "type": ["array", "null"],
        "items": {"type": "string"},
    },
    "notes":                    _STR,
}

_TOOL = {
    "name": "extract_leases",
    "description": "Return all lease records found in the document.",
    "input_schema": {
        "type": "object",
        "properties": {
            "records": {
                "type": "array",
                "items": {"type": "object", "properties": _RECORD_PROPS},
            }
        },
        "required": ["records"],
    },
}

# ── System prompt ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """\
You are a commercial real estate lease abstraction specialist.

CRITICAL — DEDUPLICATION RULE:
Return EXACTLY ONE record per leased premises (suite/space). A single lease document = one record.
- Multiple signatories, guarantors, or named parties do NOT create multiple records.
- Addenda, exhibits, and amendments are part of the same record.
- If you see the same tenant/space described twice, merge into one record.

Extract every field listed below. If a field is not present in the document, set it to null —
do not invent or infer values not stated in the document.

━━━ PARTIES & PROPERTY ━━━
- tenant_name: Tenant's trade/DBA name
- tenant_legal_name: Tenant's full legal entity name (LLC, Corp, etc.)
- landlord_name: Landlord's legal name or entity
- guarantors: Guarantor names and guarantee type
- property_address: Full property street address
- property_legal_description: Legal description if stated
- suite: Suite, unit, or space identifier
- sf: Rentable square footage (number only)
- usable_sf: Usable SF if separately stated
- load_factor: Common area factor / add-on factor (e.g. 1.15)

━━━ TERM ━━━
- lease_start: Commencement date — MM/DD/YYYY
- lease_end: Expiration date — MM/DD/YYYY
- total_term_months: Total lease term in months
- possession_date: Date tenant gets possession — MM/DD/YYYY
- rent_commencement_date: Date rent starts — MM/DD/YYYY

━━━ RENT ━━━
- monthly_rent: Monthly base rent (number, USD)
- annual_rent: Annual base rent. Derive as monthly × 12 if not stated.
- rent_per_sf: Annual rent ÷ SF. Derive if not stated.
- rent_escalations: Narrative summary of escalation schedule
- escalation_pct: Fixed annual escalation percentage if stated (e.g. 3.0 for 3%)
- cpi_adjustment: CPI escalation clause description
- percentage_rent: Retail percentage rent clause (% of gross sales, breakpoint)
- late_fee: Late payment fee description
- returned_check_fee: Returned check / NSF fee

━━━ RENT SCHEDULE (rent_schedule) ━━━
Extract EVERY distinct rent period as a separate entry:
- period: descriptive label ("Free Rent", "Year 1", "Option Period 1 – Year 1", etc.)
- start_date / end_date: MUST be computed (MM/DD/YYYY). Use lease_start as anchor.
  Free rent N months: start = lease_start, end = lease_start + N months − 1 day.
  Each step starts the day after the previous ends. Option period = 60 months unless stated.
- monthly_rent, annual_rent, rent_per_sf: for that period
- notes: any special terms

CRITICAL: Compute explicit start_date and end_date for EVERY step. Never leave them null
when lease_start is known.

━━━ LEASE TYPE & EXPENSES ━━━
- lease_type: NNN, Gross, Modified Gross, Full Service Gross, Industrial Gross, etc.
- cam_charges: CAM / NNN text description
- cam_per_sf: Numeric CAM $/SF/yr (parse from text, e.g. "$8.50/SF/yr" → 8.50). Null for gross.
- cam_reconciliation: Annual CAM reconciliation process description
- cam_cap: CAM cap or limitation
- property_tax: Tenant's property tax share description
- property_tax_per_sf: Numeric property tax $/SF/yr if separately stated
- insurance_tenant_share: Tenant's insurance cost share description
- utilities_responsibility: Who pays which utilities
- janitorial_responsibility: Who provides janitorial services
- management_fee: Management fee included in CAM
- admin_fee_on_cam: Administrative fee on CAM (often 10-15%)

━━━ SECURITY & DEPOSITS ━━━
- security_deposit: Text description
- security_deposit_amount: Numeric dollar amount
- letter_of_credit: Letter of credit in lieu of deposit
- deposit_return_conditions: Conditions for return of deposit
- burn_down_schedule: Schedule for reducing deposit over time

━━━ CONCESSIONS ━━━
- free_rent: Narrative description
- free_rent_months: Number of free rent months
- free_rent_dates: Specific free rent period dates
- ti_allowance: TI allowance text (e.g. "$50/SF" or "$125,000")
- ti_per_sf: Numeric TI $/SF
- ti_disbursement: Conditions for TI disbursement
- landlord_work: What landlord delivers (turnkey, shell, etc.)
- concessions: Other landlord concessions

━━━ OPTIONS & RIGHTS ━━━
- renewal_options: e.g. "2 × 5-year options at fair market rent"
- termination_options: Early termination rights, notice period, penalty
- expansion_option: Right to expand into additional space
- rofr: Right of First Refusal — space, terms, notice
- rofo: Right of First Offer — space, terms, notice
- purchase_option: Option to purchase property
- contraction_option: Right to give back space

━━━ USE & OPERATIONS ━━━
- permitted_use: Stated permitted use
- exclusive_use: Exclusive use clause (e.g. "exclusive right to sell pizza")
- prohibited_uses: List of prohibited uses
- hours_of_operation: Required hours
- signage_rights: Exterior, monument, directory signage rights
- parking: Spaces, ratio, cost, reserved vs unreserved
- storage_rights: Storage space rights
- antenna_roof_rights: Roof/antenna rights

━━━ BUILD OUT & ALTERATIONS ━━━
- alteration_approval: Process for tenant alterations
- restoration_requirements: Restoration obligations at lease end
- approved_contractors: Requirements for approved contractors

━━━ ASSIGNMENT & SUBLETTING ━━━
- assignment_rights: Tenant's right to assign the lease
- subletting_rights: Tenant's right to sublet
- recapture_rights: Landlord's right to recapture on assignment
- profit_sharing_sublease: Profit sharing on sublease above base rent
- permitted_transfers: Transfers not requiring consent (affiliates, mergers)

━━━ INSURANCE ━━━
- tenant_insurance_required: Required coverage types (GL, property, workers comp, etc.)
- insurance_minimum_coverage: Minimum coverage amounts
- landlord_additional_insured: Whether landlord is additional insured
- waiver_of_subrogation: Mutual waiver of subrogation clause

━━━ MAINTENANCE & REPAIRS ━━━
- landlord_maintenance: Landlord's maintenance obligations
- tenant_maintenance: Tenant's maintenance obligations
- hvac_responsibility: Who maintains/replaces HVAC
- roof_structure_responsibility: Roof and structural responsibility
- capex_responsibility: Capital expenditure responsibility

━━━ DEFAULT & REMEDIES ━━━
- default_cure_periods: Events of default and cure periods (typically 3-5 days monetary, 30 days non-monetary)
- landlord_remedies: Landlord's remedies upon tenant default
- tenant_remedies: Tenant's remedies upon landlord default
- holdover_rent: Holdover rent rate (typically 150% of base)
- self_help_rights: Tenant self-help rights

━━━ CO-TENANCY (RETAIL) ━━━
- anchor_co_tenancy: Anchor tenant co-tenancy requirement
- co_tenancy_remedy: Remedy if co-tenancy fails
- continuous_operation: Continuous operation requirement

━━━ SUBORDINATION & LENDER ━━━
- snda: SNDA agreement terms
- estoppel_certificate: Estoppel certificate requirements

━━━ CASUALTY & CONDEMNATION ━━━
- casualty_rebuild: Landlord's rebuild obligations after casualty
- casualty_termination_rights: Tenant's right to terminate after casualty
- condemnation: Full and partial taking provisions
- rent_abatement_casualty: Rent abatement during casualty/repair

━━━ ENVIRONMENTAL ━━━
- environmental: Hazardous materials restrictions and indemnification

━━━ GENERAL PROVISIONS ━━━
- notice_requirements: Notice addresses and delivery method
- governing_law: State governing law
- force_majeure: Force majeure clause
- quiet_enjoyment: Quiet enjoyment covenant
- brokers: Brokers and commission provisions

━━━ STATUS & META ━━━
- status: Active, Expired, Month-to-Month, Pending, Vacant, etc.
- notes: Anything else relevant not captured above

━━━ MISSING PROVISIONS (missing_provisions) ━━━
Return a list of provision names that are ABSENT or inadequately addressed.
Only flag provisions genuinely absent — not inapplicable ones.
Check for: rent escalation, renewal options, early termination, CAM reconciliation,
tenant/landlord insurance, indemnification, permitted use, assignment/subletting,
maintenance obligations, holdover, default/cure/remedies, force majeure, SNDA,
estoppel, notice requirements, security deposit, landlord access, alterations,
signage, parking, utilities.
"""

_IMAGE_CHUNK_SIZE = 8
_MAX_CORRECTIONS  = 2


# ── Model selection ───────────────────────────────────────────────────────────

def _select_model(content_type: str) -> str:
    return "claude-opus-4-8" if content_type == "images" else "claude-sonnet-4-6"


# ── Validation ────────────────────────────────────────────────────────────────

_DATE_FMTS = ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y", "%d/%m/%Y")

def _parse_dt(s):
    if not s:
        return None
    for fmt in _DATE_FMTS:
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _validate(records):
    issues = []
    for r in records:
        name = r.tenant_name or "Unknown tenant"

        start = _parse_dt(r.lease_start)
        end   = _parse_dt(r.lease_end)

        if r.lease_start and start is None:
            issues.append(f"[{name}] lease_start '{r.lease_start}' invalid — use MM/DD/YYYY")
        if r.lease_end and end is None:
            issues.append(f"[{name}] lease_end '{r.lease_end}' invalid — use MM/DD/YYYY")
        if start and end and start >= end:
            issues.append(f"[{name}] lease_start ({r.lease_start}) must be before lease_end ({r.lease_end})")

        if r.monthly_rent and r.annual_rent:
            expected = round(r.monthly_rent * 12, 2)
            if abs(r.annual_rent - expected) > 1.0:
                issues.append(
                    f"[{name}] annual_rent ${r.annual_rent:,.2f} ≠ monthly × 12 (${expected:,.2f})"
                )

        if r.annual_rent and r.sf and r.rent_per_sf:
            expected_psf = round(r.annual_rent / r.sf, 4)
            if abs(r.rent_per_sf - expected_psf) > 0.05:
                issues.append(
                    f"[{name}] rent_per_sf ${r.rent_per_sf:.2f} ≠ annual ÷ sf (${expected_psf:.2f})"
                )

        if r.rent_schedule:
            undated = [s for s in r.rent_schedule
                       if not (_parse_dt(s.start_date) and _parse_dt(s.end_date))]
            if undated and r.lease_start:
                issues.append(
                    f"[{name}] {len(undated)} rent schedule step(s) missing dates. "
                    f"Compute from lease_start ({r.lease_start}). "
                    f"Missing: {[s.period for s in undated]}"
                )
            if len(r.rent_schedule) > 1:
                for i, step in enumerate(r.rent_schedule[:-1]):
                    s_end  = _parse_dt(step.end_date)
                    n_start = _parse_dt(r.rent_schedule[i+1].start_date)
                    if s_end and n_start:
                        gap = (n_start - s_end).days
                        if gap > 2:
                            issues.append(
                                f"[{name}] rent schedule gap: step {i+1} ends {step.end_date} "
                                f"but step {i+2} starts {r.rent_schedule[i+1].start_date} ({gap}d gap)"
                            )
                        elif gap < -1:
                            issues.append(
                                f"[{name}] rent schedule overlap: step {i+1} ends {step.end_date} "
                                f"but step {i+2} starts {r.rent_schedule[i+1].start_date}"
                            )

    return issues


def _is_empty(r) -> bool:
    """True if a record carries no meaningful lease data."""
    return not any([
        r.tenant_name, r.suite, r.lease_start, r.lease_end,
        r.monthly_rent, r.annual_rent, r.sf,
    ])


def _dedup(records):
    """Merge records with identical tenant+suite into one, keeping richer fields.
    Empty ghost records (no tenant, no dates, no rent) are dropped entirely.
    """
    # Drop completely empty records first
    records = [r for r in records if not _is_empty(r)]

    seen = {}
    for r in records:
        key = (
            (r.tenant_name or "").lower().strip(),
            (r.suite or "").lower().strip(),
        )
        if key in seen:
            existing = seen[key]
            for field in r.model_fields:
                if getattr(existing, field) is None and getattr(r, field) is not None:
                    setattr(existing, field, getattr(r, field))
        else:
            seen[key] = r
    return list(seen.values())


# ── Core API call + correction loop ──────────────────────────────────────────

def _extract_with_correction(client, user_content, model):
    messages = [{"role": "user", "content": user_content}]
    records  = []

    for attempt in range(_MAX_CORRECTIONS + 1):
        is_last   = attempt == _MAX_CORRECTIONS
        cur_model = "claude-opus-4-8" if (is_last and model != "claude-opus-4-8") else model

        if attempt > 0:
            print(f"    → Correction attempt {attempt}/{_MAX_CORRECTIONS} "
                  f"(model: {cur_model.split('-')[1]})")

        response = client.messages.create(
            model=cur_model,
            max_tokens=8192,
            system=SYSTEM_PROMPT,
            tools=[_TOOL],
            tool_choice={"type": "tool", "name": "extract_leases"},
            messages=messages,
        )

        tool_block = next(
            (b for b in response.content if b.type == "tool_use"), None
        )
        if not tool_block:
            break

        raw     = tool_block.input if isinstance(tool_block.input, dict) else json.loads(tool_block.input)
        records = [LeaseRecord(**r) for r in raw.get("records", [])]
        records = _dedup(records)

        if is_last:
            break

        issues = _validate(records)
        if not issues:
            break

        messages.append({"role": "assistant", "content": response.content})
        messages.append({
            "role": "user",
            "content": [{
                "type": "tool_result",
                "tool_use_id": tool_block.id,
                "content": (
                    f"Found {len(issues)} issue(s). Call extract_leases again with corrections:\n\n"
                    + "\n".join(f"• {i}" for i in issues)
                ),
            }],
        })

    return records


# ── Enrichment ────────────────────────────────────────────────────────────────

def _enrich(records, filename):
    for r in records:
        r.source_file = filename
        if r.monthly_rent and not r.annual_rent:
            r.annual_rent = round(r.monthly_rent * 12, 2)
        elif r.annual_rent and not r.monthly_rent:
            r.monthly_rent = round(r.annual_rent / 12, 2)
        if r.annual_rent and r.sf and not r.rent_per_sf:
            r.rent_per_sf = round(r.annual_rent / r.sf, 2)
        if r.ti_allowance and not r.ti_per_sf and r.sf:
            # Try to parse "$50/SF" style
            import re
            m = re.search(r'\$?([\d,]+(?:\.\d+)?)\s*/\s*[Ss][Ff]', r.ti_allowance or "")
            if m:
                r.ti_per_sf = float(m.group(1).replace(",", ""))
    return records


# ── Public entry points ───────────────────────────────────────────────────────

def extract_lease_data_batch(items: list) -> list:
    """
    Extract from a set of related documents (base lease + riders + addenda + extensions).

    Text files are combined into ONE API call so Claude can see the full picture and
    merge documents that describe the same leased premises into a single record, with
    later amendments taking precedence over earlier terms.

    Image files are extracted individually (vision model) then merged via dedup.

    items: list of (ParsedContent, filename) tuples
    """
    client = anthropic.Anthropic()

    text_items  = [(c, f) for c, f in items if c.content_type == "text"]
    image_items = [(c, f) for c, f in items if c.content_type == "images"]

    all_records: list = []

    if text_items:
        if len(text_items) == 1:
            c, f = text_items[0]
            user_content = [{"type": "text",
                             "text": f"Extract all lease records from this document:\n\n{c.text}"}]
        else:
            sep   = "=" * 60
            parts = "\n\n".join(
                f"{sep}\nDOCUMENT: {fn}\n{sep}\n{c.text}"
                for c, fn in text_items
            )
            user_content = [{"type": "text", "text": (
                f"The following {len(text_items)} documents belong to the same property. "
                "They may include a base lease, riders, addenda, amendments, or extensions. "
                "Extract all distinct leased premises. Where multiple documents describe the "
                "same tenant and suite, merge them into ONE record — later documents take "
                "precedence for any modified or added terms (updated rent, extended dates, "
                "new options, etc.).\n\n" + parts
            )}]
        recs = _extract_with_correction(client, user_content, "claude-sonnet-4-6")
        combined_name = " + ".join(f for _, f in text_items)
        all_records.extend(_enrich(recs, combined_name))

    for c, f in image_items:
        model = _select_model("images")
        img_records: list = []
        for i in range(0, len(c.images), _IMAGE_CHUNK_SIZE):
            chunk      = c.images[i: i + _IMAGE_CHUNK_SIZE]
            page_range = f"pages {i+1}–{min(i+_IMAGE_CHUNK_SIZE, len(c.images))}"
            user_content = [
                {"type": "image",
                 "source": {"type": "base64", "media_type": img["media_type"], "data": img["data"]}}
                for img in chunk
            ] + [{"type": "text", "text": f"Extract all lease records ({page_range})."}]
            img_records.extend(_extract_with_correction(client, user_content, model))
        all_records.extend(_enrich(_dedup(img_records), f))

    return _dedup(all_records)



# ── Extension / Addendum extraction ──────────────────────────────────────────

_EXTENSION_TOOL = {
    "name": "extract_extension",
    "description": "Return only the changes introduced by this lease extension, amendment, or addendum.",
    "input_schema": {
        "type": "object",
        "required": ["extension_type", "changes_summary"],
        "properties": {
            "extension_type":  _STR,   # Extension | Amendment | Addendum | Renewal | Other
            "effective_date":  _STR,   # MM/DD/YYYY
            "new_lease_end":   _STR,   # MM/DD/YYYY — null if unchanged
            "changes_summary": _STR,   # plain-English summary of everything that changed
            "new_rent_steps":  _RENT_STEP_SCHEMA,
            "changed_fields": {
                "type": ["object", "null"],
                "description": "Only fields whose value changed from the original lease.",
                "properties": _RECORD_PROPS,
            },
        },
    },
}

_EXTENSION_SYSTEM = """\
You are a commercial real estate paralegal reviewing a lease extension, amendment, or addendum
against the original lease. Your job is to extract ONLY what CHANGED or was ADDED.

Rules:
- Do NOT re-extract terms that are unchanged from the original lease.
- extension_type: classify as "Extension", "Amendment", "Addendum", "Renewal", or "Other".
- effective_date: the date the new terms take effect (MM/DD/YYYY).
- new_lease_end: the updated expiry date if the term is being extended (MM/DD/YYYY), else null.
- new_rent_steps: all new rent periods introduced by this document (compute start/end dates).
  Label each period clearly, e.g. "Extension Year 1", "Amendment — Adjusted Rate".
- changed_fields: a dict of {field_name: new_value} for every lease field that this document
  modifies or adds (e.g. renewal_options, cam_cap, permitted_use). Omit unchanged fields.
- changes_summary: 1–3 sentence plain-English description of the key changes.
"""


def extract_extension_data(content: ParsedContent, existing_lease: dict, filename: str) -> dict:
    """Extract the delta from an extension/addendum document given the original lease context.
    Returns a LeaseExtension-compatible dict."""
    client = anthropic.Anthropic()
    model  = _select_model(content.content_type)

    # Build the context preamble from the existing lease
    ctx_lines = ["EXISTING LEASE (for context — do not re-extract unchanged terms):"]
    for key in ("tenant_name", "suite", "sf", "lease_start", "lease_end",
                "monthly_rent", "annual_rent", "rent_per_sf", "lease_type",
                "renewal_options", "rent_escalations", "cam_charges",
                "permitted_use", "status"):
        val = existing_lease.get(key)
        if val is not None:
            ctx_lines.append(f"  {key}: {val}")
    if existing_lease.get("rent_schedule"):
        ctx_lines.append("  rent_schedule:")
        for step in existing_lease["rent_schedule"]:
            ctx_lines.append(
                f"    {step.get('period','?')}: "
                f"{step.get('start_date','?')} – {step.get('end_date','?')}  "
                f"${step.get('monthly_rent') or 0:,.2f}/mo"
            )
    context_text = "\n".join(ctx_lines)

    if content.content_type == "text":
        user_content = [{
            "type": "text",
            "text": (
                f"{context_text}\n\n"
                f"EXTENSION / ADDENDUM DOCUMENT:\n\n{content.text}"
            ),
        }]
    else:
        img_blocks = [
            {"type": "image",
             "source": {"type": "base64", "media_type": img["media_type"], "data": img["data"]}}
            for img in content.images[:_IMAGE_CHUNK_SIZE]
        ]
        user_content = img_blocks + [{"type": "text", "text": context_text}]

    response = client.messages.create(
        model=model,
        max_tokens=4096,
        system=_EXTENSION_SYSTEM,
        tools=[_EXTENSION_TOOL],
        tool_choice={"type": "tool", "name": "extract_extension"},
        messages=[{"role": "user", "content": user_content}],
    )

    tool_block = next((b for b in response.content if b.type == "tool_use"), None)
    if not tool_block:
        return {"extension_type": "Unknown", "changes_summary": "Could not extract changes.", "source_file": filename}

    raw = tool_block.input if isinstance(tool_block.input, dict) else json.loads(tool_block.input)
    raw["source_file"] = filename

    # Normalise new_rent_steps to list-of-dicts and tag with source
    steps = raw.get("new_rent_steps") or []
    raw["new_rent_steps"] = [
        {**s, "source": filename} for s in steps if isinstance(s, dict)
    ]
    return raw


def extract_lease_data(content: ParsedContent, filename: str):
    client = anthropic.Anthropic()
    model  = _select_model(content.content_type)

    if content.content_type == "text":
        user_content = [{
            "type": "text",
            "text": f"Extract all lease records from this document:\n\n{content.text}",
        }]
        return _enrich(_extract_with_correction(client, user_content, model), filename)

    all_records = []
    for i in range(0, len(content.images), _IMAGE_CHUNK_SIZE):
        chunk      = content.images[i: i + _IMAGE_CHUNK_SIZE]
        page_range = f"pages {i+1}–{min(i+_IMAGE_CHUNK_SIZE, len(content.images))}"
        user_content = [
            {"type": "image",
             "source": {"type": "base64", "media_type": img["media_type"], "data": img["data"]}}
            for img in chunk
        ] + [{"type": "text", "text": f"Extract all lease records ({page_range})."}]
        all_records.extend(_extract_with_correction(client, user_content, model))

    return _enrich(_dedup(all_records), filename)
