"""
Lease Manager — Property Management Platform
Hierarchy: Corporations → Properties → Leases
Run: python3 -m streamlit run app.py --server.headless true
"""

import hashlib
import json
import os
import re
import tempfile
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

import altair as alt
import pandas as pd
import streamlit as st

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(page_title="Lease Manager", layout="wide",
                   initial_sidebar_state="expanded")

# Bootstrap API key from Streamlit secrets (Streamlit Cloud) or env var
if not os.environ.get("ANTHROPIC_API_KEY"):
    try:
        key = st.secrets.get("ANTHROPIC_API_KEY", "")
        if key:
            os.environ["ANTHROPIC_API_KEY"] = key
    except Exception:
        pass

# ── Password gate ─────────────────────────────────────────────────────────────

def _check_password() -> bool:
    """Return True when authenticated (or no APP_PASSWORD secret is configured)."""
    try:
        pwd_secret = st.secrets.get("APP_PASSWORD", "")
    except Exception:
        return True
    if not pwd_secret:
        return True
    if st.session_state.get("_authenticated"):
        return True

    _, col, _ = st.columns([2, 3, 2])
    with col:
        st.markdown("""
        <div style="text-align:center;padding:3rem 0 1.5rem">
            <div style="width:52px;height:52px;background:#01cc74;border-radius:12px;
                        display:inline-flex;align-items:center;justify-content:center;
                        font-size:1.5rem;font-weight:900;color:#182c4c;margin-bottom:.8rem">L</div>
            <div style="font-size:1.4rem;font-weight:800;color:#111c30">Lease Manager</div>
            <div style="font-size:.85rem;color:#8590ab;margin-top:.3rem">Enter password to continue</div>
        </div>""", unsafe_allow_html=True)
        with st.container(border=True):
            pwd = st.text_input("Password", type="password",
                                placeholder="Enter password…", label_visibility="collapsed")
            if st.button("Continue →", type="primary", use_container_width=True):
                if pwd == pwd_secret:
                    st.session_state["_authenticated"] = True
                    st.rerun()
                else:
                    st.error("Incorrect password.")
    return False


# ── CSS — DoorLoop design system ─────────────────────────────────────────────
# Colors: navy #2f3e83, black #182c4c, green #01cc74, blue #3185fc, bg #f5f6fa
st.markdown("""
<style>
* { box-sizing: border-box; }
html, body, [class*="css"] {
    font-family: -apple-system, BlinkMacSystemFont, 'Inter', 'Segoe UI',
                 Roboto, Helvetica Neue, sans-serif;
    font-size: 14px; color: #182c4c; -webkit-font-smoothing: antialiased;
}
.main .block-container { padding-top: 1.5rem; padding-bottom: 2.5rem; max-width: 1400px; }

/* ── App background ──────────────────────────────────────────────────────── */
[data-testid="stAppViewContainer"] { background: #f0f2f7; }

/* ── Sidebar ─────────────────────────────────────────────────────────────── */
[data-testid="stSidebar"] { background: #111c30 !important; border-right: none; }
[data-testid="stSidebar"] * { color: #8fa5c2 !important; }
[data-testid="stSidebar"] .stButton > button {
    background: transparent !important; border: none !important;
    color: #8fa5c2 !important; text-align: left !important;
    padding: 0.45rem 1rem !important; font-size: 0.83rem !important;
    width: 100%; border-radius: 7px !important; margin: 1px 0 !important;
    font-weight: 500 !important; transition: background 0.15s, color 0.15s !important;
}
[data-testid="stSidebar"] .stButton > button:hover {
    background: rgba(49,133,252,0.18) !important; color: #e8f0fc !important;
}

/* ── Primary button (main content) ──────────────────────────────────────── */
section.main [data-testid="stButton"] button[kind="primary"] {
    background: #01cc74 !important; border: none !important;
    color: #063d21 !important; font-weight: 700 !important;
    border-radius: 8px !important; letter-spacing: -0.01em !important;
}
section.main [data-testid="stButton"] button[kind="primary"]:hover {
    background: #00b564 !important; box-shadow: 0 2px 8px rgba(1,204,116,.25) !important;
}
section.main [data-testid="stButton"] button[kind="secondary"] {
    border-radius: 8px !important; font-weight: 600 !important;
    border-color: #dde1ec !important; color: #3d4b66 !important;
}

/* ── Cards ───────────────────────────────────────────────────────────────── */
.dl-card {
    background: #fff; border-radius: 12px; padding: 1.25rem 1.5rem;
    border: 1px solid #e8ecf5;
    box-shadow: 0 1px 3px rgba(18,36,80,0.06), 0 4px 16px rgba(18,36,80,0.04);
    margin-bottom: 1rem;
}
.dl-card h4 {
    margin: 0 0 0.9rem; font-size: 0.67rem; font-weight: 700;
    text-transform: uppercase; letter-spacing: 0.09em; color: #8590ab;
}
.content-card {
    background: #fff; border-radius: 12px; padding: 1.25rem 1.5rem;
    border: 1px solid #e8ecf5;
    box-shadow: 0 1px 3px rgba(18,36,80,0.06), 0 4px 16px rgba(18,36,80,0.04);
    margin-bottom: 1rem;
}
.content-card h4 {
    margin: 0 0 0.8rem; font-size: 0.67rem; font-weight: 700;
    text-transform: uppercase; letter-spacing: 0.09em; color: #8590ab;
}
.ls-card {
    background: #fff; border-radius: 12px; padding: 0.85rem 1.1rem;
    border: 1px solid #e8ecf5;
    box-shadow: 0 1px 3px rgba(18,36,80,0.06), 0 4px 16px rgba(18,36,80,0.04);
    margin-bottom: 1rem;
}

/* ── Extension / Addendum cards ─────────────────────────────────────────── */
.ext-timeline {
    position: relative; padding-left: 2rem; margin-bottom: 0;
}
.ext-timeline::before {
    content: ""; position: absolute; left: .65rem; top: 0; bottom: 0;
    width: 2px; background: linear-gradient(#e2e8f5, #c8d5e8);
}
.ext-card {
    position: relative; background: #fff; border-radius: 12px;
    padding: 1.1rem 1.3rem; border: 1px solid #e8dfc8;
    box-shadow: 0 0 6px 1px rgba(180,140,40,.07);
    margin-bottom: 1.1rem;
}
.ext-card::before {
    content: ""; position: absolute; left: -1.6rem; top: 1.1rem;
    width: 12px; height: 12px; border-radius: 50%;
    background: #d4a017; border: 2px solid #fff;
    box-shadow: 0 0 0 2px #d4a017;
}
.ext-badge {
    display: inline-block; font-size: .68rem; font-weight: 700;
    letter-spacing: .07em; text-transform: uppercase;
    padding: .18rem .6rem; border-radius: 20px;
    background: #fef3c7; color: #92400e; margin-right: .5rem;
}
.ext-meta { font-size: .78rem; color: #64748b; margin: .25rem 0 .7rem; }
.ext-summary { font-size: .88rem; color: #334155; line-height: 1.55; margin-bottom: .8rem; }
.ext-field-row {
    display: flex; gap: .5rem; align-items: baseline;
    font-size: .82rem; padding: .3rem 0; border-bottom: 1px solid #f1f5f9;
}
.ext-field-row:last-child { border-bottom: none; }
.ext-field-label { color: #64748b; width: 9rem; flex-shrink: 0; }
.ext-field-old { color: #94a3b8; text-decoration: line-through; margin-right: .3rem; }
.ext-field-new { color: #182c4c; font-weight: 600; }
.step-ext {
    background: #fef9ec !important; border-left: 3px solid #d4a017 !important;
}
.preview-card {
    background: #fffbeb; border: 1px solid #e8dfc8; border-radius: 12px;
    padding: 1.1rem 1.3rem; margin-bottom: 1rem;
}
.preview-card h4 { color: #92400e; font-size: .75rem; text-transform: uppercase;
    letter-spacing: .08em; font-weight: 700; margin: 0 0 .7rem; }

/* ── KPI tiles ───────────────────────────────────────────────────────────── */
.kpi-tile {
    background: #fff; border-radius: 12px; padding: 1.1rem 1.25rem;
    border: 1px solid #e8ecf5;
    box-shadow: 0 1px 3px rgba(18,36,80,0.06), 0 4px 16px rgba(18,36,80,0.04);
    display: flex; align-items: center; gap: 0.9rem;
}
.kpi-icon {
    width: 44px; height: 44px; border-radius: 10px; flex-shrink: 0;
    display: flex; align-items: center; justify-content: center;
}
.kpi-sym {
    font-size: 0.88rem; font-weight: 900; line-height: 1; letter-spacing: -0.02em;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}
.kpi-icon.green  { background: #e0faf0; } .kpi-icon.green  .kpi-sym { color: #00955a; }
.kpi-icon.blue   { background: #dbeaff; } .kpi-icon.blue   .kpi-sym { color: #1565d8; }
.kpi-icon.amber  { background: #fff4e3; } .kpi-icon.amber  .kpi-sym { color: #c47600; }
.kpi-icon.red    { background: #ffedf4; } .kpi-icon.red    .kpi-sym { color: #c0005a; }
.kpi-icon.purple { background: #f0eeff; } .kpi-icon.purple .kpi-sym { color: #6c40c0; }
.kpi-icon.navy   { background: #eceef5; } .kpi-icon.navy   .kpi-sym { color: #2f3e83; }
.kpi-body .kv-val { font-size: 1.3rem; font-weight: 800; color: #111c30; line-height: 1.15;
                    letter-spacing: -0.02em; }
.kpi-body .kv-lbl { font-size: 0.67rem; color: #8590ab; font-weight: 700; margin-top: 3px;
                    text-transform: uppercase; letter-spacing: 0.07em; }
.kpi-body .kv-sub { font-size: 0.68rem; color: #a8b4cb; margin-top: 2px; }

/* ── Page header ─────────────────────────────────────────────────────────── */
.page-hdr {
    background: #fff; border-radius: 12px; padding: 1.1rem 1.5rem;
    margin-bottom: 1.1rem; border: 1px solid #e8ecf5;
    box-shadow: 0 1px 3px rgba(18,36,80,0.06), 0 4px 16px rgba(18,36,80,0.04);
}
.page-hdr h1 { margin: 0; font-size: 1.25rem; color: #111c30; font-weight: 800;
               letter-spacing: -0.02em; }
.page-hdr .sub { font-size: 0.77rem; color: #8590ab; margin: 0.2rem 0 0; }

/* ── Section labels ──────────────────────────────────────────────────────── */
.section-title {
    font-size: 0.67rem; font-weight: 700; text-transform: uppercase;
    letter-spacing: 0.09em; color: #a8b4cb; margin: 0.9rem 0 0.5rem;
}
.tab-section {
    font-size: 0.67rem; font-weight: 700; text-transform: uppercase;
    letter-spacing: 0.08em; color: #3185fc; background: #dbeaff;
    border-radius: 5px; padding: 0.22rem 0.6rem; display: inline-block;
    margin: 0.9rem 0 0.35rem;
}

/* ── Alert / activity rows ───────────────────────────────────────────────── */
.alert-row {
    display: flex; align-items: center; gap: 0.75rem;
    padding: 0.7rem 0.9rem; border-radius: 8px; margin-bottom: 0.3rem;
    background: #f5f6fa; border: 1px solid #eceef5;
}
.alert-row .ar-icon {
    width: 34px; height: 34px; border-radius: 8px; flex-shrink: 0;
    display: flex; align-items: center; justify-content: center; font-size: 0.9rem;
}
.alert-row .ar-body { flex: 1; min-width: 0; }
.alert-row .ar-title { font-size: 0.84rem; font-weight: 700; color: #182c4c; }
.alert-row .ar-sub   { font-size: 0.72rem; color: #727494; margin-top: 1px; }

/* ── Entity cards ────────────────────────────────────────────────────────── */
.entity-card {
    background: #fff; border-radius: 12px; padding: 1rem 1.35rem 1rem;
    border: 1px solid #e8ecf5; border-left: 4px solid #3185fc;
    box-shadow: 0 1px 3px rgba(18,36,80,0.06), 0 4px 16px rgba(18,36,80,0.04);
    margin-bottom: 0;
}
.entity-card.alert { border-left-color: #e8003d; }
.entity-card.warn  { border-left-color: #f29a16; }
.entity-card .ec-name { font-size: 0.97rem; font-weight: 800; color: #111c30; margin: 0 0 0.1rem;
                        letter-spacing: -0.01em; }
.entity-card .ec-sub  { font-size: 0.73rem; color: #8590ab; margin-bottom: 0.65rem; }
.entity-card .ec-row  { display: flex; gap: 1.8rem; flex-wrap: wrap; }
.entity-card .ec-row .s .sv { font-weight: 800; color: #2f3e83; font-size: 0.9rem;
                               letter-spacing: -0.01em; }
.entity-card .ec-row .s .sl { color: #a8b4cb; font-size: 0.62rem; text-transform: uppercase;
                               letter-spacing: 0.06em; margin-top: 1px; }

/* ── Phase / Next blocks ─────────────────────────────────────────────────── */
.phase-block {
    background: #e0faf0; border-radius: 10px; padding: 1rem 1.2rem;
    border-left: 4px solid #01cc74;
}
.phase-block .pname { font-size: 0.82rem; font-weight: 700; color: #00a25b; }
.phase-block .pval  { font-size: 1.5rem; font-weight: 800; color: #009952; line-height: 1.2; }
.phase-block .psub  { font-size: 0.75rem; color: #00a25b; }
.next-block {
    background: #dbeaff; border-radius: 10px; padding: 1rem 1.2rem;
    border-left: 4px solid #3185fc;
}
.next-block .nname { font-size: 0.82rem; font-weight: 700; color: #1251ad; }
.next-block .nval  { font-size: 1.2rem; font-weight: 700; color: #1251ad; line-height: 1.2; }
.next-block .nsub  { font-size: 0.75rem; color: #3185fc; }

/* ── KV rows ─────────────────────────────────────────────────────────────── */
.kv {
    display: flex; gap: 0.5rem; padding: 0.28rem 0; font-size: 0.855rem;
    border-bottom: 1px solid #f5f6fa;
}
.kv:last-child { border-bottom: none; }
.kv .k { color: #727494; font-weight: 600; min-width: 178px; flex-shrink: 0; }
.kv .v { color: #182c4c; }
.kv .np { color: #c8cfe0; font-style: italic; font-size: 0.82rem; }

/* ── Badges ──────────────────────────────────────────────────────────────── */
.badge { display: inline-block; padding: 3px 9px; border-radius: 20px;
         font-size: 0.69rem; font-weight: 700; }
.badge-red    { background: #ffedf4; color: #c0005a; }
.badge-amber  { background: #fff4e3; color: #9a5e00; }
.badge-green  { background: #e0faf0; color: #00a25b; }
.badge-blue   { background: #dbeaff; color: #1251ad; }
.badge-gray   { background: #eceef5; color: #545454; }
.badge-warn   { background: #ffedf4; color: #c0005a; }

/* ── Stat tile ───────────────────────────────────────────────────────────── */
.stat-tile {
    background: #fff; border-radius: 10px; padding: 0.9rem 1rem;
    text-align: center; border: 1px solid #eceef5;
    box-shadow: 0 0 5px 1px rgba(47,62,131,0.05);
}
.stat-tile .val { font-size: 1.3rem; font-weight: 800; color: #182c4c; }
.stat-tile .lbl { font-size: 0.67rem; color: #9aa5bb; text-transform: uppercase;
                   letter-spacing: 0.05em; margin-top: 2px; }

/* ── Provision gap rows ──────────────────────────────────────────────────── */
.prov-missing {
    display: flex; align-items: center; gap: 0.5rem; padding: 0.35rem 0.7rem;
    border-radius: 6px; background: #ffedf4; margin: 0.2rem 0;
    font-size: 0.82rem; color: #c0005a; border: 1px solid #ffd0e5;
}
.prov-ok {
    display: flex; align-items: center; gap: 0.5rem; padding: 0.35rem 0.7rem;
    border-radius: 6px; background: #e0faf0; margin: 0.2rem 0;
    font-size: 0.82rem; color: #00a25b; border: 1px solid #b3f0d4;
}

/* ── Streamlit widget overrides ──────────────────────────────────────────── */
[data-testid="stTabs"] [role="tab"] {
    font-size: 0.84rem !important; font-weight: 600 !important;
    color: #727494 !important; padding: 0.5rem 0.85rem !important;
}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    color: #2f3e83 !important; border-bottom-color: #3185fc !important;
}
div[data-testid="stDataFrame"] { border-radius: 8px; overflow: hidden; }

#MainMenu { visibility:hidden; } footer { visibility:hidden; } header { visibility:hidden; }
</style>
""", unsafe_allow_html=True)


# ── Extraction cache (avoids repeat API calls for the same batch of files) ─────

_CACHE_DIR = Path(".lease_cache")

def _batch_key(all_file_bytes: list) -> str:
    """Order-independent cache key for a set of uploaded files."""
    hashes = sorted(hashlib.sha256(b).hexdigest() for b in all_file_bytes)
    return hashlib.sha256("|".join(hashes).encode()).hexdigest()

def _cache_get(all_file_bytes: list):
    p = _CACHE_DIR / f"{_batch_key(all_file_bytes)}.json"
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            return None
    return None

def _cache_put(all_file_bytes: list, records_data: list):
    _CACHE_DIR.mkdir(exist_ok=True)
    (_CACHE_DIR / f"{_batch_key(all_file_bytes)}.json").write_text(
        json.dumps(records_data)
    )


# ── Data ──────────────────────────────────────────────────────────────────────

DATA_FILE = Path("portfolio.json")

def _load() -> dict:
    if DATA_FILE.exists():
        try:
            raw = json.loads(DATA_FILE.read_text())
            if "corporation_name" in raw and "corporations" not in raw:
                cid = str(uuid.uuid4())[:8]
                raw = {"corporations": {cid: {
                    "id": cid, "name": raw.get("corporation_name", "My Portfolio"),
                    "properties": raw.get("properties", {}),
                }}}
            return raw
        except Exception:
            pass
    return {"corporations": {}}

def _save(data: dict):
    DATA_FILE.write_text(json.dumps(data, default=str, indent=2))

def _data() -> dict:
    if "data" not in st.session_state:
        st.session_state["data"] = _load()
    return st.session_state["data"]

def _commit():
    _save(st.session_state["data"])

def _corps() -> dict:
    return _data().get("corporations", {})

def _corp(cid) -> Optional[dict]:
    return _corps().get(cid)

def _prop(cid, pid) -> Optional[dict]:
    c = _corp(cid)
    return c["properties"].get(pid) if c else None


# ── Navigation ────────────────────────────────────────────────────────────────

def _nav() -> dict:
    if "nav" not in st.session_state:
        st.session_state["nav"] = {"view": "home", "corp_id": None,
                                    "prop_id": None, "lease_idx": None}
    return st.session_state["nav"]

def _go(view, corp_id=None, prop_id=None, lease_idx=None):
    st.session_state["nav"] = {"view": view, "corp_id": corp_id,
                                "prop_id": prop_id, "lease_idx": lease_idx}
    st.rerun()

def _sb_expanded(key: str) -> set:
    k = f"sb_exp_{key}"
    if k not in st.session_state:
        st.session_state[k] = set()
    return st.session_state[k]

def _sb_toggle(key: str, value: str):
    s = _sb_expanded(key)
    if value in s: s.discard(value)
    else: s.add(value)


# ── Utilities ─────────────────────────────────────────────────────────────────

def _parse_date(s) -> Optional[date]:
    if not s:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(s).strip(), fmt).date()
        except ValueError:
            continue
    return None

_OPT_NUMWORDS = {
    'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
    'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
}

def _add_years(d: date, yrs: int) -> date:
    try:
        return d.replace(year=d.year + yrs)
    except ValueError:
        return d.replace(year=d.year + yrs, day=28)

def _parse_option_periods(renewal_text: str, lease_end) -> list:
    """Parse renewal_options text → [{name, start, end}, ...]."""
    if not renewal_text or not lease_end:
        return []
    t = renewal_text.lower()
    count = None
    m = re.search(r'\((\d+)\)\s*option', t)
    if m: count = int(m.group(1))
    if count is None:
        for word, n in _OPT_NUMWORDS.items():
            if re.search(rf'\b{word}\b[^.]*option', t):
                count = n; break
    if count is None:
        m = re.search(r'(\d+)\s*option', t)
        if m: count = int(m.group(1))
    dur = None
    all_paren = re.findall(r'\((\d+)\)\s*-?\s*year', t)
    if all_paren: dur = int(all_paren[-1])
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


def _effective_end_date(record) -> Optional[date]:
    """Effective end date for days-remaining: active rent step > active option period
    > last option end (holdover) > original lease_end."""
    today = date.today()
    if isinstance(record, dict):
        base = _parse_date(record.get("lease_end") or "")
        schedule = record.get("rent_schedule") or []
        steps = [
            (_parse_date(s.get("start_date") or ""), _parse_date(s.get("end_date") or ""))
            for s in schedule if isinstance(s, dict)
        ]
        renewal_text = record.get("renewal_options") or ""
    else:
        base = _parse_date(record.lease_end)
        schedule = record.rent_schedule or []
        steps = [(_parse_date(s.start_date), _parse_date(s.end_date)) for s in schedule]
        renewal_text = getattr(record, "renewal_options", "") or ""
    for s, e in steps:
        if s and e and s <= today <= e:
            return e if (base is None or e > base) else base
    if base and today > base:
        opts = _parse_option_periods(renewal_text, base)
        for opt in opts:
            if opt['start'] <= today <= opt['end']:
                return opt['end']
        if opts:
            return opts[-1]['end']
    return base

def _money(v) -> str:
    return f"${v:,.2f}" if v is not None else "—"

def _get_option_state(record) -> dict:
    """Return option/holdover status for display."""
    today = date.today()
    if isinstance(record, dict):
        base = _parse_date(record.get("lease_end") or "")
        renewal_text = record.get("renewal_options") or ""
    else:
        base = _parse_date(record.lease_end)
        renewal_text = getattr(record, "renewal_options", "") or ""
    if not base or today <= base:
        return {"state": "active"}
    opts = _parse_option_periods(renewal_text, base)
    for i, opt in enumerate(opts):
        if opt['start'] <= today <= opt['end']:
            return {"state": "option", "label": opt['name'], "end": opt['end']}
    if opts:
        return {"state": "holdover", "since": opts[-1]['end']}
    return {"state": "expired"}

def _days_badge(days: Optional[int], option_state: Optional[dict] = None) -> str:
    if days is None: return ""
    if option_state:
        s = option_state.get("state", "active")
        if s == "holdover":
            return '<span class="badge badge-red">Holdover</span>'
        if s == "option":
            label = option_state.get("label", "Option")
            if days > 365: return f'<span class="badge badge-green">{label}</span>'
            if days > 90:  return f'<span class="badge badge-amber">{label}</span>'
            return             f'<span class="badge badge-red">{label} — {days}d left</span>'
        if s == "expired":
            return '<span class="badge badge-red">Expired</span>'
    if days < 0:   return '<span class="badge badge-red">Expired</span>'
    if days < 90:  return f'<span class="badge badge-red">{days}d left</span>'
    if days < 365: return f'<span class="badge badge-amber">{days}d left</span>'
    return             f'<span class="badge badge-green">{days}d left</span>'

def _kpi(icon, color, val, lbl, sub=""):
    sub_html = f'<div class="kv-sub">{sub}</div>' if sub else ""
    return (f'<div class="kpi-tile">'
            f'<div class="kpi-icon {color}"><span class="kpi-sym">{icon}</span></div>'
            f'<div class="kpi-body">'
            f'<div class="kv-val">{val}</div>'
            f'<div class="kv-lbl">{lbl}</div>'
            f'{sub_html}'
            f'</div></div>')

def _stat(val, lbl):
    return f'<div class="stat-tile"><div class="val">{val}</div><div class="lbl">{lbl}</div></div>'

def _kv(label, value, show_absent=True):
    if value is None or (isinstance(value, str) and not value.strip()):
        if not show_absent:
            return ""
        return (f'<div class="kv"><span class="k">{label}</span>'
                f'<span class="v np">Not Present</span></div>')
    return (f'<div class="kv"><span class="k">{label}</span>'
            f'<span class="v">{value}</span></div>')

def _section(title):
    return f'<div class="tab-section">{title}</div>'

def _load_helpers():
    from extractor.excel_writer import _current_phase, _next_escalation, _occupancy_cost
    from extractor.parsers import parse_file
    from extractor.extractor import extract_lease_data
    from extractor.excel_writer import write_excel
    return parse_file, extract_lease_data, write_excel, _current_phase, _next_escalation, _occupancy_cost


def _export_excel_bytes(leases_raw: list) -> bytes:
    import io
    from extractor.models import LeaseRecord
    from extractor.excel_writer import write_excel
    records = [LeaseRecord(**d) for d in leases_raw]
    buf = io.BytesIO()
    write_excel(records, buf)
    return buf.getvalue()

def _agg_leases(leases_raw: list, today: date) -> dict:
    _, _, _, cp, _, oc = _load_helpers()
    from extractor.models import LeaseRecord
    total_sf = base_mon = occ_mon = n_exp = 0
    min_days = None
    for l in leases_raw:
        try:
            r = LeaseRecord(**l)
        except Exception:
            continue
        ph = cp(r)
        o  = oc(r, ph.get("_phase_monthly"))
        total_sf += r.sf or 0
        base_mon += ph.get("_phase_monthly") or r.monthly_rent or 0
        occ_mon  += o.get("_total_monthly") or 0
        ed = _effective_end_date(r)
        if ed:
            d = (ed - today).days
            if min_days is None or d < min_days:
                min_days = d
            if 0 <= d < 365:
                n_exp += 1
    return {"total_sf": total_sf, "base_mon": base_mon, "occ_mon": occ_mon,
            "n_exp": n_exp, "min_days": min_days}


# ── Dialogs ───────────────────────────────────────────────────────────────────

@st.dialog("Add Corporation")
def _dialog_add_corp():
    with st.form("add_corp"):
        name = st.text_input("Corporation / Entity Name *", placeholder="Akkawi Capital Group")
        submitted = st.form_submit_button("Add Corporation", type="primary")
        if submitted:
            if not name.strip():
                st.error("Name is required.")
            else:
                cid = str(uuid.uuid4())[:8]
                _data()["corporations"][cid] = {"id": cid, "name": name.strip(), "properties": {}}
                _commit()
                _go("corporation", corp_id=cid)


@st.dialog("Edit Corporation")
def _dialog_edit_corp(cid: str):
    corp = _corp(cid)
    if not corp:
        return
    with st.form("edit_corp"):
        name = st.text_input("Name", value=corp["name"])
        col1, col2 = st.columns(2)
        save   = col1.form_submit_button("Save", type="primary")
        delete = col2.form_submit_button("Delete Corporation", type="secondary")
        if save and name.strip():
            corp["name"] = name.strip()
            _commit(); st.rerun()
        if delete:
            del _data()["corporations"][cid]
            _commit(); _go("home")


@st.dialog("Add Property")
def _dialog_add_property(corp_id: str):
    with st.form("add_prop"):
        name     = st.text_input("Property Name *", placeholder="123 Main Street")
        address  = st.text_input("Address", placeholder="123 Main St, Los Angeles, CA 90001")
        p_type   = st.selectbox("Type", ["Retail","Office","Industrial","Mixed Use","Multifamily","Other"])
        total_sf = st.number_input("Total Rentable SF", min_value=0, value=0, step=500)
        notes    = st.text_area("Notes", height=70)
        submitted = st.form_submit_button("Add Property", type="primary")
        if submitted:
            if not name.strip():
                st.error("Property name is required.")
            else:
                pid = str(uuid.uuid4())[:8]
                _corp(corp_id)["properties"][pid] = {
                    "id": pid, "name": name.strip(), "address": address.strip(),
                    "type": p_type, "total_sf": total_sf or None,
                    "notes": notes.strip(), "leases": [],
                }
                _commit()
                _go("property", corp_id=corp_id, prop_id=pid)


@st.dialog("Edit Lease", width="large")
def _dialog_edit_lease(corp_id: str, prop_id: str, lease_idx: int):
    prop = _prop(corp_id, prop_id)
    if not prop or lease_idx >= len(prop["leases"]):
        st.error("Lease not found."); return
    raw = prop["leases"][lease_idx]

    def _fi(key, label, **kw):
        return st.text_input(label, value=raw.get(key) or "", key=f"el_{key}", **kw)
    def _fn(key, label, fmt="%.2f", **kw):
        v = raw.get(key)
        return st.number_input(label, value=float(v) if v is not None else 0.0,
                               format=fmt, key=f"el_{key}", **kw)
    def _fta(key, label, h=80):
        return st.text_area(label, value=raw.get(key) or "", height=h, key=f"el_{key}")

    t1, t2, t3, t4, t5 = st.tabs(["Parties & Term", "Rent", "Expenses", "Concessions & Options", "Notes"])

    with t1:
        c1, c2 = st.columns(2)
        with c1:
            tenant_name       = _fi("tenant_name", "Tenant (Trade Name)")
            tenant_legal_name = _fi("tenant_legal_name", "Tenant Legal Entity")
            landlord_name     = _fi("landlord_name", "Landlord Name")
            guarantors        = _fi("guarantors", "Guarantors")
            suite             = _fi("suite", "Suite / Unit")
        with c2:
            lease_start      = _fi("lease_start", "Lease Start (MM/DD/YYYY)", placeholder="01/01/2024")
            lease_end        = _fi("lease_end", "Lease End (MM/DD/YYYY)", placeholder="12/31/2028")
            possession_date  = _fi("possession_date", "Possession Date")
            rent_comm        = _fi("rent_commencement_date", "Rent Commencement Date")
            total_term       = _fn("total_term_months", "Total Term (months)", fmt="%g", min_value=0.0)
        c3, c4 = st.columns(2)
        with c3:
            sf         = _fn("sf", "Rentable SF", fmt="%g", min_value=0.0)
            usable_sf  = _fn("usable_sf", "Usable SF", fmt="%g", min_value=0.0)
            lease_type = st.selectbox("Lease Type", ["NNN","Gross","Modified Gross","Double Net","Industrial Gross","Other",""],
                                      index=["NNN","Gross","Modified Gross","Double Net","Industrial Gross","Other",""].index(raw.get("lease_type") or ""),
                                      key="el_lease_type")
        with c4:
            status     = st.selectbox("Status", ["Active","Expired","Pending","Holdover","Terminated",""],
                                      index=["Active","Expired","Pending","Holdover","Terminated",""].index(raw.get("status") or ""),
                                      key="el_status")
            governing_law = _fi("governing_law", "Governing Law")
            property_address = _fi("property_address", "Property Address")

    with t2:
        c1, c2 = st.columns(2)
        with c1:
            monthly_rent   = _fn("monthly_rent", "Monthly Rent ($)", min_value=0.0)
            annual_rent    = _fn("annual_rent", "Annual Rent ($)", min_value=0.0)
            rent_per_sf    = _fn("rent_per_sf", "Rent / SF / yr ($)", min_value=0.0)
            escalation_pct = _fn("escalation_pct", "Fixed Annual Escalation (%)", fmt="%.2f", min_value=0.0)
        with c2:
            rent_escalations   = _fta("rent_escalations", "Escalation Summary", h=80)
            cpi_adjustment     = _fi("cpi_adjustment", "CPI Adjustment")
            percentage_rent    = _fi("percentage_rent", "Percentage Rent")
            late_fee           = _fi("late_fee", "Late Fee")

    with t3:
        c1, c2 = st.columns(2)
        with c1:
            cam_charges      = _fta("cam_charges", "CAM Terms", h=70)
            cam_per_sf       = _fn("cam_per_sf", "CAM ($/SF/yr)", min_value=0.0)
            cam_cap          = _fi("cam_cap", "CAM Cap")
            cam_reconciliation = _fi("cam_reconciliation", "CAM Reconciliation")
        with c2:
            property_tax       = _fi("property_tax", "Property Tax Terms")
            property_tax_per_sf = _fn("property_tax_per_sf", "Property Tax ($/SF/yr)", min_value=0.0)
            utilities          = _fi("utilities_responsibility", "Utilities Responsibility")
            janitorial         = _fi("janitorial_responsibility", "Janitorial")
            management_fee     = _fi("management_fee", "Management Fee")

    with t4:
        c1, c2 = st.columns(2)
        with c1:
            free_rent        = _fi("free_rent", "Free Rent Description")
            free_rent_months = _fn("free_rent_months", "Free Rent Months", fmt="%g", min_value=0.0)
            ti_allowance     = _fi("ti_allowance", "TI Allowance")
            ti_per_sf        = _fn("ti_per_sf", "TI ($/SF)", min_value=0.0)
            security_deposit_amount = _fn("security_deposit_amount", "Security Deposit ($)", min_value=0.0)
        with c2:
            renewal_options    = _fta("renewal_options", "Renewal Options", h=60)
            termination_options = _fta("termination_options", "Early Termination", h=60)
            expansion_option   = _fta("expansion_option", "Expansion Option", h=60)
            rofr               = _fta("rofr", "Right of First Refusal", h=60)

    with t5:
        notes = _fta("notes", "Notes", h=120)
        missing_raw = st.text_area("Missing Provisions (one per line)",
                                   value="\n".join(raw.get("missing_provisions") or []),
                                   height=100, key="el_missing")

    st.markdown("")
    sc, cc = st.columns([1, 5])
    if sc.button("Save Changes", type="primary", use_container_width=True):
        def _put(key, val):
            raw[key] = val if val != "" and val != 0.0 else None

        _put("tenant_name", tenant_name.strip())
        _put("tenant_legal_name", tenant_legal_name.strip())
        _put("landlord_name", landlord_name.strip())
        _put("guarantors", guarantors.strip())
        _put("suite", suite.strip())
        _put("lease_start", lease_start.strip())
        _put("lease_end", lease_end.strip())
        _put("possession_date", possession_date.strip())
        _put("rent_commencement_date", rent_comm.strip())
        _put("total_term_months", total_term or None)
        _put("sf", sf or None)
        _put("usable_sf", usable_sf or None)
        _put("lease_type", lease_type or None)
        _put("status", status or None)
        _put("governing_law", governing_law.strip())
        _put("property_address", property_address.strip())
        _put("monthly_rent", monthly_rent or None)
        _put("annual_rent", annual_rent or None)
        _put("rent_per_sf", rent_per_sf or None)
        _put("escalation_pct", escalation_pct or None)
        _put("rent_escalations", rent_escalations.strip())
        _put("cpi_adjustment", cpi_adjustment.strip())
        _put("percentage_rent", percentage_rent.strip())
        _put("late_fee", late_fee.strip())
        _put("cam_charges", cam_charges.strip())
        _put("cam_per_sf", cam_per_sf or None)
        _put("cam_cap", cam_cap.strip())
        _put("cam_reconciliation", cam_reconciliation.strip())
        _put("property_tax", property_tax.strip())
        _put("property_tax_per_sf", property_tax_per_sf or None)
        _put("utilities_responsibility", utilities.strip())
        _put("janitorial_responsibility", janitorial.strip())
        _put("management_fee", management_fee.strip())
        _put("free_rent", free_rent.strip())
        _put("free_rent_months", free_rent_months or None)
        _put("ti_allowance", ti_allowance.strip())
        _put("ti_per_sf", ti_per_sf or None)
        _put("security_deposit_amount", security_deposit_amount or None)
        _put("renewal_options", renewal_options.strip())
        _put("termination_options", termination_options.strip())
        _put("expansion_option", expansion_option.strip())
        _put("rofr", rofr.strip())
        _put("notes", notes.strip())
        missing_list = [l.strip() for l in missing_raw.splitlines() if l.strip()]
        raw["missing_provisions"] = missing_list if missing_list else []
        _commit()
        st.rerun()
    if cc.button("Cancel", use_container_width=False):
        st.rerun()


@st.dialog("Add Extension / Addendum", width="large")
def _dialog_add_extension(corp_id: str, prop_id: str, lease_idx: int):
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        typed = st.text_input("Anthropic API Key", type="password", placeholder="sk-ant-...")
        if typed:
            os.environ["ANTHROPIC_API_KEY"] = typed
            api_key = typed

    prop = _prop(corp_id, prop_id)
    if not prop or lease_idx >= len(prop.get("leases", [])):
        st.error("Lease not found."); return
    existing = prop["leases"][lease_idx]

    st.markdown(
        f"**Tenant:** {existing.get('tenant_name','—')} &nbsp;·&nbsp; "
        f"**Current expiry:** {existing.get('lease_end','—')} &nbsp;·&nbsp; "
        f"**Suite:** {existing.get('suite','—')}",
        unsafe_allow_html=False,
    )
    st.caption("Upload the extension agreement, addendum, or amendment. Claude will extract only the changes.")

    uf = st.file_uploader(
        "Extension document",
        accept_multiple_files=False,
        type=["pdf","png","jpg","jpeg","tiff","tif"],
    )
    if not uf:
        return

    file_bytes = uf.getvalue()
    preview_key = f"ext_preview_{lease_idx}"

    # ── Extract (or load cached preview) ──────────────────────────────────────
    if st.button("Extract Changes", type="primary", disabled=not api_key):
        parse_file, _, _, _, _, _ = _load_helpers()
        from extractor.extractor import extract_extension_data
        suffix = Path(uf.name).suffix.lower()
        with st.spinner("Reading document and extracting changes…"):
            try:
                with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                    tmp.write(file_bytes); tmp_path = Path(tmp.name)
                content = parse_file(tmp_path)
                tmp_path.unlink(missing_ok=True)
                delta = extract_extension_data(content, existing, uf.name)
                st.session_state[preview_key] = delta
            except Exception as exc:
                st.error(f"Extraction failed: {exc}"); return

    delta = st.session_state.get(preview_key)
    if not delta:
        return

    # ── Preview ───────────────────────────────────────────────────────────────
    ext_type = delta.get("extension_type") or "Extension"
    eff_date = delta.get("effective_date") or "—"
    new_end  = delta.get("new_lease_end")
    summary  = delta.get("changes_summary") or ""
    steps    = delta.get("new_rent_steps") or []
    chg      = delta.get("changed_fields") or {}

    st.markdown(f'<span class="ext-badge">{ext_type}</span> &nbsp; Effective {eff_date}',
                unsafe_allow_html=True)

    if summary:
        st.info(summary)

    # Date change
    if new_end:
        old_end = existing.get("lease_end", "—")
        col1, col2 = st.columns(2)
        col1.metric("Current Expiry", old_end)
        col2.metric("New Expiry", new_end, delta=f"→ {new_end}")

    # New rent steps table
    if steps:
        st.markdown("**New Rent Schedule Steps**")
        import pandas as pd
        df = pd.DataFrame([{
            "Period": s.get("period",""), "Start": s.get("start_date",""),
            "End": s.get("end_date",""),
            "Monthly": f"${s['monthly_rent']:,.2f}" if s.get("monthly_rent") else "—",
            "Annual":  f"${s['annual_rent']:,.2f}"  if s.get("annual_rent")  else "—",
            "$/SF":    f"${s['rent_per_sf']:,.2f}"  if s.get("rent_per_sf")  else "—",
        } for s in steps])
        st.dataframe(df, use_container_width=True, hide_index=True)

    # Other changed fields
    display_skip = {"tenant_name","suite","sf","lease_start","status","source_file",
                    "rent_schedule","missing_provisions","extensions"}
    chg_display = {k: v for k, v in chg.items()
                   if v is not None and k not in display_skip}
    if chg_display:
        st.markdown("**Other Modified Terms**")
        for field, new_val in chg_display.items():
            old_val = existing.get(field)
            label   = field.replace("_", " ").title()
            if old_val and old_val != new_val:
                st.markdown(
                    f'<div class="ext-field-row">'
                    f'<span class="ext-field-label">{label}</span>'
                    f'<span class="ext-field-old">{str(old_val)[:80]}</span>'
                    f'<span style="color:#64748b;margin-right:.3rem">→</span>'
                    f'<span class="ext-field-new">{str(new_val)[:80]}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<div class="ext-field-row">'
                    f'<span class="ext-field-label">{label}</span>'
                    f'<span class="ext-field-new">{str(new_val)[:120]}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    st.markdown("---")
    ac, rc = st.columns([1, 1])
    with ac:
        if st.button("✓ Apply Extension", type="primary", use_container_width=True):
            from datetime import date as _date
            applied_date = _date.today().strftime("%m/%d/%Y")

            # Build extension record for history
            ext_record = {
                "source_file":    uf.name,
                "applied_date":   applied_date,
                "extension_type": ext_type,
                "effective_date": eff_date,
                "new_lease_end":  new_end,
                "new_rent_steps": steps,
                "changes_summary": summary,
                "changed_fields": chg,
            }

            # Apply to the lease
            lease = prop["leases"][lease_idx]

            if new_end:
                lease["lease_end"] = new_end

            # Append new rent steps, tagged with source
            if steps:
                existing_sched = lease.get("rent_schedule") or []
                for s in steps:
                    s["source"] = uf.name
                lease["rent_schedule"] = existing_sched + steps

            # Apply other changed fields (non-meta, non-schedule)
            skip_apply = {"rent_schedule", "missing_provisions", "extensions",
                          "source_file", "status"}
            for field, new_val in chg.items():
                if field not in skip_apply and new_val is not None:
                    lease[field] = new_val

            # Append to history
            history = lease.get("extensions") or []
            history.append(ext_record)
            lease["extensions"] = history

            _commit()
            st.session_state.pop(preview_key, None)
            st.success("Extension applied!"); st.rerun()

    with rc:
        if st.button("Cancel", use_container_width=True):
            st.session_state.pop(preview_key, None); st.rerun()


@st.dialog("Import Leases")
def _dialog_import(corp_id: str, prop_id: str):
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        typed = st.text_input("Anthropic API Key", type="password", placeholder="sk-ant-...")
        if typed:
            os.environ["ANTHROPIC_API_KEY"] = typed
            api_key = typed

    files = st.file_uploader(
        "Upload lease documents",
        accept_multiple_files=True,
        type=["pdf","xlsx","xls","csv","png","jpg","jpeg","tiff","tif"],
    )
    if not files:
        st.caption("PDF, Excel, CSV, or scanned images")
        return

    all_file_bytes = [uf.getvalue() for uf in files]
    is_cached = _cache_get(all_file_bytes) is not None
    if is_cached:
        st.caption(f"This exact set of files was extracted before — import is free (cached).")

    if st.button("Extract & Import", type="primary", disabled=not api_key):
        parse_file, _, _, _, _, _ = _load_helpers()
        from extractor.extractor import extract_lease_data_batch, _dedup
        from extractor.models import LeaseRecord
        records = []

        with st.status("Extracting...", expanded=True) as status:
            cached_data = _cache_get(all_file_bytes)
            if cached_data is not None:
                records = [LeaseRecord(**r) for r in cached_data]
                names = ", ".join(r.tenant_name for r in records if r.tenant_name) or "unknown"
                st.write(f"Loaded {len(records)} record(s) from cache (no API call): {names}")
            else:
                # Parse all files first, then extract as one batch so Claude can
                # merge base leases, riders, addenda, and extensions correctly.
                parsed_items = []
                tmps = []
                for uf, fb in zip(files, all_file_bytes):
                    suffix = Path(uf.name).suffix.lower()
                    try:
                        tmp_f = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
                        tmp_f.write(fb); tmp_f.close()
                        tmps.append(Path(tmp_f.name))
                        content = parse_file(Path(tmp_f.name))
                        parsed_items.append((content, uf.name))
                        st.write(f"Parsed **{uf.name}**")
                    except Exception as exc:
                        st.error(f"{uf.name}: {exc}")
                        tmps.append(None)

                if parsed_items:
                    n = len(parsed_items)
                    st.write(
                        f"Extracting {n} document{'s' if n > 1 else ''} as a batch"
                        + (" — Claude will merge related documents automatically…" if n > 1 else "…")
                    )
                    try:
                        records = extract_lease_data_batch(parsed_items)
                        if records:
                            _cache_put(all_file_bytes, [r.model_dump() for r in records])
                        else:
                            st.warning("Extraction returned no leases. Check the document or try re-importing.")
                        names = ", ".join(r.tenant_name for r in records if r.tenant_name) or "unknown"
                        st.write(f"Extracted {len(records)} record(s): {names}")
                    except Exception as exc:
                        st.error(f"Extraction failed: {exc}")

                for t in tmps:
                    if t and t.exists():
                        t.unlink()

        if records:
            # Dedup against leases already in this property (keyed by tenant+suite)
            prop = _prop(corp_id, prop_id)
            existing_keys = {
                ((l.get("tenant_name") or "").lower().strip(),
                 (l.get("suite") or "").lower().strip())
                for l in prop.get("leases", [])
            }
            new_only = [
                r for r in records
                if ((r.tenant_name or "").lower().strip(),
                    (r.suite or "").lower().strip()) not in existing_keys
            ]

            skipped = len(records) - len(new_only)
            for r in new_only:
                prop["leases"].append(r.model_dump())
            _commit()
            label = f"Imported {len(new_only)} lease(s)"
            if skipped:
                label += f" ({skipped} duplicate(s) skipped)"
            status.update(label=label, state="complete")
            st.rerun()


# ── Sidebar ───────────────────────────────────────────────────────────────────

def _sidebar():
    nav   = _nav()
    corps = _corps()

    with st.sidebar:
        st.markdown("""
        <div style="padding:1.2rem 1rem 0.7rem">
            <div style="display:flex;align-items:center;gap:.55rem">
                <div style="width:32px;height:32px;background:#01cc74;border-radius:8px;
                            display:flex;align-items:center;justify-content:center;
                            font-size:1rem;font-weight:900;color:#182c4c">L</div>
                <div>
                    <div style="font-size:1rem;font-weight:800;color:white;letter-spacing:-.01em">Lease Manager</div>
                    <div style="font-size:.62rem;color:#6a85a8;margin-top:1px;letter-spacing:.04em;text-transform:uppercase">Property Management</div>
                </div>
            </div>
        </div>""", unsafe_allow_html=True)

        st.markdown('<hr style="border-color:#243a55;margin:.4rem 0">', unsafe_allow_html=True)

        if st.button("⊞  Dashboard", key="sb_home", use_container_width=True):
            _go("home")

        st.markdown('<hr style="border-color:#243a55;margin:.4rem 0">', unsafe_allow_html=True)
        st.markdown('<div style="font-size:.61rem;color:#4a6585;font-weight:700;letter-spacing:.1em;padding:.1rem 1rem .2rem;text-transform:uppercase">Portfolio</div>',
                    unsafe_allow_html=True)

        exp_corps = _sb_expanded("corps")
        exp_props = _sb_expanded("props")

        for cid, corp in corps.items():
            is_corp_open = cid in exp_corps
            toggle = "▾" if is_corp_open else "▸"

            if st.button(f"{toggle}  {corp['name']}", key=f"sb_c_{cid}", use_container_width=True):
                _sb_toggle("corps", cid)
                _go("corporation", corp_id=cid)

            if is_corp_open:
                for pid, prop in corp.get("properties", {}).items():
                    is_prop_open = pid in exp_props
                    t2 = "  ▾" if is_prop_open else "  ▸"
                    n  = len(prop.get("leases", []))
                    if st.button(f"{t2} {prop['name']}  ({n})",
                                 key=f"sb_p_{pid}", use_container_width=True):
                        _sb_toggle("props", pid)
                        _go("property", corp_id=cid, prop_id=pid)

                    if is_prop_open:
                        for i, lease in enumerate(prop.get("leases", [])):
                            name = lease.get("tenant_name") or f"Lease {i+1}"
                            active_l = (nav.get("lease_idx") == i and
                                        nav.get("prop_id") == pid and
                                        nav.get("view") == "lease")
                            icon = "    ●" if active_l else "    ·"
                            if st.button(f"{icon} {name}",
                                         key=f"sb_l_{pid}_{i}", use_container_width=True):
                                _go("lease", corp_id=cid, prop_id=pid, lease_idx=i)

        st.markdown('<hr style="border-color:#243a55;margin:.5rem 0">', unsafe_allow_html=True)
        if st.button("＋  Add Corporation", key="sb_addcorp", use_container_width=True):
            _dialog_add_corp()

        if nav.get("corp_id") and nav["corp_id"] in corps:
            if st.button("＋  Add Property", key="sb_addprop", use_container_width=True):
                _dialog_add_property(nav["corp_id"])


# ── View: Home / Dashboard ────────────────────────────────────────────────────

def _view_home():
    today = date.today()
    corps = _corps()

    all_leases = [l for c in corps.values()
                  for p in c.get("properties",{}).values()
                  for l in p.get("leases",[])]
    agg = _agg_leases(all_leases, today)
    n_props = sum(len(c.get("properties",{})) for c in corps.values())

    # ── Greeting header ───────────────────────────────────────────────────────
    st.markdown(f"""
    <div class="page-hdr">
        <h1>Portfolio Overview</h1>
        <p class="sub">{today.strftime('%A, %B %d, %Y')} &nbsp;·&nbsp;
            {len(corps)} corporation{'s' if len(corps)!=1 else ''}
            &nbsp;·&nbsp; {n_props} propert{'ies' if n_props!=1 else 'y'}
            &nbsp;·&nbsp; {len(all_leases)} lease{'s' if len(all_leases)!=1 else ''}</p>
    </div>""", unsafe_allow_html=True)

    if not corps:
        st.info("No corporations yet. Click **＋ Add Corporation** in the sidebar to get started.")
        return

    # ── KPI tiles ─────────────────────────────────────────────────────────────
    k1, k2, k3, k4 = st.columns(4)
    n_exp = agg["n_exp"]
    k1.markdown(_kpi("$","green",
        _money(agg["base_mon"]) if agg["base_mon"] else "—",
        "Monthly Base Rent",
        f"{len(all_leases)} active lease{'s' if len(all_leases)!=1 else ''}"),
        unsafe_allow_html=True)
    k2.markdown(_kpi("SF","blue",
        f"{agg['total_sf']:,.0f} SF" if agg["total_sf"] else "—",
        "Total Leased SF",
        f"{n_props} propert{'ies' if n_props!=1 else 'y'}"),
        unsafe_allow_html=True)
    k3.markdown(_kpi("CO","navy",
        str(len(corps)),
        "Corporations",
        f"{n_props} properties"),
        unsafe_allow_html=True)
    k4.markdown(_kpi("!","red" if n_exp else "amber",
        str(n_exp),
        "Expiring < 1 Year",
        "action required" if n_exp else "all clear"),
        unsafe_allow_html=True)

    st.markdown("")

    # ── Two-column layout: alerts + chart | breakdown ─────────────────────────
    left_col, right_col = st.columns([6, 4])

    with left_col:
        # Expiry alert feed (like Landlord Studio's "Tenant requests")
        expiry_alerts = []
        for c in corps.values():
            for p in c.get("properties", {}).values():
                for i, l in enumerate(p.get("leases", [])):
                    ed = _effective_end_date(l)
                    if not ed:
                        continue
                    days = (ed - today).days
                    if days < 365:
                        expiry_alerts.append({
                            "days": days, "tenant": l.get("tenant_name") or "Unknown",
                            "suite": l.get("suite") or "", "prop": p["name"],
                            "corp_id": c["id"], "prop_id": p["id"], "idx": i,
                            "expiry": ed.strftime("%m/%d/%Y"),
                            "opt_state": _get_option_state(l),
                        })
        expiry_alerts.sort(key=lambda x: x["days"])

        st.markdown(f'<div class="section-title">Lease Expiry Alerts ({len(expiry_alerts)})</div>',
                    unsafe_allow_html=True)

        if expiry_alerts:
            rows_html = ""
            for a in expiry_alerts[:10]:
                d = a["days"]
                _aost = a.get("opt_state", {}).get("state", "active")
                if _aost == "holdover":
                    icon_bg, badge = "#FEF2F2", '<span class="badge badge-red">Holdover</span>'
                elif _aost == "option":
                    _olbl = a.get("opt_state", {}).get("label", "Option")
                    if d > 365: icon_bg, badge = "#F0FDF4", f'<span class="badge badge-green">{_olbl}</span>'
                    elif d > 90: icon_bg, badge = "#FFFBEB", f'<span class="badge badge-amber">{_olbl}</span>'
                    else: icon_bg, badge = "#FEF2F2", f'<span class="badge badge-red">{_olbl} — {d}d</span>'
                elif d < 0:
                    icon_bg, badge = "#FEF2F2", '<span class="badge badge-red">Expired</span>'
                elif d < 90:
                    icon_bg, badge = "#FEF2F2", f'<span class="badge badge-red">{d}d left</span>'
                elif d < 365:
                    icon_bg, badge = "#FFFBEB", f'<span class="badge badge-amber">{d}d left</span>'
                else:
                    icon_bg, badge = "#F0FDF4", f'<span class="badge badge-green">{d}d left</span>'
                suite_txt = f" · Suite {a['suite']}" if a['suite'] else ""
                rows_html += (
                    f'<div class="alert-row">'
                    f'<div class="ar-icon" style="background:{icon_bg};font-size:.65rem;font-weight:700;color:#8590ab">DOC</div>'
                    f'<div class="ar-body">'
                    f'<div class="ar-title">{a["tenant"]}{suite_txt}</div>'
                    f'<div class="ar-sub">{a["prop"]} &nbsp;·&nbsp; Expires {a["expiry"]}</div>'
                    f'</div><div>{badge}</div></div>'
                )
            st.markdown(
                f'<div class="ls-card" style="padding:.75rem 1rem">{rows_html}</div>',
                unsafe_allow_html=True)

            # Expiry bar chart
            chart_data = []
            for a in expiry_alerts:
                ed = _parse_date(a["expiry"])
                if ed:
                    chart_data.append({
                        "Quarter": f"Q{(ed.month-1)//3+1} {ed.year}",
                        "Urgency": ("Expired" if a["days"]<0 else "< 90 days" if a["days"]<90
                                    else "90–365 days"),
                    })
            if chart_data:
                st.markdown('<div class="section-title" style="margin-top:.5rem">Expiry by Quarter</div>',
                            unsafe_allow_html=True)
                df_c = (pd.DataFrame(chart_data)
                        .groupby(["Quarter","Urgency"]).size().reset_index(name="Count"))
                colour = alt.Scale(
                    domain=["Expired","< 90 days","90–365 days"],
                    range=["#ff4998","#f29a16","#dffe02"])
                chart = (alt.Chart(df_c).mark_bar(cornerRadius=4)
                    .encode(
                        x=alt.X("Quarter:N", sort=None, title=None,
                                 axis=alt.Axis(labelAngle=-30, labelFontSize=11)),
                        y=alt.Y("Count:Q", title=None, axis=alt.Axis(tickMinStep=1)),
                        color=alt.Color("Urgency:N", scale=colour,
                                        legend=alt.Legend(title=None, orient="bottom",
                                                          labelFontSize=11)),
                        tooltip=["Quarter","Urgency","Count"],
                    ).properties(height=200)
                    .configure_view(strokeWidth=0, fill="#FFFFFF")
                    .configure_axis(grid=False)
                    .configure_bar(binSpacing=3))
                st.altair_chart(chart, use_container_width=True)
        else:
            st.markdown('<div class="ls-card"><p style="color:#64748B;font-size:.875rem;margin:0">No leases expiring in the next 12 months.</p></div>',
                        unsafe_allow_html=True)

    with right_col:
        # Lease type donut
        types = {}
        statuses = {}
        for l in all_leases:
            k = l.get("lease_type") or "Unknown"
            types[k] = types.get(k, 0) + 1
            s = l.get("status") or "Unknown"
            statuses[s] = statuses.get(s, 0) + 1

        if types:
            st.markdown('<div class="section-title">Lease Types</div>', unsafe_allow_html=True)
            df_t = pd.DataFrame(list(types.items()), columns=["Type","Count"])
            ct = (alt.Chart(df_t).mark_arc(innerRadius=50, outerRadius=85)
                .encode(
                    theta=alt.Theta("Count:Q"),
                    color=alt.Color("Type:N",
                                    scale=alt.Scale(range=["#3185fc","#01cc74","#f29a16","#2f3e83","#ff4998","#dffe02"]),
                                    legend=alt.Legend(title=None, orient="bottom",
                                                      labelFontSize=11, columns=2)),
                    tooltip=["Type","Count"],
                ).properties(height=220)
                .configure_view(strokeWidth=0, fill="#ffffff"))
            st.altair_chart(ct, use_container_width=True)

        if statuses:
            st.markdown('<div class="section-title">Status Breakdown</div>', unsafe_allow_html=True)
            df_s = pd.DataFrame(list(statuses.items()), columns=["Status","Count"])
            cs = (alt.Chart(df_s).mark_arc(innerRadius=40, outerRadius=75)
                .encode(
                    theta=alt.Theta("Count:Q"),
                    color=alt.Color("Status:N",
                                    scale=alt.Scale(range=["#01cc74","#f29a16","#ff4998","#9aa5bb"]),
                                    legend=alt.Legend(title=None, orient="bottom",
                                                      labelFontSize=11, columns=2)),
                    tooltip=["Status","Count"],
                ).properties(height=190)
                .configure_view(strokeWidth=0, fill="#ffffff"))
            st.altair_chart(cs, use_container_width=True)

    # ── Corporations list ─────────────────────────────────────────────────────
    st.markdown('<div class="section-title">Corporations</div>', unsafe_allow_html=True)

    for cid, corp in corps.items():
        prop_leases = [l for p in corp.get("properties",{}).values() for l in p.get("leases",[])]
        agg_c = _agg_leases(prop_leases, today)
        n_p   = len(corp.get("properties",{}))
        alert_cls = ("alert" if agg_c["min_days"] is not None and agg_c["min_days"] < 90
                     else "warn" if agg_c["min_days"] is not None and agg_c["min_days"] < 365 else "")

        st.markdown(f"""
        <div class="entity-card {alert_cls}">
            <div class="ec-name">{corp['name']}</div>
            <div class="ec-sub">{n_p} propert{'y' if n_p==1 else 'ies'} &nbsp;·&nbsp; {len(prop_leases)} leases</div>
            <div class="ec-row">
                <div class="s"><div class="sv">{_money(agg_c['base_mon']) if agg_c['base_mon'] else '—'}</div><div class="sl">Monthly Rent</div></div>
                <div class="s"><div class="sv">{f"{agg_c['total_sf']:,.0f} SF" if agg_c['total_sf'] else '—'}</div><div class="sl">Leased SF</div></div>
                <div class="s"><div class="sv">{agg_c['n_exp']}</div><div class="sl">Expiring &lt;1yr</div></div>
            </div>
        </div>""", unsafe_allow_html=True)

        bc1, bc2 = st.columns([2, 8])
        with bc1:
            if st.button("Open →", key=f"open_c_{cid}", use_container_width=True, type="primary"):
                _sb_expanded("corps").add(cid)
                _go("corporation", corp_id=cid)
        with bc2:
            if st.button("Edit / Delete", key=f"edit_c_{cid}"):
                _dialog_edit_corp(cid)


# ── View: Corporation ─────────────────────────────────────────────────────────

def _view_corporation():
    nav   = _nav()
    cid   = nav["corp_id"]
    corp  = _corp(cid)
    today = date.today()

    if not corp:
        st.error("Corporation not found."); _go("home"); return

    props      = corp.get("properties", {})
    all_leases = [l for p in props.values() for l in p.get("leases", [])]
    agg        = _agg_leases(all_leases, today)

    bc, _ = st.columns([1, 9])
    with bc:
        if st.button("← Back", key="corp_back"):
            _go("home")

    st.markdown(f"""
    <div class="page-hdr" style="margin-top:-.4rem">
        <h1>{corp['name']}</h1>
        <p class="sub">{len(props)} propert{'y' if len(props)==1 else 'ies'}
            &nbsp;·&nbsp; {len(all_leases)} leases
            &nbsp;·&nbsp; {today.strftime('%B %d, %Y')}</p>
    </div>""", unsafe_allow_html=True)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.markdown(_kpi("$","green", _money(agg["base_mon"]) if agg["base_mon"] else "—", "Monthly Base Rent"), unsafe_allow_html=True)
    k2.markdown(_kpi("+$","blue",  _money(agg["occ_mon"]) if agg["occ_mon"] else "—",  "Monthly w/ CAM+Tax"), unsafe_allow_html=True)
    k3.markdown(_kpi("SF","purple",f"{agg['total_sf']:,.0f} SF" if agg["total_sf"] else "—", "Total Leased SF"), unsafe_allow_html=True)
    k4.markdown(_kpi("≡","blue",  str(len(all_leases)), "Total Leases"), unsafe_allow_html=True)
    k5.markdown(_kpi("!","red" if agg["n_exp"] else "amber", str(agg["n_exp"]), "Expiring < 1 yr"), unsafe_allow_html=True)

    st.markdown("")
    b1, b2 = st.columns([2, 2])
    with b1:
        if st.button("＋ Add Property", type="primary", use_container_width=True):
            _dialog_add_property(cid)
    with b2:
        if st.button("Edit Corporation", use_container_width=True):
            _dialog_edit_corp(cid)

    if not props:
        st.info("No properties yet. Click **＋ Add Property** to get started.")
        return

    left, right = st.columns([3, 2])

    with left:
        st.markdown('<div class="section-title">Properties</div>', unsafe_allow_html=True)
        for pid, prop in props.items():
            agg_p = _agg_leases(prop.get("leases",[]), today)
            alert_cls = ("alert" if agg_p["min_days"] is not None and agg_p["min_days"] < 90
                         else "warn" if agg_p["min_days"] is not None and agg_p["min_days"] < 365 else "")
            n = len(prop.get("leases",[]))
            st.markdown(f"""
            <div class="entity-card {alert_cls}">
                <div class="ec-name">{prop['name']}</div>
                <div class="ec-sub">{prop.get('address','') or ''}{f" · {prop.get('type','')}" if prop.get('type') else ''}</div>
                <div class="ec-row">
                    <div class="s"><div class="sv">{n}</div><div class="sl">Leases</div></div>
                    <div class="s"><div class="sv">{f"{agg_p['total_sf']:,.0f}" if agg_p['total_sf'] else '—'}</div><div class="sl">SF</div></div>
                    <div class="s"><div class="sv">{_money(agg_p['base_mon']) if agg_p['base_mon'] else '—'}</div><div class="sl">Monthly</div></div>
                    <div class="s"><div class="sv">{f"{agg_p['min_days']}d" if agg_p['min_days'] is not None else '—'}</div><div class="sl">Next Expiry</div></div>
                </div>
            </div>""", unsafe_allow_html=True)
            if st.button(f"Open {prop['name']} →", key=f"open_p_{pid}",
                         use_container_width=True, type="primary"):
                _sb_expanded("props").add(pid)
                _go("property", corp_id=cid, prop_id=pid)

    with right:
        expiry_rows = []
        for l in all_leases:
            ed = _effective_end_date(l)
            if ed:
                days = (ed - today).days
                urgency = ("Expired" if days < 0 else "< 90 days" if days < 90
                           else "90–365 days" if days < 365 else "> 1 year")
                expiry_rows.append({"Quarter": f"Q{(ed.month-1)//3+1} {ed.year}", "Urgency": urgency})
        if expiry_rows:
            st.markdown('<div class="section-title">Expiry Timeline</div>', unsafe_allow_html=True)
            df_e  = pd.DataFrame(expiry_rows)
            df_ec = df_e.groupby(["Quarter","Urgency"]).size().reset_index(name="Count")
            colour = alt.Scale(domain=["Expired","< 90 days","90–365 days","> 1 year"],
                               range=["#ff4998","#f29a16","#dffe02","#01cc74"])
            chart = (alt.Chart(df_ec).mark_bar(cornerRadius=4)
                .encode(
                    x=alt.X("Quarter:N", sort=None, title=None,
                             axis=alt.Axis(labelAngle=-30, labelFontSize=10)),
                    y=alt.Y("Count:Q", title=None, axis=alt.Axis(tickMinStep=1)),
                    color=alt.Color("Urgency:N", scale=colour,
                                    legend=alt.Legend(title=None, orient="bottom", labelFontSize=10)),
                    tooltip=["Quarter","Urgency","Count"],
                ).properties(height=210)
                .configure_view(strokeWidth=0, fill="#FFFFFF")
                .configure_axis(grid=False))
            st.altair_chart(chart, use_container_width=True)

        types = {}
        for l in all_leases:
            k = l.get("lease_type") or "Unknown"
            types[k] = types.get(k, 0) + 1
        if types:
            st.markdown('<div class="section-title">Lease Type Breakdown</div>', unsafe_allow_html=True)
            df_t = pd.DataFrame(list(types.items()), columns=["Type","Count"])
            ct = (alt.Chart(df_t).mark_arc(innerRadius=45, outerRadius=80)
                .encode(
                    theta=alt.Theta("Count:Q"),
                    color=alt.Color("Type:N",
                                    scale=alt.Scale(range=["#3185fc","#01cc74","#f29a16","#2f3e83","#ff4998"]),
                                    legend=alt.Legend(title=None, orient="bottom",
                                                      labelFontSize=10, columns=2)),
                    tooltip=["Type","Count"],
                ).properties(height=200)
                .configure_view(strokeWidth=0, fill="#ffffff"))
            st.altair_chart(ct, use_container_width=True)


# ── View: Property ────────────────────────────────────────────────────────────

def _view_property():
    nav  = _nav()
    cid, pid = nav["corp_id"], nav["prop_id"]
    corp = _corp(cid)
    prop = _prop(cid, pid)
    today = date.today()

    if not prop:
        st.error("Property not found."); _go("corporation", corp_id=cid); return

    _, _, write_excel, cp, ne, oc = _load_helpers()
    from extractor.models import LeaseRecord

    bc, _ = st.columns([1, 9])
    with bc:
        if st.button("← Back", key="prop_back"):
            _go("corporation", corp_id=cid)

    st.markdown(f"""
    <div class="page-hdr" style="margin-top:-.4rem">
        <h1>{prop['name']}</h1>
        <p class="sub">{corp['name']} &nbsp;·&nbsp; {prop.get('address','') or ''}
            {f" · {prop.get('type','')}" if prop.get('type') else ''}</p>
    </div>""", unsafe_allow_html=True)

    leases_raw = prop.get("leases", [])
    records = []
    for l in leases_raw:
        try: records.append(LeaseRecord(**l))
        except Exception: pass

    agg = _agg_leases(leases_raw, today)
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.markdown(_kpi("≡","blue",   str(len(records)),                                 "Leases"), unsafe_allow_html=True)
    k2.markdown(_kpi("SF","purple", f"{agg['total_sf']:,.0f} SF" if agg["total_sf"] else "—", "Leased SF"), unsafe_allow_html=True)
    k3.markdown(_kpi("$","green",  _money(agg["base_mon"]) if agg["base_mon"] else "—","Monthly Base"), unsafe_allow_html=True)
    k4.markdown(_kpi("+$","blue",   _money(agg["occ_mon"]) if agg["occ_mon"] else "—", "Monthly Total"), unsafe_allow_html=True)
    k5.markdown(_kpi("!","red" if agg["n_exp"] else "amber", str(agg["n_exp"]),       "Expiring <1yr"), unsafe_allow_html=True)

    st.markdown("")
    b1, b2, b3, _ = st.columns([2, 2, 2, 4])
    with b1:
        if st.button("＋ Import Leases", type="primary", use_container_width=True):
            _dialog_import(cid, pid)
    with b2:
        if leases_raw:
            fname = f"{prop['name'].replace(' ','_')}_leases.xlsx"
            try:
                xls_bytes = _export_excel_bytes(leases_raw)
                st.download_button("⬇ Export Excel", data=xls_bytes,
                                   file_name=fname, mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                   use_container_width=True)
            except Exception:
                st.button("⬇ Export Excel", disabled=True, use_container_width=True)
    with b3:
        if st.button("Delete Property", use_container_width=True):
            st.session_state["confirm_del_prop"] = pid

    if st.session_state.get("confirm_del_prop") == pid:
        st.warning(f"Delete **{prop['name']}** and all its leases? This cannot be undone.")
        yc, nc, _ = st.columns([1, 1, 6])
        if yc.button("Yes, delete", type="primary", key="del_prop_yes"):
            del _corp(cid)["properties"][pid]
            _commit(); st.session_state.pop("confirm_del_prop", None)
            _go("corporation", corp_id=cid)
        if nc.button("Cancel", key="del_prop_no"):
            st.session_state.pop("confirm_del_prop", None); st.rerun()

    if not leases_raw:
        st.info("No leases yet. Click **＋ Import Leases** to upload documents.")
        return

    st.markdown('<div class="section-title">Rent Roll — click a row to open</div>',
                unsafe_allow_html=True)

    rows = []
    for i, r in enumerate(records):
        ph = cp(r); o = oc(r, ph.get("_phase_monthly")); ne_r = ne(r)
        ed = _effective_end_date(r)
        days = (ed - today).days if ed else None
        rows.append({
            "#": i, "Tenant": r.tenant_name or "—", "Suite": r.suite or "—",
            "SF": r.sf, "Type": r.lease_type or "—", "Status": r.status or "—",
            "Expiry": ed.strftime("%m/%d/%Y") if ed else "—", "Days Left": days,
            "Phase": ph.get("_phase_name") or "—",
            "Base /mo": ph.get("_phase_monthly") or r.monthly_rent,
            "Total /mo": o.get("_total_monthly") or ph.get("_phase_monthly") or r.monthly_rent,
            "Next Escalation": ne_r.get("_next_esc_date") or "—",
            "Gaps": len(r.missing_provisions) if r.missing_provisions else 0,
        })

    event = st.dataframe(
        pd.DataFrame(rows).drop(columns=["#"]),
        use_container_width=True, hide_index=True,
        on_select="rerun", selection_mode="single-row",
        column_config={
            "SF":       st.column_config.NumberColumn(format="%,.0f"),
            "Days Left":st.column_config.NumberColumn(format="%d"),
            "Base /mo": st.column_config.NumberColumn(format="$%,.2f"),
            "Total /mo":st.column_config.NumberColumn(format="$%,.2f"),
        },
    )
    sel = event.selection.rows if hasattr(event, "selection") else []
    if sel:
        selected_idx  = rows[sel[0]]["#"]
        selected_name = rows[sel[0]]["Tenant"]
        ac1, ac2, _ = st.columns([2, 2, 6])
        with ac1:
            if st.button(f"Open {selected_name} →", type="primary",
                         use_container_width=True, key="row_open"):
                _go("lease", corp_id=cid, prop_id=pid, lease_idx=selected_idx)
        with ac2:
            if st.button("Delete Lease", use_container_width=True, key="row_del"):
                st.session_state["confirm_del_lease_row"] = selected_idx

        if st.session_state.get("confirm_del_lease_row") == selected_idx:
            st.warning(f"Delete lease for **{selected_name}**? This cannot be undone.")
            yc, nc, _ = st.columns([1, 1, 6])
            if yc.button("Yes, delete", type="primary", key="row_del_yes"):
                prop["leases"].pop(selected_idx)
                _commit(); st.session_state.pop("confirm_del_lease_row", None); st.rerun()
            if nc.button("Cancel", key="row_del_no"):
                st.session_state.pop("confirm_del_lease_row", None); st.rerun()


# ── View: Lease ───────────────────────────────────────────────────────────────

def _view_lease():
    nav   = _nav()
    cid, pid, idx = nav["corp_id"], nav["prop_id"], nav["lease_idx"]
    corp  = _corp(cid)
    prop  = _prop(cid, pid)
    today = date.today()

    if not prop or idx is None or idx >= len(prop.get("leases",[])):
        st.error("Lease not found."); _go("property", corp_id=cid, prop_id=pid); return

    raw = prop["leases"][idx]
    _, _, _, cp, ne, oc = _load_helpers()
    from extractor.models import LeaseRecord
    try:
        r = LeaseRecord(**raw)
    except Exception as exc:
        st.error(f"Could not load lease: {exc}"); return

    phase     = cp(r); nxt = ne(r); occ = oc(r, phase.get("_phase_monthly"))
    ed        = _effective_end_date(r)
    days      = (ed - today).days if ed else None
    opt_state = _get_option_state(r)

    # ── Back / Extension / Edit / Delete ─────────────────────────────────────
    bc, _, xc, ec, dc = st.columns([1, 3, 2, 2, 2])
    with bc:
        if st.button("← Back", key="lease_back"):
            st.session_state.pop("confirm_del_lease", None)
            _go("property", corp_id=cid, prop_id=pid)
    with xc:
        if st.button("⊕ Extension", use_container_width=True, key="add_ext_btn"):
            _dialog_add_extension(cid, pid, idx)
    with ec:
        if st.button("✏ Edit Lease", use_container_width=True, key="edit_lease_btn"):
            _dialog_edit_lease(cid, pid, idx)
    with dc:
        if st.button("Delete Lease", use_container_width=True, key="del_lease_btn"):
            st.session_state["confirm_del_lease"] = True

    if st.session_state.get("confirm_del_lease"):
        st.warning(f"Delete lease for **{r.tenant_name or 'this tenant'}**? This cannot be undone.")
        yc, nc, _ = st.columns([1, 1, 6])
        if yc.button("Yes, delete", type="primary", key="del_lease_yes"):
            prop["leases"].pop(idx); _commit()
            st.session_state.pop("confirm_del_lease", None)
            _go("property", corp_id=cid, prop_id=pid)
        if nc.button("Cancel", key="del_lease_no"):
            st.session_state.pop("confirm_del_lease", None); st.rerun()

    # ── Page header ───────────────────────────────────────────────────────────
    days_html = _days_badge(days, opt_state) if days is not None else ""
    st.markdown(f"""
    <div class="page-hdr" style="margin-top:-.4rem">
        <h1>{r.tenant_name or 'Unknown Tenant'}
            {f' &nbsp;·&nbsp; Suite {r.suite}' if r.suite else ''}
            &nbsp; {days_html}</h1>
        <p class="sub">{corp['name']} &nbsp;·&nbsp; {prop['name']}
            {f' &nbsp;·&nbsp; {r.lease_type}' if r.lease_type else ''}
            {f' &nbsp;·&nbsp; <b>{r.status}</b>' if r.status else ''}
            &nbsp;·&nbsp; {r.source_file or ''}</p>
    </div>""", unsafe_allow_html=True)

    # ── KPI bar ───────────────────────────────────────────────────────────────
    base_m = phase.get("_phase_monthly") or r.monthly_rent
    pn     = phase.get("_phase_name") or "Base Rent"
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.markdown(_kpi("$","green",  _money(base_m),                                            f"Monthly ({pn})"), unsafe_allow_html=True)
    k2.markdown(_kpi("+$","blue",   _money(occ.get("_total_monthly") or base_m),               "Total w/ CAM+Tax"), unsafe_allow_html=True)
    k3.markdown(_kpi("SF","purple", f"{r.sf:,.0f} SF" if r.sf else "—",                        "Rentable SF"), unsafe_allow_html=True)
    k4.markdown(_kpi("exp","amber",  ed.strftime("%m/%d/%Y") if ed else "—",                    "Expiry Date"), unsafe_allow_html=True)
    _ost = opt_state.get("state","active")
    if _ost == "holdover":
        _days_val, _days_col = "Holdover", "red"
    elif _ost == "option":
        _days_val = f"{days:,}d" if days is not None else "—"
        _days_col = "red" if (days is not None and days < 90) else "amber"
    elif days is not None and days < 0:
        _days_val, _days_col = "Expired", "red"
    else:
        _days_val = f"{days:,}d" if days is not None else "—"
        _days_col = "red" if (days is not None and days < 90) else "amber"
    k5.markdown(_kpi("d", _days_col, _days_val, "Days Remaining"), unsafe_allow_html=True)

    st.markdown("")

    # ── Tabs ──────────────────────────────────────────────────────────────────
    ext_history = raw.get("extensions") or []
    ext_label   = f"Extensions ({len(ext_history)})" if ext_history else "Extensions"
    tabs = st.tabs(["Overview","Rent & Schedule","Expenses","Concessions & TI",
                    "Options & Rights","Use & Operations","Legal & Compliance",
                    "Provision Gaps", ext_label])

    # ── Tab 1: Overview ───────────────────────────────────────────────────────
    with tabs[0]:
        left, right = st.columns([5, 5])
        with left:
            st.markdown(
                '<div class="content-card">' +
                _section("Parties") +
                _kv("Tenant (Trade Name)", r.tenant_name) +
                _kv("Tenant Legal Entity", r.tenant_legal_name) +
                _kv("Landlord", r.landlord_name) +
                _kv("Guarantors", r.guarantors) +
                _kv("Brokers", r.brokers) +
                _section("Property") +
                _kv("Property Address", r.property_address) +
                _kv("Suite / Unit", r.suite) +
                _kv("Rentable SF", f"{r.sf:,.0f} SF" if r.sf else None) +
                _kv("Usable SF", f"{r.usable_sf:,.0f} SF" if r.usable_sf else None) +
                _kv("Load Factor", f"{r.load_factor:.4f}" if r.load_factor else None) +
                _kv("Legal Description", r.property_legal_description) +
                _section("Lease Term") +
                _kv("Commencement", r.lease_start) +
                _kv("Expiration", (r.lease_end or "—") + (f"  {_days_badge(days, opt_state)}" if days is not None else "")) +
                _kv("Total Term", f"{r.total_term_months:.0f} months" if r.total_term_months else None) +
                _kv("Possession Date", r.possession_date) +
                _kv("Rent Commencement", r.rent_commencement_date) +
                _kv("Lease Type", r.lease_type) +
                _kv("Status", r.status) +
                _kv("Governing Law", r.governing_law) +
                '</div>',
                unsafe_allow_html=True)

        with right:
            m  = phase.get("_phase_monthly")
            sf = phase.get("_phase_psf")
            pn = phase.get("_phase_name") or "Base Rent"
            _p_end = phase.get("_phase_end") or "ongoing"
            _est_note = " *(est.)" if phase.get("_phase_estimated") else ""
            _hold_note = " @ 150% base" if phase.get("_phase_holdover") else ""
            st.markdown(
                '<div class="content-card"><h4>Current Phase</h4>'
                f'<div class="phase-block">'
                f'<div class="pname">{pn}</div>'
                f'<div class="pval">{_money(m or r.monthly_rent)}<span style="font-size:.8rem;font-weight:400">/mo{_est_note}{_hold_note}</span></div>'
                f'<div class="psub">{_money(sf)}/SF &nbsp;·&nbsp; {phase.get("_phase_start","?")} – {_p_end}</div>'
                f'</div></div>',
                unsafe_allow_html=True)

            if nxt.get("_next_esc_name"):
                nxt_html = (
                    f'<div class="next-block">'
                    f'<div class="nname">{nxt["_next_esc_name"]}</div>'
                    f'<div class="nval">{_money(nxt.get("_next_esc_monthly"))}<span style="font-size:.8rem;font-weight:400">/mo</span></div>'
                    f'<div class="nsub">Effective {nxt.get("_next_esc_date","—")} &nbsp;·&nbsp; {_money(nxt.get("_next_esc_psf"))}/SF</div>'
                    f'</div>'
                )
            else:
                nxt_html = '<div class="next-block" style="padding:.7rem 1rem"><div class="nsub">No upcoming escalation in schedule</div></div>'
            st.markdown(
                '<div class="content-card"><h4>Next Escalation</h4>' + nxt_html + '</div>',
                unsafe_allow_html=True)

            base = phase.get("_phase_monthly") or r.monthly_rent
            if occ.get("_total_monthly"):
                occ_html = (
                    _kv("Base Rent", _money(base), show_absent=False) +
                    _kv("CAM (est.)", _money(occ.get("_cam_monthly")), show_absent=False) +
                    _kv("Tax (est.)", _money(occ.get("_tax_monthly")), show_absent=False) +
                    '<hr style="margin:.35rem 0;border-color:#F1F5F9">' +
                    f'<div class="kv"><span class="k" style="color:#009952;font-weight:700">Total /mo</span>'
                    f'<span class="v" style="color:#009952;font-weight:700;font-size:1.05rem">{_money(occ["_total_monthly"])}</span></div>'
                )
            else:
                occ_html = (
                    _kv("Monthly Rent", _money(base), show_absent=False) +
                    '<div style="font-size:.78rem;color:#727494;margin:.35rem 0 0">Add CAM/tax per-SF data to see total occupancy cost.</div>'
                )
            st.markdown(
                '<div class="content-card"><h4>Total Occupancy Cost</h4>' + occ_html + '</div>',
                unsafe_allow_html=True)

            if r.notes:
                st.markdown(
                    '<div class="content-card"><h4>Notes</h4>'
                    f'<div style="font-size:.855rem;color:#0F172A">{r.notes}</div>'
                    '</div>',
                    unsafe_allow_html=True)

    # ── Tab 2: Rent & Schedule ────────────────────────────────────────────────
    with tabs[1]:
        ra, rb = st.columns([4, 6])
        with ra:
            st.markdown(
                '<div class="content-card">' +
                _section("Base Rent") +
                _kv("Monthly Rent", _money(r.monthly_rent) if r.monthly_rent else None) +
                _kv("Annual Rent",  _money(r.annual_rent)  if r.annual_rent  else None) +
                _kv("Rent / SF / yr", f"${r.rent_per_sf:.2f}" if r.rent_per_sf else None) +
                _section("Escalations") +
                _kv("Escalation Summary", r.rent_escalations) +
                _kv("Fixed Annual %", f"{r.escalation_pct:.1f}%" if r.escalation_pct else None) +
                _kv("CPI Adjustment", r.cpi_adjustment) +
                _kv("Percentage Rent", r.percentage_rent) +
                _kv("Late Fee", r.late_fee) +
                _kv("Returned Check Fee", r.returned_check_fee) +
                '</div>',
                unsafe_allow_html=True)

        with rb:
            if r.rent_schedule:
                st.markdown(_section("Rent Schedule"), unsafe_allow_html=True)
                gantt = []
                for step in r.rent_schedule:
                    s_dt = _parse_date(step.start_date); e_dt = _parse_date(step.end_date)
                    if s_dt and e_dt:
                        is_cur = s_dt <= today <= e_dt
                        gantt.append({"Period": step.period or "Period",
                                      "Start": s_dt.isoformat(), "End": e_dt.isoformat(),
                                      "Current": is_cur,
                                      "Tooltip": f"{step.period}: {_money(step.monthly_rent)}/mo"})
                if gantt:
                    df_g = pd.DataFrame(gantt)
                    bars = (alt.Chart(df_g).mark_bar(cornerRadius=4, height=20)
                        .encode(
                            x=alt.X("Start:T", title=None),
                            x2="End:T",
                            y=alt.Y("Period:N", sort=None, title=None,
                                     axis=alt.Axis(labelFontSize=10)),
                            color=alt.condition(alt.datum.Current,
                                                alt.value("#01cc74"), alt.value("#3185fc")),
                            opacity=alt.condition(alt.datum.Current,
                                                  alt.value(1.0), alt.value(0.6)),
                            tooltip=["Tooltip:N"],
                        ))
                    today_line = (alt.Chart(pd.DataFrame({"t": [today.isoformat()]}))
                        .mark_rule(color="#ff4998", strokeDash=[4,3], strokeWidth=2)
                        .encode(x="t:T"))
                    st.altair_chart(
                        (bars + today_line)
                        .properties(height=max(110, len(gantt)*28))
                        .configure_view(strokeWidth=0, fill="#FFFFFF")
                        .configure_axis(grid=False),
                        use_container_width=True)

                srows = []
                for step in r.rent_schedule:
                    s_dt = _parse_date(step.start_date); e_dt = _parse_date(step.end_date)
                    cur  = bool(s_dt and e_dt and s_dt <= today <= e_dt)
                    srows.append({"": "▶ NOW" if cur else "",
                                  "Period": step.period or "—",
                                  "Start": step.start_date or "—", "End": step.end_date or "—",
                                  "Monthly": step.monthly_rent, "Annual": step.annual_rent,
                                  "Rent/SF": step.rent_per_sf, "Notes": step.notes or ""})
                st.dataframe(pd.DataFrame(srows), hide_index=True, use_container_width=True,
                    column_config={
                        "Monthly": st.column_config.NumberColumn(format="$%,.2f"),
                        "Annual":  st.column_config.NumberColumn(format="$%,.2f"),
                        "Rent/SF": st.column_config.NumberColumn(format="$%,.2f"),
                    })
            else:
                st.info("No rent schedule extracted from this lease.")

    # ── Tab 3: Expenses ───────────────────────────────────────────────────────
    with tabs[2]:
        ea, eb = st.columns(2)
        with ea:
            base = phase.get("_phase_monthly") or r.monthly_rent
            st.markdown(
                '<div class="content-card">' +
                _section("CAM / Operating Expenses") +
                _kv("CAM Terms", r.cam_charges) +
                _kv("CAM ($/SF/yr)", f"${r.cam_per_sf:.2f}" if r.cam_per_sf else None) +
                _kv("CAM Reconciliation", r.cam_reconciliation) +
                _kv("CAM Cap", r.cam_cap) +
                _kv("Management Fee", r.management_fee) +
                _kv("Admin Fee on CAM", r.admin_fee_on_cam) +
                _section("Property Tax") +
                _kv("Property Tax Terms", r.property_tax) +
                _kv("Property Tax ($/SF/yr)", f"${r.property_tax_per_sf:.2f}" if r.property_tax_per_sf else None) +
                '</div>',
                unsafe_allow_html=True)
        with eb:
            base = phase.get("_phase_monthly") or r.monthly_rent
            st.markdown(
                '<div class="content-card">' +
                _section("Insurance & Utilities") +
                _kv("Tenant Insurance Share", r.insurance_tenant_share) +
                _kv("Utilities Responsibility", r.utilities_responsibility) +
                _kv("Janitorial", r.janitorial_responsibility) +
                _section("Occupancy Cost Summary") +
                _kv("Base Rent /mo", _money(base) if base else None, show_absent=False) +
                _kv("Est. CAM /mo",  _money(occ.get("_cam_monthly")) if occ.get("_cam_monthly") else None, show_absent=False) +
                _kv("Est. Tax /mo",  _money(occ.get("_tax_monthly")) if occ.get("_tax_monthly") else None, show_absent=False) +
                _kv("Total /mo",     _money(occ.get("_total_monthly")) if occ.get("_total_monthly") else None, show_absent=False) +
                '</div>',
                unsafe_allow_html=True)

    # ── Tab 4: Concessions & TI ───────────────────────────────────────────────
    with tabs[3]:
        ca, cb = st.columns(2)
        with ca:
            st.markdown(
                '<div class="content-card">' +
                _section("Free Rent") +
                _kv("Free Rent Description", r.free_rent) +
                _kv("Free Rent Months", str(r.free_rent_months) if r.free_rent_months else None) +
                _kv("Free Rent Dates", r.free_rent_dates) +
                _section("Tenant Improvement Allowance") +
                _kv("TI Allowance", r.ti_allowance) +
                _kv("TI ($/SF)", f"${r.ti_per_sf:.2f}" if r.ti_per_sf else None) +
                _kv("TI Disbursement", r.ti_disbursement) +
                _kv("Landlord Delivery Condition", r.landlord_work) +
                _kv("Other Concessions", r.concessions) +
                '</div>',
                unsafe_allow_html=True)
        with cb:
            st.markdown(
                '<div class="content-card">' +
                _section("Security Deposit") +
                _kv("Security Deposit", r.security_deposit) +
                _kv("Amount", _money(r.security_deposit_amount) if r.security_deposit_amount else None) +
                _kv("Letter of Credit", r.letter_of_credit) +
                _kv("Return Conditions", r.deposit_return_conditions) +
                _kv("Burn-Down Schedule", r.burn_down_schedule) +
                _section("Build Out & Alterations") +
                _kv("Alteration Approval", r.alteration_approval) +
                _kv("Restoration Requirements", r.restoration_requirements) +
                _kv("Approved Contractors", r.approved_contractors) +
                '</div>',
                unsafe_allow_html=True)

    # ── Tab 5: Options & Rights ───────────────────────────────────────────────
    with tabs[4]:
        oa, ob = st.columns(2)
        with oa:
            st.markdown(
                '<div class="content-card">' +
                _section("Renewal & Termination") +
                _kv("Renewal Options", r.renewal_options) +
                _kv("Early Termination Option", r.termination_options) +
                _kv("Contraction Option", r.contraction_option) +
                _section("Expansion & Purchase") +
                _kv("Expansion Option", r.expansion_option) +
                _kv("Purchase Option", r.purchase_option) +
                '</div>',
                unsafe_allow_html=True)
        with ob:
            st.markdown(
                '<div class="content-card">' +
                _section("First Refusal & First Offer") +
                _kv("Right of First Refusal (ROFR)", r.rofr) +
                _kv("Right of First Offer (ROFO)", r.rofo) +
                _section("Co-Tenancy (Retail)") +
                _kv("Anchor Co-Tenancy Requirement", r.anchor_co_tenancy) +
                _kv("Co-Tenancy Remedy", r.co_tenancy_remedy) +
                _kv("Continuous Operation Required", r.continuous_operation) +
                '</div>',
                unsafe_allow_html=True)

    # ── Tab 6: Use & Operations ───────────────────────────────────────────────
    with tabs[5]:
        ua, ub = st.columns(2)
        with ua:
            st.markdown(
                '<div class="content-card">' +
                _section("Permitted & Restricted Use") +
                _kv("Permitted Use", r.permitted_use) +
                _kv("Exclusive Use Clause", r.exclusive_use) +
                _kv("Prohibited Uses", r.prohibited_uses) +
                _kv("Hours of Operation", r.hours_of_operation) +
                '</div>',
                unsafe_allow_html=True)
        with ub:
            st.markdown(
                '<div class="content-card">' +
                _section("Physical Rights") +
                _kv("Signage Rights", r.signage_rights) +
                _kv("Parking", r.parking) +
                _kv("Storage Rights", r.storage_rights) +
                _kv("Antenna / Roof Rights", r.antenna_roof_rights) +
                '</div>',
                unsafe_allow_html=True)

    # ── Tab 7: Legal & Compliance ─────────────────────────────────────────────
    with tabs[6]:
        la, lb = st.columns(2)
        with la:
            st.markdown(
                '<div class="content-card">' +
                _section("Assignment & Subletting") +
                _kv("Assignment Rights", r.assignment_rights) +
                _kv("Subletting Rights", r.subletting_rights) +
                _kv("Landlord Recapture Rights", r.recapture_rights) +
                _kv("Profit Sharing on Sublease", r.profit_sharing_sublease) +
                _kv("Permitted Transfers (No Consent)", r.permitted_transfers) +
                _section("Insurance Requirements") +
                _kv("Required Coverage Types", r.tenant_insurance_required) +
                _kv("Minimum Coverage Amounts", r.insurance_minimum_coverage) +
                _kv("Landlord as Additional Insured", r.landlord_additional_insured) +
                _kv("Waiver of Subrogation", r.waiver_of_subrogation) +
                _section("Maintenance & Repairs") +
                _kv("Landlord Obligations", r.landlord_maintenance) +
                _kv("Tenant Obligations", r.tenant_maintenance) +
                _kv("HVAC Responsibility", r.hvac_responsibility) +
                _kv("Roof & Structure", r.roof_structure_responsibility) +
                _kv("CapEx Responsibility", r.capex_responsibility) +
                '</div>',
                unsafe_allow_html=True)
        with lb:
            st.markdown(
                '<div class="content-card">' +
                _section("Default & Remedies") +
                _kv("Default / Cure Periods", r.default_cure_periods) +
                _kv("Landlord Remedies", r.landlord_remedies) +
                _kv("Tenant Remedies", r.tenant_remedies) +
                _kv("Holdover Rent Rate", r.holdover_rent) +
                _kv("Self-Help Rights", r.self_help_rights) +
                _section("Subordination & Lender") +
                _kv("SNDA", r.snda) +
                _kv("Estoppel Certificate", r.estoppel_certificate) +
                _section("Casualty & Condemnation") +
                _kv("Casualty Rebuild Obligation", r.casualty_rebuild) +
                _kv("Tenant Termination After Casualty", r.casualty_termination_rights) +
                _kv("Condemnation", r.condemnation) +
                _kv("Rent Abatement During Casualty", r.rent_abatement_casualty) +
                _section("General Provisions") +
                _kv("Notice Requirements", r.notice_requirements) +
                _kv("Governing Law", r.governing_law) +
                _kv("Force Majeure", r.force_majeure) +
                _kv("Quiet Enjoyment", r.quiet_enjoyment) +
                _kv("Environmental", r.environmental) +
                '</div>',
                unsafe_allow_html=True)

    # ── Tab 8: Provision Gaps ─────────────────────────────────────────────────
    with tabs[7]:
        STANDARD_PROVISIONS = [
            "Rent Escalation","Renewal Options","Early Termination","CAM Reconciliation",
            "Tenant Insurance","Landlord Insurance","Indemnification","Permitted Use",
            "Assignment Rights","Subletting Rights","Landlord Maintenance","Tenant Maintenance",
            "Holdover Provisions","Default / Cure Periods","Landlord Remedies","Tenant Remedies",
            "Force Majeure","SNDA","Estoppel Certificate","Notice Requirements","Security Deposit",
            "Landlord Access Rights","Alterations Approval","Signage Rights","Parking",
            "Utilities Responsibility","Quiet Enjoyment","Governing Law",
        ]
        missing_set = set(p.lower() for p in (r.missing_provisions or []))
        n_missing   = len(r.missing_provisions) if r.missing_provisions else 0
        n_total     = len(STANDARD_PROVISIONS)
        coverage    = round(100 * (n_total - n_missing) / n_total)

        mc1, mc2, mc3 = st.columns(3)
        mc1.markdown(_kpi("!","red" if n_missing else "green", str(n_missing), "Provisions Missing"), unsafe_allow_html=True)
        mc2.markdown(_kpi("✓","green", str(n_total - n_missing), "Provisions Present"), unsafe_allow_html=True)
        mc3.markdown(_kpi("%","blue",  f"{coverage}%", "Clause Coverage"), unsafe_allow_html=True)

        st.markdown("")

        if r.missing_provisions:
            st.markdown(_section("Missing / Inadequate Provisions"), unsafe_allow_html=True)
            cols = st.columns(2)
            for i, prov in enumerate(r.missing_provisions):
                cols[i%2].markdown(f'<div class="prov-missing">⚠ {prov}</div>', unsafe_allow_html=True)

        present = [p for p in STANDARD_PROVISIONS
                   if not any(p.lower() in m for m in missing_set)]
        if present:
            st.markdown(_section("Confirmed Present"), unsafe_allow_html=True)
            cols = st.columns(2)
            for i, prov in enumerate(present):
                cols[i%2].markdown(f'<div class="prov-ok">✓ {prov}</div>', unsafe_allow_html=True)

    # ── Tab 9: Extensions ────────────────────────────────────────────────────
    with tabs[8]:
        if not ext_history:
            st.markdown(
                '<div class="content-card" style="text-align:center;padding:2rem">'
                '<div style="font-size:1.5rem;margin-bottom:.5rem;color:#c8d4e8">≡</div>'
                '<div style="color:#64748b;font-size:.9rem">No extensions or addenda on file.<br>'
                'Click <b>⊕ Extension</b> above to upload one.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            # Summary KPIs
            total_new_steps = sum(len(e.get("new_rent_steps") or []) for e in ext_history)
            all_new_ends    = [e["new_lease_end"] for e in ext_history if e.get("new_lease_end")]
            final_end       = all_new_ends[-1] if all_new_ends else raw.get("lease_end","—")
            xk1, xk2, xk3  = st.columns(3)
            xk1.markdown(_kpi("≡","amber", str(len(ext_history)), "Extensions on File"), unsafe_allow_html=True)
            xk2.markdown(_kpi("exp","green", final_end,            "Current Expiry"), unsafe_allow_html=True)
            xk3.markdown(_kpi("%","blue",  str(total_new_steps), "New Rent Steps"), unsafe_allow_html=True)
            st.markdown("")

            # Timeline
            st.markdown('<div class="ext-timeline">', unsafe_allow_html=True)
            for ext in reversed(ext_history):
                ext_type    = ext.get("extension_type") or "Extension"
                applied     = ext.get("applied_date","")
                src         = ext.get("source_file","")
                eff         = ext.get("effective_date","")
                new_end_e   = ext.get("new_lease_end")
                summary_e   = ext.get("changes_summary","")
                steps_e     = ext.get("new_rent_steps") or []
                chg_e       = ext.get("changed_fields") or {}

                card_html = (
                    f'<div class="ext-card">'
                    f'<span class="ext-badge">{ext_type}</span>'
                    f'<div class="ext-meta">Added {applied} &nbsp;·&nbsp; {src}'
                    + (f' &nbsp;·&nbsp; Effective {eff}' if eff else '')
                    + '</div>'
                )
                if summary_e:
                    card_html += f'<div class="ext-summary">{summary_e}</div>'
                if new_end_e:
                    card_html += (
                        f'<div class="ext-field-row">'
                        f'<span class="ext-field-label">New Expiry</span>'
                        f'<span class="ext-field-new">{new_end_e}</span>'
                        f'</div>'
                    )
                skip_display = {"rent_schedule","missing_provisions","extensions",
                                "source_file","status","tenant_name","suite","sf","lease_start"}
                for field, new_val in chg_e.items():
                    if new_val is None or field in skip_display or field == "lease_end":
                        continue
                    old_val = raw.get(field)
                    label   = field.replace("_"," ").title()
                    if old_val and str(old_val) != str(new_val):
                        card_html += (
                            f'<div class="ext-field-row">'
                            f'<span class="ext-field-label">{label}</span>'
                            f'<span class="ext-field-old">{str(old_val)[:70]}</span>'
                            f'<span style="color:#64748b;margin:0 .3rem">→</span>'
                            f'<span class="ext-field-new">{str(new_val)[:70]}</span>'
                            f'</div>'
                        )
                    else:
                        card_html += (
                            f'<div class="ext-field-row">'
                            f'<span class="ext-field-label">{label}</span>'
                            f'<span class="ext-field-new">{str(new_val)[:120]}</span>'
                            f'</div>'
                        )
                card_html += '</div>'
                st.markdown(card_html, unsafe_allow_html=True)

                # Rent steps for this extension
                if steps_e:
                    step_rows = "".join(
                        f'<tr class="step-ext">'
                        f'<td>{s.get("period","")}</td>'
                        f'<td>{s.get("start_date","")}</td>'
                        f'<td>{s.get("end_date","")}</td>'
                        f'<td>{"${:,.2f}".format(s["monthly_rent"]) if s.get("monthly_rent") else "—"}</td>'
                        f'<td>{"${:,.2f}".format(s["annual_rent"])  if s.get("annual_rent")  else "—"}</td>'
                        f'<td>{"${:,.2f}".format(s["rent_per_sf"])  if s.get("rent_per_sf")  else "—"}</td>'
                        f'<td style="font-size:.75rem;color:#64748b">{s.get("notes","")}</td>'
                        f'</tr>'
                        for s in steps_e
                    )
                    st.markdown(
                        '<table style="width:100%;border-collapse:collapse;font-size:.82rem;margin:.5rem 0 1rem">'
                        '<thead><tr style="background:#fef3c7;color:#92400e">'
                        '<th style="padding:.4rem .5rem;text-align:left">Period</th>'
                        '<th style="padding:.4rem .5rem;text-align:left">Start</th>'
                        '<th style="padding:.4rem .5rem;text-align:left">End</th>'
                        '<th style="padding:.4rem .5rem;text-align:right">Monthly</th>'
                        '<th style="padding:.4rem .5rem;text-align:right">Annual</th>'
                        '<th style="padding:.4rem .5rem;text-align:right">$/SF</th>'
                        '<th style="padding:.4rem .5rem;text-align:left">Notes</th>'
                        f'</tr></thead><tbody>{step_rows}</tbody></table>',
                        unsafe_allow_html=True,
                    )

            st.markdown('</div>', unsafe_allow_html=True)

        # Quick-add button inside tab too
        if st.button("⊕ Add Another Extension", key="ext_tab_add"):
            _dialog_add_extension(cid, pid, idx)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    if not _check_password():
        return
    _sidebar()
    view = _nav()["view"]
    if   view == "home":        _view_home()
    elif view == "corporation": _view_corporation()
    elif view == "property":    _view_property()
    elif view == "lease":       _view_lease()
    else:                       _view_home()


if __name__ == "__main__":
    main()
