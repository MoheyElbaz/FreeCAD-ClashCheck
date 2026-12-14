# Contributing to Clash Check

Issues and pull requests are welcome from anyone.

## Reporting a problem
Open an issue with:
- your FreeCAD version (**Help → About FreeCAD → Copy to clipboard**) and operating system;
- what you ran (the GUI command, or the Python code);
- what you expected and what happened, including the report view or console output;
- if you can, a small `.FCStd` file that shows it. Please do not attach files you are not allowed to share.

A clash that is reported but should not be, or one that is missed, is the most useful kind of report: include the two
objects and, if you know it, the true overlap.

## Pull requests
1. Fork the repository and create a branch from `main`.
2. Keep the change focused: one fix or feature per pull request.
3. Run the tests and the linters, and make sure they pass:
   ```sh
   freecadcmd tests/test_core.py
   FreeCAD tests/test_gui.py
   ruff check . && bandit -c pyproject.toml -r freecad tools
   ```
4. A change to the clash rule (what counts as a clash, the tolerance, how pieces are split or reported) needs a test in
   `tests/test_core.py` that asserts a measured value (a volume, a count or a box), not only "no exception".
5. Match the style of the surrounding code. GUI code uses FreeCAD's `PySide` wrapper with widgets from `QtWidgets`, and
   the add-on never changes `sys.path`. Every change to a document is one undo step. User-facing text goes through
   `translate()` or `QT_TRANSLATE_NOOP()`; refresh the `.ts` file with `lupdate` (see the README).
6. Describe what changed and why in the pull request.

## Licence of contributions
Clash Check is licensed under the GNU General Public License v3.0 or later (`GPL-3.0-or-later`). By submitting a pull
request you agree that your contribution is licensed under the same terms. New source files carry the header:

```python
# SPDX-License-Identifier: GPL-3.0-or-later
```
