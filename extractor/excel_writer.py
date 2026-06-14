import math
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import List, Optional, Tuple

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import LeaseRecord

# ── Colour palette ────────────────────────────────────────────────────────────
_NAVY       = "1F3864"
_STEEL      = "1E6091"
_TEAL       = "1A6B4A"
_MAROON     = "7B1C1C"
_WHITE      = "FFFFFF"
_ROW_ALT    = "F5F9FE"
_LABEL_BG   = "EEF3FA"
_PHASE_BG   = "EAF5EE"    # light green — current phase / total occupancy highlights
_NEXT_BG    = "EFF8FF"    # pale blue — next escalation cells
_MISSING_BG = "FEF5F5"
_TOTALS_BG  = "E8EEF7"
_BORDER     = "C8D8E8"

_RED_FILL   = PatternFill(start_color="C00000", end_color="C00000", fill_type="solid")
_AMBER_FILL = PatternFill(start_color="ED7D31", end_color="ED7D31", fill_type="solid")
_GREEN_FILL = PatternFill(start_color="375623", end_color="375623", fill_type="solid")

_CURRENCY_FIELDS = {"monthly_rent", "annual_rent", "rent_per_sf", "cam_per_sf", "property_tax_per_sf"}
_NUMBER_FIELDS   = {"sf"}
_COMPUTED_FIELDS = {
    "_days_remaining", "_months_remaining", "_pct_elapsed",
    "_phase_name", "_phase_start", "_phase_end",
    "_phase_monthly", "_phase_annual", "_phase_psf",
    "_next_esc_name", "_next_esc_date", "_next_esc_monthly",
    "_cam_monthly", "_tax_monthly", "_total_monthly",
}

# ── Rent Roll columns ─────────────────────────────────────────────────────────
# FINANCIALS group removed — Current Phase + Total Occupancy Cost replace it.
# Next Escalation gives landlords a forward-looking cashflow view.
RENT_ROLL_COLUMNS = [
    # PROPERTY (5)
    ("Tenant Name",             "tenant_name",          26),
    ("Suite",                   "suite",                10),
    ("SF",                      "sf",                   10),
    ("Status",                  "status",               13),
    ("Lease Type",              "lease_type",           14),
    # LEASE TERM (2)
    ("Lease Start",             "lease_start",          13),
    ("Lease End",               "lease_end",            13),
    # TERM PROGRESS (3)
    ("Days Remaining",          "_days_remaining",      14),
    ("Months Remaining",        "_months_remaining",    16),
    ("% Elapsed",               "_pct_elapsed",         11),
    # CURRENT PHASE (6) — live rent as of today, derived from rent_schedule
    ("Current Phase",           "_phase_name",          22),
    ("Phase Start",             "_phase_start",         13),
    ("Phase End",               "_phase_end",           13),
    ("Phase Monthly",           "_phase_monthly",       14),
    ("Phase Annual",            "_phase_annual",        14),
    ("Phase Rent/SF",           "_phase_psf",           13),
    # NEXT ESCALATION (3) — next rent change
    ("Next Phase",              "_next_esc_name",       20),
    ("Escalation Date",         "_next_esc_date",       14),
    ("Next Monthly Rent",       "_next_esc_monthly",    15),
    # TOTAL OCCUPANCY COST (3) — base + CAM + tax
    ("CAM ($/mo est.)",         "_cam_monthly",         13),
    ("Tax ($/mo est.)",         "_tax_monthly",         13),
    ("Total Monthly",           "_total_monthly",       15),
    # CAM & EXPENSES (4)
    ("CAM Terms",               "cam_charges",          24),
    ("CAM Cap",                 "cam_cap",              16),
    ("TI Allowance",            "ti_allowance",         14),
    ("Free Rent",               "free_rent",            15),
    # OPTIONS & RIGHTS (3)
    ("Renewal Options",         "renewal_options",      26),
    ("Termination Options",     "termination_options",  26),
    ("Concessions",             "concessions",          22),
    # NOTES (2)
    ("Notes",                   "notes",                34),
    ("Source File",             "source_file",          20),
]

COLUMN_GROUPS = [
    ("PROPERTY",              5, _NAVY),
    ("LEASE TERM",            2, _STEEL),
    ("TERM PROGRESS",         3, _NAVY),
    ("CURRENT PHASE",         6, _TEAL),
    ("NEXT ESCALATION",       3, _STEEL),
    ("TOTAL OCCUPANCY COST",  3, _NAVY),
    ("CAM & EXPENSES",        4, _STEEL),
    ("OPTIONS & RIGHTS",      3, _NAVY),
    ("NOTES",                 2, _STEEL),
]

TOTAL_COLS   = len(RENT_ROLL_COLUMNS)          # 31
LAST_COL_LTR = get_column_letter(TOTAL_COLS)   # "AE"
_ABS_VAL_END = min(7, TOTAL_COLS)              # abstract value: merge B–G

_ABSTRACT_CORE_SECTIONS = [
    ("PROPERTY & LEASE TERM", [
        ("Suite / Space",              "suite"),
        ("Square Footage",             "sf"),
        ("Lease Type",                 "lease_type"),
        ("Lease Status",               "status"),
        ("Commencement Date",          "lease_start"),
        ("Expiration Date",            "lease_end"),
        ("Days Remaining",             "_days_remaining"),
        ("Months Remaining",           "_months_remaining"),
        ("% of Term Elapsed",          "_pct_elapsed"),
    ]),
    ("FINANCIAL TERMS", [
        ("Monthly Base Rent",          "monthly_rent"),
        ("Annual Base Rent",           "annual_rent"),
        ("Annual Rent per SF",         "rent_per_sf"),
        ("Rent Escalations",           "rent_escalations"),
        ("CAM / NNN ($/SF/yr)",        "cam_per_sf"),
        ("Property Tax ($/SF/yr)",     "property_tax_per_sf"),
        ("Free Rent Period",           "free_rent"),
        ("TI Allowance",               "ti_allowance"),
    ]),
    ("CAM & OPERATING EXPENSES", [
        ("CAM / NNN Terms",            "cam_charges"),
        ("CAM Cap",                    "cam_cap"),
    ]),
    ("OPTIONS & RIGHTS", [
        ("Renewal Options",            "renewal_options"),
        ("Termination Options",        "termination_options"),
        ("Concessions",                "concessions"),
    ]),
    ("NOTES", [
        ("Notes",                      "notes"),
        ("Source Document",            "source_file"),
    ]),
]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _row_h(value, col_width: float = 55.0, min_h: int = 18) -> int:
    """Estimate row height for wrapped text so nothing is clipped."""
    if not value or not isinstance(value, str):
        return min_h
    chars_per_line = max(col_width * 1.1, 10)
    lines = sum(
        max(1, math.ceil(len(para) / chars_per_line))
        for para in value.split("\n")
    )
    return max(min_h, min(int(lines * 15), 240))


def _fill(c: str) -> PatternFill:
    return PatternFill(start_color=c, end_color=c, fill_type="solid")


def _font(bold=False, size=10, colour="1A1A2E", name="Calibri") -> Font:
    return Font(bold=bold, size=size, color=colour, name=name)


def _side(style="thin", colour=_BORDER) -> Side:
    return Side(border_style=style, color=colour)


def _box() -> Border:
    s = _side()
    return Border(left=s, right=s, top=s, bottom=s)


def _bottom() -> Border:
    return Border(bottom=_side("thin", "E0E8F4"))


# ── Option period helpers ─────────────────────────────────────────────────────

_OPT_NUMWORDS = {
    'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
    'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
}

def _add_years(d: date, yrs: int) -> date:
    try:
        return d.replace(year=d.year + yrs)
    except ValueError:
        return d.replace(year=d.year + yrs, day=28)

def _parse_option_periods(renewal_text: str, lease_end: date) -> list:
    """Parse renewal_options text → [{name, start, end}, ...].
    Returns [] if count or duration cannot be parsed."""
    if not renewal_text or not lease_end:
        return []
    t = renewal_text.lower()

    # Extract option count: "(N) option" first, then word form, then bare digit
    count = None
    m = re.search(r'\((\d+)\)\s*option', t)
    if m:
        count = int(m.group(1))
    if count is None:
        for word, n in _OPT_NUMWORDS.items():
            if re.search(rf'\b{word}\b[^.]*option', t):
                count = n; break
    if count is None:
        m = re.search(r'(\d+)\s*option', t)
        if m: count = int(m.group(1))

    # Extract duration in years: "(N) year" (last match), "N-year", then word, then bare digit
    dur = None
    all_paren = re.findall(r'\((\d+)\)\s*-?\s*year', t)
    if all_paren:
        dur = int(all_paren[-1])
    if dur is None:
        m = re.search(r'(\d+)\s*-\s*year', t)
        if m: dur = int(m.group(1))
    if dur is None:
        for word, n in _OPT_NUMWORDS.items():
            if re.search(rf'\b{word}\b[\s-]+year', t):
                dur = n; break
    if dur is None:
        m = re.search(r'(\d+)\s*year', t)
        if m: dur = int(m.group(1))

    if not count or not dur:
        return []

    periods, cur = [], lease_end + timedelta(days=1)
    for i in range(count):
        end = _add_years(cur, dur) - timedelta(days=1)
        periods.append({'name': f'Option {i + 1} of {count}', 'start': cur, 'end': end})
        cur = end + timedelta(days=1)
    return periods


def _effective_end(r: LeaseRecord) -> Optional[date]:
    """
    The end date that Days/Months Remaining and % Elapsed should use.
    Priority: (1) active rent_schedule step, (2) active option period,
    (3) last option period end if in holdover, (4) original lease_end.
    """
    today = date.today()
    base  = _parse_date(r.lease_end)
    if r.rent_schedule:
        for step in r.rent_schedule:
            s = _parse_date(step.start_date)
            e = _parse_date(step.end_date)
            if s and e and s <= today <= e:
                return e if (base is None or e > base) else base
    if base and today > base:
        opts = _parse_option_periods(r.renewal_options or "", base)
        for opt in opts:
            if opt['start'] <= today <= opt['end']:
                return opt['end']
        if opts:
            return opts[-1]['end']
    return base


def _lease_progress(r: LeaseRecord) -> Tuple[Optional[int], Optional[float], Optional[float]]:
    today  = date.today()
    start  = _parse_date(r.lease_start)
    end    = _effective_end(r)
    days_rem   = (end - today).days if end else None
    months_rem = round(days_rem / 30.44, 1) if days_rem is not None else None
    pct_elapsed = None
    if start and end and (end - start).days > 0:
        total       = (end - start).days
        pct_elapsed = round(min(max((today - start).days / total * 100, 0), 100), 1)
    return days_rem, months_rem, pct_elapsed


def _current_phase(r: LeaseRecord) -> dict:
    """Return computed fields for the active rent period today.
    Falls back to option periods and holdover when the base rent schedule is exhausted."""
    today = date.today()
    # 1. Check explicit rent_schedule steps
    if r.rent_schedule:
        for step in r.rent_schedule:
            s = _parse_date(step.start_date)
            e = _parse_date(step.end_date)
            if s and e and s <= today <= e:
                return {
                    "_phase_name":    step.period,
                    "_phase_start":   step.start_date,
                    "_phase_end":     step.end_date,
                    "_phase_monthly": step.monthly_rent,
                    "_phase_annual":  step.annual_rent,
                    "_phase_psf":     step.rent_per_sf,
                }
    # 2. Check option periods derived from renewal_options text
    base = _parse_date(r.lease_end)
    if base and today > base:
        opts = _parse_option_periods(r.renewal_options or "", base)
        for opt in opts:
            if opt['start'] <= today <= opt['end']:
                # Estimate rent: apply escalation_pct per year from last known rent
                monthly = _estimate_option_rent(r, opt['start'])
                annual  = round(monthly * 12, 2) if monthly else None
                psf     = round(annual / r.sf, 2) if (annual and r.sf) else None
                return {
                    "_phase_name":    opt['name'],
                    "_phase_start":   opt['start'].strftime("%m/%d/%Y"),
                    "_phase_end":     opt['end'].strftime("%m/%d/%Y"),
                    "_phase_monthly": monthly,
                    "_phase_annual":  annual,
                    "_phase_psf":     psf,
                    "_phase_estimated": True,
                }
        if opts:
            # Holdover: past all options
            last = opts[-1]
            holdover_base = r.monthly_rent or 0
            holdover_monthly = round(holdover_base * 1.5, 2) if holdover_base else None
            return {
                "_phase_name":    "Holdover",
                "_phase_start":   last['end'].strftime("%m/%d/%Y"),
                "_phase_end":     None,
                "_phase_monthly": holdover_monthly,
                "_phase_annual":  round(holdover_monthly * 12, 2) if holdover_monthly else None,
                "_phase_psf":     round(holdover_monthly * 12 / r.sf, 2) if (holdover_monthly and r.sf) else None,
                "_phase_holdover": True,
            }
    return {}


def _estimate_option_rent(r: LeaseRecord, option_start: date) -> Optional[float]:
    """Estimate monthly rent at option_start by applying escalation_pct
    from the last known rent step forward."""
    # Find last rent_schedule step with a known monthly_rent and end_date
    last_monthly = r.monthly_rent
    last_end = _parse_date(r.lease_end)
    if r.rent_schedule:
        for step in r.rent_schedule:
            e = _parse_date(step.end_date)
            if e and step.monthly_rent is not None:
                last_monthly = step.monthly_rent
                last_end = e
    if not last_monthly or not last_end:
        return None
    esc = (r.escalation_pct or 0) / 100
    if esc <= 0:
        return last_monthly
    years_elapsed = (option_start - last_end).days / 365.25
    return round(last_monthly * ((1 + esc) ** years_elapsed), 2)


def _next_escalation(r: LeaseRecord) -> dict:
    """Return computed fields for the next rent_schedule step after today's active step."""
    if not r.rent_schedule:
        return {}
    today = date.today()
    for i, step in enumerate(r.rent_schedule):
        s = _parse_date(step.start_date)
        e = _parse_date(step.end_date)
        if s and e and s <= today <= e:
            # found current — look for the first subsequent step
            for nxt in r.rent_schedule[i + 1:]:
                ns = _parse_date(nxt.start_date)
                if ns:
                    return {
                        "_next_esc_name":    nxt.period,
                        "_next_esc_date":    nxt.start_date,
                        "_next_esc_monthly": nxt.monthly_rent,
                        "_next_esc_annual":  nxt.annual_rent,
                        "_next_esc_psf":     nxt.rent_per_sf,
                        "_next_esc_notes":   nxt.notes,
                    }
            return {}
    # No current phase found — return the first future step
    for step in r.rent_schedule:
        s = _parse_date(step.start_date)
        if s and s > today:
            return {
                "_next_esc_name":    step.period,
                "_next_esc_date":    step.start_date,
                "_next_esc_monthly": step.monthly_rent,
                "_next_esc_annual":  step.annual_rent,
                "_next_esc_psf":     step.rent_per_sf,
                "_next_esc_notes":   step.notes,
            }
    return {}


def _occupancy_cost(r: LeaseRecord, phase_monthly: Optional[float]) -> dict:
    """
    Compute monthly CAM, tax, and total occupancy cost from numeric per-SF fields.
    Only set if at least one add-on (CAM or tax) is available — avoids showing a
    'total' that's just a duplicate of base rent for gross leases.
    """
    cam_mo = round(r.cam_per_sf * r.sf / 12, 2) if (r.cam_per_sf and r.sf) else None
    tax_mo = round(r.property_tax_per_sf * r.sf / 12, 2) if (r.property_tax_per_sf and r.sf) else None
    base   = phase_monthly or r.monthly_rent
    total  = None
    if (cam_mo is not None or tax_mo is not None) and base is not None:
        total = round(base + (cam_mo or 0) + (tax_mo or 0), 2)
    return {
        "_cam_monthly":   cam_mo,
        "_tax_monthly":   tax_mo,
        "_total_monthly": total,
    }


def _days_fill(days: Optional[int]) -> Optional[PatternFill]:
    if days is None:
        return None
    if days < 90:
        return _RED_FILL
    if days < 365:
        return _AMBER_FILL
    return _GREEN_FILL


def _tab_name(source_file: str, existing: set) -> str:
    name = Path(source_file).stem.replace("_", " ").replace("-", " ").strip()
    name = " ".join(name.split())[:31]
    if name not in existing:
        return name
    for i in range(2, 100):
        candidate = f"{name[:27]} ({i})"
        if candidate not in existing:
            return candidate
    return name


# ── Public entry point ────────────────────────────────────────────────────────

def write_excel(records: List[LeaseRecord], output_path: Path) -> None:
    """One tab per source file, each containing Rent Roll → Abstracts → Summary."""
    from collections import defaultdict
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    groups: dict = defaultdict(list)
    for r in records:
        groups[r.source_file or "Unknown"].append(r)

    for source_file, grp in groups.items():
        tab = _tab_name(source_file, set(wb.sheetnames))
        ws  = wb.create_sheet(tab)
        ws.sheet_properties.tabColor = _NAVY
        _write_combined_tab(ws, grp)

    wb.save(output_path)


def _write_combined_tab(ws, records: List[LeaseRecord]) -> None:
    ws.sheet_view.showGridLines = False

    for col_idx, (_, _, width) in enumerate(RENT_ROLL_COLUMNS, 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    row = _write_rent_roll(ws, records, start_row=1)
    row += 3
    row = _write_lease_abstracts(ws, records, start_row=row)
    row += 3
    _write_property_summary(ws, records, start_row=row)


# ── Section 1: Rent Roll ──────────────────────────────────────────────────────

def _write_rent_roll(ws, records: List[LeaseRecord], start_row: int = 1) -> int:
    today_str = date.today().strftime("%B %d, %Y")
    row       = start_row

    # Title bar
    ws.merge_cells(f"A{row}:{LAST_COL_LTR}{row}")
    c = ws.cell(row=row, column=1, value=f"RENT ROLL  ·  Generated {today_str}")
    c.font      = _font(bold=True, size=13, colour=_WHITE)
    c.fill      = _fill(_NAVY)
    c.alignment = Alignment(horizontal="left", vertical="center", indent=2)
    ws.row_dimensions[row].height = 32
    row += 1

    # Group header bands
    col = 1
    for lbl, span, colour in COLUMN_GROUPS:
        end_col = col + span - 1
        if span > 1:
            ws.merge_cells(start_row=row, start_column=col, end_row=row, end_column=end_col)
        c = ws.cell(row=row, column=col, value=lbl)
        c.font      = _font(bold=True, size=8, colour=_WHITE)
        c.fill      = _fill(colour)
        c.alignment = Alignment(horizontal="center", vertical="center")
        col = end_col + 1
    ws.row_dimensions[row].height = 14
    row += 1

    # Column headers
    hdr_bdr = Border(
        left=_side("thin"), right=_side("thin"),
        top=_side("medium", _STEEL), bottom=_side("medium", _STEEL),
    )
    for col_idx, (label, _, _w) in enumerate(RENT_ROLL_COLUMNS, 1):
        c = ws.cell(row=row, column=col_idx, value=label)
        c.font      = _font(bold=True, size=9, colour=_WHITE)
        c.fill      = _fill(_STEEL)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border    = hdr_bdr
    ws.row_dimensions[row].height = 34
    row += 1

    # Data rows
    alt_fill   = _fill(_ROW_ALT)
    row_bdr    = _bottom()
    data_start = row

    # Currency fields in the rent roll (computed + model fields)
    _curr_fmts = {
        "_phase_monthly", "_phase_annual",
        "_next_esc_monthly", "_cam_monthly", "_tax_monthly", "_total_monthly",
    } | _CURRENCY_FIELDS

    for record in records:
        use_alt = (row - data_start) % 2 == 0
        days_rem, months_rem, pct_elapsed = _lease_progress(record)
        phase    = _current_phase(record)
        next_esc = _next_escalation(record)
        occ      = _occupancy_cost(record, phase.get("_phase_monthly"))

        computed = {
            "_days_remaining":   days_rem,
            "_months_remaining": months_rem,
            "_pct_elapsed":      pct_elapsed,
            "_phase_name":       phase.get("_phase_name"),
            "_phase_start":      phase.get("_phase_start"),
            "_phase_end":        phase.get("_phase_end"),
            "_phase_monthly":    phase.get("_phase_monthly"),
            "_phase_annual":     phase.get("_phase_annual"),
            "_phase_psf":        phase.get("_phase_psf"),
            "_next_esc_name":    next_esc.get("_next_esc_name"),
            "_next_esc_date":    next_esc.get("_next_esc_date"),
            "_next_esc_monthly": next_esc.get("_next_esc_monthly"),
            "_cam_monthly":      occ.get("_cam_monthly"),
            "_tax_monthly":      occ.get("_tax_monthly"),
            "_total_monthly":    occ.get("_total_monthly"),
        }

        long_text = max(
            (str(getattr(record, f) or "") for _, f, _ in RENT_ROLL_COLUMNS
             if f not in _COMPUTED_FIELDS and f not in {
                 "tenant_name", "suite", "sf", "status",
                 "lease_type", "lease_start", "lease_end", "source_file",
             }),
            key=len, default=""
        )
        ws.row_dimensions[row].height = max(22, min(_row_h(long_text, col_width=24), 80))

        for col_idx, (_, field, _) in enumerate(RENT_ROLL_COLUMNS, 1):
            value = computed[field] if field in _COMPUTED_FIELDS else getattr(record, field, None)
            c = ws.cell(row=row, column=col_idx, value=value)
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border    = row_bdr

            # Styling by column group
            if field == "_days_remaining":
                df = _days_fill(days_rem)
                c.fill = df if df else (alt_fill if use_alt else _fill(_WHITE))
                c.font = _font(bold=True, size=9, colour=_WHITE) if df else _font(size=9)

            elif field in ("_phase_name", "_phase_start", "_phase_end",
                           "_phase_monthly", "_phase_annual", "_phase_psf"):
                c.fill = _fill(_PHASE_BG) if value is not None else (alt_fill if use_alt else _fill(_WHITE))
                c.font = _font(bold=bool(value), size=9, colour=_TEAL if value else "1A1A2E")

            elif field in ("_next_esc_name", "_next_esc_date", "_next_esc_monthly"):
                c.fill = _fill(_NEXT_BG) if value is not None else (alt_fill if use_alt else _fill(_WHITE))
                c.font = _font(bold=bool(value), size=9, colour=_STEEL if value else "1A1A2E")

            elif field in ("_cam_monthly", "_tax_monthly"):
                c.fill = _fill(_NEXT_BG) if value is not None else (alt_fill if use_alt else _fill(_WHITE))
                c.font = _font(size=9)

            elif field == "_total_monthly":
                c.fill = _fill(_PHASE_BG) if value is not None else (alt_fill if use_alt else _fill(_WHITE))
                c.font = _font(bold=bool(value), size=9, colour=_TEAL if value else "1A1A2E")

            elif use_alt:
                c.fill = alt_fill
                c.font = _font(size=9)
            else:
                c.font = _font(size=9)

            # Number formatting
            if field in _curr_fmts and isinstance(value, (int, float)):
                c.number_format = '$#,##0.00'
            elif field == "_phase_psf" and isinstance(value, (int, float)):
                c.number_format = '$#,##0.00'
            elif field in _NUMBER_FIELDS and isinstance(value, (int, float)):
                c.number_format = '#,##0'
            elif field == "_pct_elapsed" and isinstance(value, (int, float)):
                c.number_format = '0.0"%"'

        row += 1

    # Totals row
    if records:
        ws.row_dimensions[row].height = 22
        c = ws.cell(row=row, column=1, value="TOTALS")
        c.font = _font(bold=True, size=9)
        c.fill = _fill(_TOTALS_BG)
        c.border = _box()

        sum_fields = {"sf", "_phase_monthly", "_phase_annual",
                      "_next_esc_monthly", "_cam_monthly", "_tax_monthly", "_total_monthly"}
        for col_idx, (_, field, _) in enumerate(RENT_ROLL_COLUMNS, 1):
            if field not in sum_fields:
                continue
            if field in _COMPUTED_FIELDS:
                if field == "_phase_monthly":
                    vals = [_current_phase(r).get("_phase_monthly") for r in records]
                elif field == "_phase_annual":
                    vals = [_current_phase(r).get("_phase_annual") for r in records]
                elif field == "_next_esc_monthly":
                    vals = [_next_escalation(r).get("_next_esc_monthly") for r in records]
                elif field == "_cam_monthly":
                    vals = [_occupancy_cost(r, _current_phase(r).get("_phase_monthly")).get("_cam_monthly") for r in records]
                elif field == "_tax_monthly":
                    vals = [_occupancy_cost(r, _current_phase(r).get("_phase_monthly")).get("_tax_monthly") for r in records]
                elif field == "_total_monthly":
                    vals = [_occupancy_cost(r, _current_phase(r).get("_phase_monthly")).get("_total_monthly") for r in records]
                else:
                    vals = []
            else:
                vals = [getattr(r, field) for r in records]

            total = sum(v for v in vals if isinstance(v, (int, float)))
            if total:
                c2 = ws.cell(row=row, column=col_idx, value=total)
                c2.font   = _font(bold=True, size=9)
                c2.fill   = _fill(_TOTALS_BG)
                c2.border = _box()
                c2.number_format = '#,##0' if field == "sf" else '$#,##0.00'
        row += 1

    ws.freeze_panes = f"A{data_start}"
    ws.auto_filter.ref = f"A{data_start - 1}:{LAST_COL_LTR}{data_start - 1}"
    return row


# ── Section 2: Lease Abstracts ────────────────────────────────────────────────

def _write_lease_abstracts(ws, records: List[LeaseRecord], start_row: int = 1) -> int:
    row = start_row
    box = _box()

    def _full_merge(r, value, bg, font_obj, height=20):
        nonlocal row
        ws.merge_cells(f"A{r}:{LAST_COL_LTR}{r}")
        c = ws.cell(row=r, column=1, value=value)
        c.font      = font_obj
        c.fill      = _fill(bg)
        c.alignment = Alignment(horizontal="left", vertical="center", indent=2)
        ws.row_dimensions[r].height = height

    def _section_hdr(label, colour=_STEEL):
        nonlocal row
        _full_merge(row, label, colour,
                    _font(bold=True, size=9, colour=_WHITE), height=18)
        row += 1

    def _data_row(label, value, lbl_bg=_LABEL_BG, val_bg=_WHITE,
                  txt_col="1A1A2E", bold_val=False, num_fmt=None):
        nonlocal row
        lc = ws.cell(row=row, column=1, value=label)
        lc.font      = _font(bold=True, size=9, colour="404060")
        lc.fill      = _fill(lbl_bg)
        lc.alignment = Alignment(horizontal="left", vertical="top", indent=1, wrap_text=True)
        lc.border    = box

        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=_ABS_VAL_END)
        vc = ws.cell(row=row, column=2, value=value)
        vc.font      = _font(bold=bold_val, size=10, colour=txt_col)
        vc.fill      = _fill(val_bg)
        vc.alignment = Alignment(horizontal="left", vertical="top", indent=1, wrap_text=True)
        vc.border    = box
        if num_fmt:
            vc.number_format = num_fmt

        val_str = str(value) if value is not None else ""
        ws.row_dimensions[row].height = _row_h(val_str, col_width=80, min_h=18)
        row += 1

    for record in records:
        days_rem, months_rem, pct_elapsed = _lease_progress(record)
        computed = {
            "_days_remaining":   days_rem,
            "_months_remaining": months_rem,
            "_pct_elapsed":      pct_elapsed,
        }
        phase    = _current_phase(record)
        next_esc = _next_escalation(record)
        occ      = _occupancy_cost(record, phase.get("_phase_monthly"))

        # Title bar
        tenant   = record.tenant_name or "Unknown Tenant"
        suite_tx = f"  ·  Suite {record.suite}" if record.suite else ""
        _full_merge(row, f"LEASE ABSTRACT  ·  {tenant}{suite_tx}",
                    _NAVY, _font(bold=True, size=12, colour=_WHITE), height=30)
        row += 1

        # Standard sections (adaptive — only rendered when at least one field has data)
        for section_title, fields in _ABSTRACT_CORE_SECTIONS:
            visible = []
            for lbl, fn in fields:
                if fn in computed:
                    v = computed.get(fn)
                else:
                    v = getattr(record, fn, None)
                if v is not None:
                    visible.append((lbl, fn, v))
            if not visible:
                continue

            _section_hdr(section_title)
            for lbl, fn, value in visible:
                fmt    = None
                lc, vc = _LABEL_BG, _WHITE
                tc, bv = "1A1A2E", False

                if fn == "_days_remaining":
                    df = _days_fill(days_rem)
                    if df:
                        lc = vc = df.start_color.rgb[-6:]
                        tc = _WHITE
                        bv = True
                elif fn in ("monthly_rent", "annual_rent"):
                    fmt = '$#,##0.00'
                elif fn in ("rent_per_sf", "cam_per_sf", "property_tax_per_sf"):
                    fmt = '$#,##0.00'
                elif fn == "sf":
                    fmt = '#,##0'
                elif fn == "_pct_elapsed":
                    fmt = '0.0"%"'

                _data_row(lbl, value, lbl_bg=lc, val_bg=vc,
                          txt_col=tc, bold_val=bv, num_fmt=fmt)

        # ── Current Lease Phase ───────────────────────────────────────────────
        if phase.get("_phase_name"):
            _section_hdr("CURRENT LEASE PHASE  ·  As of Today", colour=_TEAL)
            _data_row("Phase", phase["_phase_name"],
                      lbl_bg=_PHASE_BG, val_bg=_PHASE_BG, txt_col=_TEAL, bold_val=True)
            if phase.get("_phase_start") and phase.get("_phase_end"):
                _data_row("Phase Period",
                          f"{phase['_phase_start']}  –  {phase['_phase_end']}",
                          lbl_bg=_PHASE_BG, val_bg=_PHASE_BG, txt_col=_TEAL, bold_val=True)
            if phase.get("_phase_monthly"):
                _data_row("Monthly Rent", phase["_phase_monthly"],
                          lbl_bg=_PHASE_BG, val_bg=_PHASE_BG,
                          txt_col=_TEAL, bold_val=True, num_fmt='$#,##0.00')
            if phase.get("_phase_annual"):
                _data_row("Annual Rent", phase["_phase_annual"],
                          lbl_bg=_PHASE_BG, val_bg=_PHASE_BG,
                          txt_col=_TEAL, bold_val=True, num_fmt='$#,##0.00')
            if phase.get("_phase_psf"):
                _data_row("Rent per SF", phase["_phase_psf"],
                          lbl_bg=_PHASE_BG, val_bg=_PHASE_BG,
                          txt_col=_TEAL, bold_val=True, num_fmt='$#,##0.00')

        # ── Next Rent Escalation ──────────────────────────────────────────────
        if next_esc:
            _section_hdr("NEXT RENT ESCALATION", colour=_STEEL)
            if next_esc.get("_next_esc_name"):
                _data_row("Next Phase", next_esc["_next_esc_name"],
                          lbl_bg=_NEXT_BG, val_bg=_NEXT_BG,
                          txt_col=_STEEL, bold_val=True)
            if next_esc.get("_next_esc_date"):
                _data_row("Effective Date", next_esc["_next_esc_date"],
                          lbl_bg=_NEXT_BG, val_bg=_NEXT_BG,
                          txt_col=_STEEL, bold_val=True)
            if next_esc.get("_next_esc_monthly"):
                _data_row("New Monthly Rent", next_esc["_next_esc_monthly"],
                          lbl_bg=_NEXT_BG, val_bg=_NEXT_BG,
                          txt_col=_STEEL, bold_val=True, num_fmt='$#,##0.00')
            if next_esc.get("_next_esc_annual"):
                _data_row("New Annual Rent", next_esc["_next_esc_annual"],
                          lbl_bg=_NEXT_BG, val_bg=_NEXT_BG,
                          txt_col=_STEEL, num_fmt='$#,##0.00')
            if next_esc.get("_next_esc_psf"):
                _data_row("New Rent per SF", next_esc["_next_esc_psf"],
                          lbl_bg=_NEXT_BG, val_bg=_NEXT_BG,
                          txt_col=_STEEL, num_fmt='$#,##0.00')
            if next_esc.get("_next_esc_notes"):
                _data_row("Notes", next_esc["_next_esc_notes"],
                          lbl_bg=_NEXT_BG, val_bg=_NEXT_BG)

        # ── Total Occupancy Cost ──────────────────────────────────────────────
        if occ.get("_total_monthly"):
            _section_hdr("TOTAL OCCUPANCY COST  ·  Current Month (Estimated)", colour=_NAVY)
            base = phase.get("_phase_monthly") or record.monthly_rent
            if base:
                _data_row("Base Rent (Monthly)", base,
                          lbl_bg=_PHASE_BG, val_bg=_PHASE_BG,
                          txt_col=_TEAL, num_fmt='$#,##0.00')
            if occ.get("_cam_monthly"):
                _data_row("CAM / NNN (Monthly est.)", occ["_cam_monthly"],
                          num_fmt='$#,##0.00')
            if occ.get("_tax_monthly"):
                _data_row("Property Tax (Monthly est.)", occ["_tax_monthly"],
                          num_fmt='$#,##0.00')
            _data_row("TOTAL MONTHLY OCCUPANCY COST", occ["_total_monthly"],
                      lbl_bg=_PHASE_BG, val_bg=_PHASE_BG,
                      txt_col=_TEAL, bold_val=True, num_fmt='$#,##0.00')

        # ── Rent Schedule ─────────────────────────────────────────────────────
        if record.rent_schedule:
            today = date.today()
            _section_hdr("RENT SCHEDULE")
            for step in record.rent_schedule:
                s = _parse_date(step.start_date)
                e = _parse_date(step.end_date)
                is_current = bool(s and e and s <= today <= e)

                lbl = step.period or "Period"
                if step.start_date and step.end_date:
                    lbl += f"  ({step.start_date} – {step.end_date})"
                elif step.start_date:
                    lbl += f"  (from {step.start_date})"

                parts = []
                if step.monthly_rent:
                    parts.append(f"${step.monthly_rent:,.2f} / mo")
                if step.annual_rent:
                    parts.append(f"${step.annual_rent:,.0f} / yr")
                if step.rent_per_sf:
                    parts.append(f"${step.rent_per_sf:.2f} / SF")
                if step.notes:
                    parts.append(step.notes)
                val = "  ·  ".join(parts) if parts else "Free / $0"
                if is_current:
                    val += "   ◄ CURRENT"

                bg = _PHASE_BG if is_current else _LABEL_BG
                tc = _TEAL if is_current else "1A1A2E"
                _data_row(lbl, val, lbl_bg=bg, val_bg=bg,
                          txt_col=tc, bold_val=is_current)

        # ── Missing Provisions ────────────────────────────────────────────────
        if record.missing_provisions:
            _section_hdr("⚠  POTENTIAL MISSING PROVISIONS", colour=_MAROON)
            for provision in record.missing_provisions:
                _data_row("Missing", f"•  {provision}",
                          lbl_bg=_MISSING_BG, val_bg=_MISSING_BG,
                          txt_col=_MAROON)

        row += 4  # gap between tenant cards

    return row


# ── Section 3: Property Summary ───────────────────────────────────────────────

def _write_property_summary(ws, records: List[LeaseRecord], start_row: int = 1) -> int:
    row = start_row
    box = _box()

    def _section(label, colour=_STEEL):
        nonlocal row
        ws.merge_cells(f"A{row}:{LAST_COL_LTR}{row}")
        c = ws.cell(row=row, column=1, value=label)
        c.font      = _font(bold=True, size=10, colour=_WHITE)
        c.fill      = _fill(colour)
        c.alignment = Alignment(horizontal="left", vertical="center", indent=2)
        ws.row_dimensions[row].height = 22
        row += 1

    def _stat(label, value, fmt=None):
        nonlocal row
        lc = ws.cell(row=row, column=1, value=label)
        lc.font      = _font(size=10)
        lc.fill      = _fill(_LABEL_BG)
        lc.border    = box
        lc.alignment = Alignment(horizontal="left", vertical="center", indent=1)

        vc = ws.cell(row=row, column=2, value=value)
        vc.font      = _font(bold=True, size=10)
        vc.fill      = _fill(_WHITE)
        vc.border    = box
        vc.alignment = Alignment(horizontal="right", vertical="center")
        if fmt:
            vc.number_format = fmt
        ws.row_dimensions[row].height = 20
        row += 1

    def _alert_row(label, value, fill_obj):
        nonlocal row
        has_val = bool(value)
        lc = ws.cell(row=row, column=1, value=label)
        lc.font      = _font(bold=True, size=10, colour=_WHITE if has_val else "1A1A2E")
        lc.fill      = fill_obj if has_val else _fill(_LABEL_BG)
        lc.border    = box
        lc.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        vc = ws.cell(row=row, column=2, value=value)
        vc.font      = _font(bold=True, size=10, colour=_WHITE if has_val else "1A1A2E")
        vc.fill      = fill_obj if has_val else _fill(_WHITE)
        vc.border    = box
        vc.alignment = Alignment(horizontal="right", vertical="center")
        ws.row_dimensions[row].height = 20
        row += 1

    # Title bar
    ws.merge_cells(f"A{row}:{LAST_COL_LTR}{row}")
    today_str = date.today().strftime("%B %d, %Y")
    c = ws.cell(row=row, column=1, value=f"PROPERTY SUMMARY  ·  {today_str}")
    c.font      = _font(bold=True, size=14, colour=_WHITE)
    c.fill      = _fill(_NAVY)
    c.alignment = Alignment(horizontal="left", vertical="center", indent=2)
    ws.row_dimensions[row].height = 36
    row += 2

    # Base rent totals
    total_sf  = sum(r.sf for r in records if r.sf) or 0.0
    total_mon = sum(r.monthly_rent for r in records if r.monthly_rent) or 0.0
    total_ann = sum(r.annual_rent  for r in records if r.annual_rent)  or 0.0
    if not total_ann and total_mon:
        total_ann = total_mon * 12
    if not total_mon and total_ann:
        total_mon = total_ann / 12

    # Use current phase rent where available
    phase_mon = sum(_current_phase(r).get("_phase_monthly") or 0 for r in records)
    phase_ann = sum(_current_phase(r).get("_phase_annual")  or 0 for r in records)

    # Total occupancy cost (base + CAM + tax for all records that have it)
    occ_totals = [
        _occupancy_cost(r, _current_phase(r).get("_phase_monthly"))
        for r in records
    ]
    total_occ_mon = sum(o.get("_total_monthly") or 0 for o in occ_totals)
    if total_occ_mon == 0:
        total_occ_mon = None

    avg_psf = (phase_ann / total_sf) if total_sf and phase_ann else (
              (total_ann / total_sf) if total_sf and total_ann else None)

    today = date.today()
    expiring_90  = sum(1 for r in records if _parse_date(r.lease_end) and
                       0 <= (_parse_date(r.lease_end) - today).days < 90)
    expiring_365 = sum(1 for r in records if _parse_date(r.lease_end) and
                       90 <= (_parse_date(r.lease_end) - today).days < 365)

    _section("OVERALL STATISTICS")
    _stat("Total Lease Records",                  len(records))
    _stat("Total Rentable SF",                    total_sf or None,   '#,##0')
    _stat("Current Monthly Base Rent",            phase_mon or total_mon or None, '$#,##0.00')
    _stat("Current Annual Base Rent",             phase_ann or total_ann or None, '$#,##0.00')
    if total_occ_mon:
        _stat("Total Monthly Occupancy Cost (w/ CAM & Tax)", total_occ_mon, '$#,##0.00')
    _stat("Average Base Rent / SF (current)",     avg_psf,            '$#,##0.00')
    row += 1

    _section("LEASE EXPIRY ALERTS", colour=_NAVY)
    _alert_row("Expiring within 90 days",         expiring_90,  _RED_FILL)
    _alert_row("Expiring within 90–365 days",     expiring_365, _AMBER_FILL)
    row += 1

    lease_types: dict = {}
    for r in records:
        key = r.lease_type or "Unknown"
        lease_types[key] = lease_types.get(key, 0) + 1
    if lease_types:
        _section("LEASE TYPE BREAKDOWN")
        for lt, cnt in sorted(lease_types.items()):
            _stat(lt, cnt)
        row += 1

    statuses: dict = {}
    for r in records:
        key = r.status or "Unknown"
        statuses[key] = statuses.get(key, 0) + 1
    if statuses:
        _section("STATUS BREAKDOWN")
        for st, cnt in sorted(statuses.items()):
            _stat(st, cnt)

    return row
