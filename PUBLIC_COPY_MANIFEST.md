# Public Copy Manifest

Copy only these files and folders into the new clean `payments-tracker` repository.

```text
.github/workflows/ci.yml
.gitignore
README.md
PUBLIC_COPY_MANIFEST.md
config/__init__.py
config/settings.py
create_example_data.py
data/input/.gitkeep
data/output/.gitkeep
main.py
pyproject.toml
requirements-dev.txt
requirements.txt
services/__init__.py
services/bank_importer.py
services/excel_io.py
services/finance_report.py
services/import_history.py
services/matcher.py
services/payer_mapping.py
services/payment_rules.py
services/processor.py
services/reports.py
services/storage.py
services/students.py
services/text_utils.py
services/tracker_input.py
services/validation.py
tests/test_characterization.py
```

Do not copy:

```text
.git/
.idea/
.venv/
data/input/*.xls
data/input/*.xlsx
data/input/bank_reports/
data/input/legacy/
data/output/*.xlsx
demo_workspace/
```

The synthetic demo files should be regenerated in the clean repository with:

```bash
python main.py demo-data --base-dir demo_workspace --overwrite
```
