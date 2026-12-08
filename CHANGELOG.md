# Changelog

## 0.1.1 (2026-12-08)
No change to the add-on itself.

- Tests: a crash in the middle of the run now exits with code 2. Before, `freecadcmd` exited 0 on an uncaught
  exception, so a crash read as a pass.
- Tests: they now check the code in the checkout they run from. Before, with Clash Check also installed in FreeCAD's
  Mod folder, they imported the installed copy.
- CI: the tests run on every push and pull request with FreeCAD 1.0.2, 1.1.4 and 26.3 on Linux.
- SECURITY.md: how to report a security problem privately.

## 0.1.0 (2026-10-21)
First release.

- Clash rule: solid penetration volume above `1e-4` mm³; face contact is a valid fit; no whitelist; one record per
  penetration piece; a failed boolean fails the result.
- Clash Check workbench: Check, Clear and Export commands, a progress dialog with cancel, red result solids and a
  results table.
- Headless Python API (`freecad.ClashCheck.core`) and a command-line checker (`tools/check_file.py`).
- Markdown and CSV reports.
