# Payments Tracker

Payments Tracker is a local Python CLI application that imports bank statement spreadsheets, identifies incoming student payments, matches payers to students, and generates an editable Excel report.

## Problem

Tutors and small education businesses often receive payments from parents, relatives, or different bank cards. Manual reconciliation across bank exports and student lists is slow and error-prone. This project automates the repetitive parts while keeping ambiguous payments visible for manual review.

## Implemented Features

- Import `.xls` and `.xlsx` bank reports from a local folder.
- Keep incoming transactions and ignore outgoing expenses.
- Prevent duplicate transaction imports using `(date, payer, amount, description)`.
- Read one editable input workbook: `data/input/tracker_input.xlsx`.
- Match payers to students by exact normalized payer mapping.
- Use fuzzy matching for close payer-name variants above a configurable threshold.
- Mark unclear lesson-like payments for review instead of guessing.
- Filter lesson-like amounts using configurable multiples and exact amount rules.
- Preserve manual transaction corrections when using `import-new`.
- Generate a single Excel output workbook: `data/output/finance_report.xlsx`.
- Provide validation, rebuild, import-new, and demo-data CLI commands.
- Include synthetic demo data only.

## Technology Stack

- Python 3.11+ / 3.12
- pandas
- openpyxl
- rapidfuzz
- xlrd for legacy `.xls` input
- pytest
- ruff
- black

## Architecture

```mermaid
flowchart LR
    A["tracker_input.xlsx"] --> C["CLI processor"]
    B["bank_reports/*.xls(x)"] --> C
    C --> D["Normalize transactions"]
    D --> E["Lesson-like payment rules"]
    E --> F["Exact payer map"]
    F --> G["Fuzzy matching"]
    G --> H["Review / ignored status"]
    H --> I["finance_report.xlsx"]
```

The code is intentionally small:

- `main.py` contains the CLI entry point.
- `config/` stores default paths and constants.
- `services/bank_importer.py` reads and normalizes bank spreadsheets.
- `services/tracker_input.py` loads and validates manual configuration.
- `services/payment_rules.py` contains configurable amount and ignored-keyword rules.
- `services/processor.py` classifies transactions.
- `services/reports.py` builds report tables.
- `services/finance_report.py` writes the Excel workbook.
- `tests/` contains pytest coverage using synthetic data.

## Project Structure

```text
payments-tracker/
  config/
  services/
  tests/
  data/
    input/
      .gitkeep
    output/
      .gitkeep
  main.py
  create_example_data.py
  requirements.txt
  requirements-dev.txt
  pyproject.toml
```

The repository intentionally does not track real bank statements or generated reports.

## Installation

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

## Quick Start With Synthetic Data

Create a fictional demo workspace:

```bash
python main.py demo-data --base-dir demo_workspace --overwrite
```

Run the app against the generated demo files:

```bash
python main.py rebuild \
  --tracker-input demo_workspace/data/input/tracker_input.xlsx \
  --bank-dir demo_workspace/data/input/bank_reports \
  --finance-report demo_workspace/data/output/finance_report.xlsx
```

Open:

```text
demo_workspace/data/output/finance_report.xlsx
```

The synthetic demo includes exact matches, normalized payer matches, fuzzy matches, unmatched lesson-like payments, ignored internal transfers, per-lesson students, and a monthly student.

## CLI Examples

Show help:

```bash
python main.py --help
```

Validate input files without importing:

```bash
python main.py validate-input
```

Rebuild the report from all bank files:

```bash
python main.py rebuild
```

Import only files that are not already listed in the report import log:

```bash
python main.py import-new
```

Pass explicit bank files:

```bash
python main.py rebuild --bank path/to/report_1.xlsx path/to/report_2.xls
```

Use custom paths:

```bash
python main.py rebuild \
  --tracker-input path/to/tracker_input.xlsx \
  --bank-dir path/to/bank_reports \
  --finance-report path/to/finance_report.xlsx
```

## Input Workbook Format

`tracker_input.xlsx` is the manual source of truth.

### Students

| column | description |
|---|---|
| `student_name` | Display name used in reports |
| `price` | Lesson price or monthly price |
| `payment_type` | `per_lesson` or `monthly` |
| `active` | `yes` or `no` |
| `notes` | Optional notes |

### Payer Map

| column | description |
|---|---|
| `payer` | Bank payer name as it may appear in statements |
| `student` | Student receiving credit for that payer |
| `comment` | Optional note |

One student can have multiple payers. One payer must not map to multiple students.

### Settings

| setting | example | purpose |
|---|---:|---|
| `lesson_multiples` | `600,250,500,200` | Amounts divisible by these values are lesson-like |
| `exact_amounts` | `6500` | Exact incoming amounts treated as lesson-like |
| `ignored_keywords` | `own account transfer,refund` | Lesson-like transfers to ignore unless explicitly mapped |
| `fuzzy_threshold` | `85` | Minimum score for fuzzy auto-match |

## Bank Report Format

The importer detects common column names in English and Ukrainian. A synthetic minimal file can use:

| Date | Payer | Amount | Description |
|---|---|---:|---|
| 2026-01-05 | Morgan Stone | 1200 | Lesson payment |

Only positive amounts are imported. Negative amounts are treated as expenses and ignored at import time.

## Matching Workflow

1. Normalize payer names by lowercasing, removing accents, and collapsing punctuation/spaces.
2. Ignore non-lesson-like incoming amounts using configurable amount rules.
3. Ignore lesson-like transfers containing configured ignored keywords.
4. Apply exact normalized payer mapping from `Payer Map`.
5. Apply fuzzy matching against configured payer names and student names.
6. Mark remaining lesson-like transactions as `review`.

Statuses:

- `auto_mapped`: exact payer mapping from `tracker_input.xlsx`.
- `auto`: fuzzy match above threshold.
- `manual`: preserved user correction in an existing report.
- `review`: lesson-like payment that needs manual mapping.
- `ignored`: incoming transfer excluded from summaries.

## Generated Report

`finance_report.xlsx` contains:

- `Dashboard`: month-level overview.
- `Monthly Summary`: incoming, mapped, unmatched, and ignored totals.
- `Student Summary`: mapped payments by student and month.
- `Transactions`: normalized transaction ledger.
- `Unmatched`: lesson-like payments requiring review.
- `Payer Candidates`: grouped payer candidates for mapping decisions.
- `Import Log`: imported files and duplicate counts.
- `Settings`: copied settings used for the report.

## Manual Corrections

If a user edits `Transactions` in an existing `finance_report.xlsx` and sets `status` to `manual`, `python main.py import-new` preserves that row during merge. Rebuild intentionally starts from scratch.

## Testing

```bash
python -m pytest
python -m ruff check .
python -m black --check .
```

## Data Privacy

All examples in this repository are synthetic. Real bank statements, payer names, student names, generated reports, IDE settings, virtual environments, and temporary Excel files are excluded by `.gitignore`.

Important: if a previous repository history contained private files, do not publish that history. Create a new clean repository and copy only the approved public files.

## Current Limitations

- Bank format detection is heuristic and may need a small adapter for unusual exports.
- Fuzzy matching is intentionally conservative but still requires human review of generated results.
- Manual corrections are preserved for `import-new`, not for full `rebuild`.
- The app is a local CLI tool, not a web application.

## Planned Future Improvements

- More bank-specific parsers with clear error diagnostics.
- Optional diagnostic command for unmatched payer analysis.
- Richer Excel formulas for lesson carryover tracking.
- A small packaging setup for installation as `payments-tracker`.
- More screenshots generated from synthetic data.

## Suggested Repository Metadata

Description:

```text
Local Python CLI for reconciling student payments from bank Excel statements into editable Excel reports.
```

Topics:

```text
python, pandas, openpyxl, excel-automation, cli, rapidfuzz, pytest, data-processing, portfolio-project
```
