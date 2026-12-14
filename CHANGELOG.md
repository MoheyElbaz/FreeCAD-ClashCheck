# Changelog

## 0.2.0 (2026-12-14)
Fixes from the FreeCAD Addon Index review ([FreeCAD/Addons#233](https://github.com/FreeCAD/Addons/issues/233)).

- A clash could be missed when two items had the same label: the broad phase cached face boxes by label, so it could
  use another item's faces and clear a pair that penetrates. The cache is now keyed by item and piece.
- Parts with the same label are reported as `Label (Name)`.
- Check and Clear deleted any object named `ClashResults`, and everything in it. They now delete only objects Clash
  Check made, and the new results group gets another name when that one is taken.
- Check and Clear are each one undo step. A check that fails part way leaves the document as it was.
- A cancelled check no longer changes the document.
- What Clear restores is kept on the results group in the document, so Clear works after a save and reopen. A closed
  document's last result is dropped, so a new document with the same name never gets it.
- The results panel's Close button raised an error under PySide6.
- Double-clicking the row of a deleted clash solid no longer raises.
- Export writes UTF-8, writes the CSV with one line ending per row, and asks before replacing the CSV.
- The progress is FreeCAD's own progress bar (Esc cancels), and it is closed also when the check raises.
- Messages that need the user (no document, too few shapes, nothing to export) open a message box; the rest go to the
  status bar.
- The workbench text is translatable, with a `.ts` template in `resources/translations`.
- The commands have a `CmdType`, the icons are found on FreeCAD's icon path, and widgets come from `QtWidgets`.
- `package.xml`: no `<subdirectory>`, a `<pythonmin>`, and the licence in `LICENSE-Code`, with `LICENSE-Assets` for
  the icons (same licence).
- `tools/check_file.py` loads the core by file path instead of changing `freecad.__path__`, and writes UTF-8.
- Tests: new GUI tests (`tests/test_gui.py`), run in CI under Xvfb. `ruff` and `bandit` run in CI.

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
