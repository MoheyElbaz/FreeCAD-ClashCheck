# Changelog

## 0.1.0 (2026-10-21)
First release.

- Clash rule: solid penetration volume above `1e-4` mm³; face contact is a valid fit; no whitelist; one record per
  penetration piece; a failed boolean fails the result.
- Clash Check workbench: Check, Clear and Export commands, a progress dialog with cancel, red result solids and a
  results table.
- Headless Python API (`freecad.ClashCheck.core`) and a command-line checker (`tools/check_file.py`).
- Markdown and CSV reports.
