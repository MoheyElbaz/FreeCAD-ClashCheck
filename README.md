# Clash Check for FreeCAD

[![Tests](https://github.com/MoheyElbaz/FreeCAD-ClashCheck/actions/workflows/tests.yml/badge.svg)](https://github.com/MoheyElbaz/FreeCAD-ClashCheck/actions/workflows/tests.yml)

A solid interference (clash) check for FreeCAD assemblies.

![A pin through a bracket wall and a block sunk into a plate, each clash shown as a red solid](docs/images/demo.png)

**The rule:** a clash is *solid penetration*, meaning the solids of `a.common(b)` whose volume is above a numerical
tolerance (default `1e-4` mm³). Nominal face-to-face contact gives a zero-volume interface (faces, edges or points),
and that is a valid fit. Models stay at their true engineering dimensions: nothing has to be moved apart to satisfy
the check.

- **Nothing is excused.** There is no "expected" list and no whitelist. A designed penetration, such as a press fit or
  a supplier model that draws a spring uncompressed, is reported like any other, and the reader judges it.
- **One record per penetration piece**, each with its own volume and bounding box. Two separate overlaps between the
  same two parts are two records, never one merged total.
- **Fails closed.** A boolean that fails is an error, and the result is not ok.

FreeCAD has no built-in interference check yet ([FreeCAD issue #28165](https://github.com/FreeCAD/FreeCAD/issues/28165)).

## Status
Version 0.2.0. The tests run on every push with FreeCAD 1.0.2, 1.1.4 and 26.3 on Linux, with and without the GUI, and I use it with FreeCAD 1.1.3
on macOS. It needs FreeCAD 1.0 or later. Reports from other versions and platforms are welcome.

## Install

### Addon Manager, custom repository (works now)
1. **Edit → Preferences → Addon Manager → Custom repositories**: add
   `https://github.com/MoheyElbaz/FreeCAD-ClashCheck` with branch `main`.
2. Open **Tools → Addon Manager**, find **ClashCheck**, click **Install**, and restart FreeCAD.

Once the add-on is listed in the official FreeCAD Addon Index, step 1 is no longer needed.

### Manual
Clone the repository into the `Mod` folder of FreeCAD's user data folder, named `ClashCheck`, then restart FreeCAD.
Type `App.getUserAppDataDir()` in FreeCAD's Python console to see that folder. For example, on macOS with FreeCAD 1.1:

```sh
git clone https://github.com/MoheyElbaz/FreeCAD-ClashCheck.git \
  "$HOME/Library/Application Support/FreeCAD/v1-1/Mod/ClashCheck"
```

## Use in the GUI
Switch to the **Clash Check** workbench. It has three commands:

- **Check clashes** runs on the selected objects (two or more), or on every visible shape of the active document. If
  fewer than two shapes are visible (for example a file saved by a headless script, whose links open hidden), it
  checks every shape object and says so. It adds a **Clash results** group with one red solid per penetration
  piece, dims the checked parts, and opens a results table. Double-click a row to zoom to that clash.
- **Clear clash results** removes the red solids and restores the parts' transparency, also after the file was saved
  and reopened. It only ever deletes objects Clash Check made.
- **Export clash report** writes the last result as Markdown and CSV (UTF-8), and asks before replacing a CSV file.

A check and a Clear are each one undo step (**Edit → Undo**). A cancelled check leaves the document as it was. While
another tool is editing (a sketch, a placement), Check and Clear wait: finish or cancel that tool first.

Part features, App::Links and App::Part containers are all supported, each in its global placement. A compound (for
example an imported board with its components) is split into its children, and each child is reported as
`Label[i]`.

## Use from Python (also headless, in `freecadcmd`)
```python
from freecad.ClashCheck import core as cc

items = cc.collect(doc=App.ActiveDocument)        # or cc.items_from_shapes([(label, shape), ...])
result = cc.check(items)                          # tolerance=1e-4 mm3
for c in result.clashes:
    print(c.piece_a, c.piece_b, c.volume, c.box)  # box = (xmin, xmax, ymin, ymax, zmin, zmax)
print(cc.report_markdown(result))
assert result.ok                                  # no clash and no error
```

Check a saved file from the command line (exit code 0 means no clash and no error):

```sh
CLASHCHECK_FILE=assembly.FCStd CLASHCHECK_OUT=report.md freecadcmd tools/check_file.py
```

## Performance
Every pair of pieces whose bounding boxes touch goes through an exact boolean, so a large assembly takes a while:
about 40 parts split into about 90 pieces take around three minutes on a laptop. FreeCAD's progress bar shows how far
it is; press **Esc** to cancel.

## Tests
```sh
freecadcmd tests/test_core.py        # the clash rule, headless
FreeCAD tests/test_gui.py            # the commands, in the GUI (on Linux without a display: xvfb-run -a FreeCAD ...)
```
Exit code 0 means all passed, 1 that a test failed, and 2 that the run crashed before it finished. The tests check the
code in the checkout they run from, also when another copy is installed in FreeCAD's Mod folder.

The core tests assert measured volumes and boxes: face contact, a 0.1 mm penetration, two separate penetrations, a part
wholly inside another, the tolerance boundary, curved contact, compound children, a forced boolean failure, App::Link
and App::Part placements, repeated runs, parts that share a label, and a user's own group named `ClashResults`.
The GUI tests cover undo and redo, Clear, cancel, a failure part way through, save and reopen, closed documents,
another tool editing, results from 0.1, the results table and Export. `tests/test_install.py` checks that the add-on
loads from a real Mod folder.

`ruff` and `bandit` run in CI with the settings in `pyproject.toml`.

## Translations
The workbench is available in English and Arabic: it follows FreeCAD's language setting.
`freecad/ClashCheck/resources/translations/ClashCheck.ts` holds the source strings. To add a language, copy it to
`ClashCheck_<code>.ts` (for example `ClashCheck_de.ts`), translate it (Qt Linguist works), and compile it next to it:

```sh
lrelease freecad/ClashCheck/resources/translations/ClashCheck_de.ts
```

After changing the text in the code, refresh the template and every language file, then compile again:

```sh
lupdate freecad/ClashCheck/*.py -no-obsolete -ts freecad/ClashCheck/resources/translations/*.ts
```

The GUI tests fail when a language file misses a string or its `.qm` file is out of date.

## Contributing
Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). To report a security problem, see
[SECURITY.md](SECURITY.md).

## Licence
Copyright (C) 2026 Mohey Elbaz.

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
version. It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied
warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See [LICENSE-Code](LICENSE-Code) for the full text
(SPDX: `GPL-3.0-or-later`). The icons are under the same licence: see [LICENSE-Assets](LICENSE-Assets).
