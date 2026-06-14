# Lease Abstract Extractor

## Purpose
Extract structured lease data from commercial real estate documents and output a clean Excel file.

## Run Command
```bash
python3 extract.py input/
```
Output is written to `output/lease_abstract.xlsx`.

## Input Formats
- PDF leases (text-based and scanned)
- Excel rent rolls (`.xlsx`, `.xls`)
- CSV files
- Scanned images (`.png`, `.jpg`, `.jpeg`, `.tiff`)

## Fields Extracted
### Core fields
tenant_name, suite, sf, lease_start, lease_end, monthly_rent, annual_rent, rent_per_sf,
lease_type, status, rent_escalations, renewal_options, termination_options, cam_charges,
cam_cap, ti_allowance, free_rent, concessions, notes, source_file

### Structured rent schedule (`rent_schedule`)
List of `RentStep` objects, one per lease period (free rent, Year 1, Year 2, option periods, etc.).
Each step: `period`, `start_date`, `end_date`, `monthly_rent`, `annual_rent`, `rent_per_sf`, `notes`.
Used by excel_writer to auto-detect and highlight the **current lease phase** as of today's date.

### Missing provisions (`missing_provisions`)
Claude checks the document against 23 standard commercial lease clauses and returns a list of
any that are absent or inadequately addressed. Displayed as a red alert section in the abstract card.

Standard checklist: rent escalation, renewal options, early termination, CAM reconciliation,
tenant and landlord insurance, indemnification, permitted use, assignment/subletting, maintenance
obligations (landlord + tenant), holdover, default/cure/remedies, force majeure, SNDA, estoppel,
notice requirements, security deposit, landlord access, alterations approval, signage,
parking, utilities.

## Output Excel (3 sheets — gridlines off, Calibri font, tab-coloured)

### Rent Roll (navy tab)
- Row 1: "RENT ROLL · Generated [date]" full-width navy title bar
- Row 2: colour-banded group headers — PROPERTY · LEASE TERM · TERM PROGRESS · CURRENT PHASE ·
  FINANCIALS · CAM & EXPENSES · OPTIONS & RIGHTS · NOTES
- Row 3: steel-blue column headers (27 columns total), auto-filter
- Rows 4+: data with very subtle alternating rows, freeze panes at A4, totals row
- TERM PROGRESS columns: Days Remaining (traffic-light fill: red <90d, amber <365d, green ≥365d),
  Months Remaining, % Elapsed
- CURRENT PHASE columns (teal fill): auto-computed from rent_schedule — Phase name,
  Phase Monthly Rent, Phase Annual Rent, Phase Rent/SF

### Lease Abstracts (steel-blue tab)
Per-tenant card layout (gridlines off, no outer border — clean open design):
- Navy title bar: "LEASE ABSTRACT · [Tenant] · Suite [X]"
- Sections (steel-blue headers, light-gray label col, white value col):
  1. PROPERTY & LEASE TERM — suite, SF, type, status, dates, days/months remaining, % elapsed
  2. FINANCIAL TERMS — rents, escalations, free rent, TI
  3. CAM & OPERATING EXPENSES
  4. OPTIONS & RIGHTS
  5. NOTES
- Teal section: **CURRENT LEASE PHASE** — phase name + current PSF/monthly/annual (auto-computed)
- Steel-blue section: **RENT SCHEDULE** — every step listed; current step highlighted in green
- Dark maroon section: **⚠ POTENTIAL MISSING PROVISIONS** — red background rows, one per clause

Cards separated by 4 blank rows.

### Property Summary (teal tab)
- Full-width navy title bar with date
- OVERALL STATISTICS: record count, total SF, occupied SF, vacancy rate, monthly/annual rent, avg PSF
- LEASE EXPIRY ALERTS: red row = expiring <90 days, amber row = 90–365 days
- LEASE TYPE BREAKDOWN
- STATUS BREAKDOWN

## Colour palette
| Use | Hex |
|---|---|
| Navy (title bars, primary headers) | `1F3864` |
| Steel blue (section/col headers) | `1E6091` |
| Teal (current phase) | `1A6B4A` |
| Maroon (missing provisions) | `7B1C1C` |
| Alternating rows | `F5F9FE` |
| Label column fill | `EEF3FA` |
| Current phase fill | `EAF5EE` |
| Missing provisions fill | `FEF5F5` |

## Architecture
```
extract.py              CLI entry point
extractor/
  models.py            RentStep · LeaseRecord · LeaseExtraction (Pydantic)
  parsers.py           PDF (pdfplumber + pypdfium2 fallback) · Excel/CSV (pandas) · image (base64)
  extractor.py         claude-opus-4-8 via tool use (extract_leases) · rent schedule · gap analysis
  excel_writer.py      openpyxl — 3 professional sheets with current-phase detection
```

## Technology
- Python 3.11+
- `anthropic` — Claude API with tool use (`client.messages.create` + `tools`)
- Model: `claude-sonnet-4-6` for text docs (structured extraction, 3× cheaper than Opus);
  `claude-opus-4-8` for scanned images (vision quality matters). Auto-escalates to Opus on
  the final correction attempt if Sonnet still has validation errors.
- `pdfplumber` — PDF text + table extraction
- `pypdfium2` — renders scanned PDF pages to images (2× scale) when pdfplumber finds no text
- `pandas` — Excel/CSV parsing
- `openpyxl` — Excel output
- `Pillow` — image conversion (TIFF → PNG)

## Environment
```bash
export ANTHROPIC_API_KEY=your_key_here
```

## Notes
- Scanned PDFs are handled automatically: pages rendered to PNG via pypdfium2, sent to Claude
  vision in 8-page chunks
- Structured output uses the `extract_leases` tool (not `messages.parse`), compatible with image payloads
- **Self-correction loop** (`_MAX_CORRECTIONS = 2`): after each extraction, `_validate()` checks date
  formats, date logic (start < end), rent arithmetic (monthly × 12 ≈ annual), and rent-schedule
  continuity (no gaps or overlaps). Issues are sent back to Claude as a `tool_result` message so it
  corrects only the broken fields — the document is **not** re-sent, keeping correction cheap.
  On the final attempt the model escalates to Opus if it hasn't already.
- Derives `annual_rent` from `monthly_rent × 12` if not stated, and vice versa
- Current lease phase is computed client-side from the extracted `rent_schedule` — no extra API call

## Working Style
- If Claude knows of a more efficient way to accomplish something the user is doing, proactively say so and present the options — don't wait to be asked.
