# Clash Check (FreeCAD add-on)

A solid interference check for FreeCAD 1.x assemblies.

**Rule:** a clash is *solid penetration*, meaning the solids of `a.common(b)` whose volume is above a numerical
tolerance (default `1e-4` mm³). Nominal face-to-face contact gives a zero-volume interface (faces, edges or points) and
is a valid fit. Models stay at their true engineering dimensions; nothing is moved apart to satisfy the check.

- **Nothing is excused.** There is no "expected" list and no whitelist: a designed penetration is reported like any
  other, and the reader judges it.
- **One record per penetration piece**, each with its own volume and box. Pieces are never merged per pair.
- **Fails closed.** A boolean that fails is an error, and the result is not ok.

## Install
Link (or copy) the `ClashCheck` folder into FreeCAD's user `Mod` folder, then restart FreeCAD. On macOS with
FreeCAD 1.1:

```sh
ln -s "$PWD/ClashCheck" "$HOME/Library/Application Support/FreeCAD/v1-1/Mod/ClashCheck"
```

## GUI
Switch to the **Clash Check** workbench. It has three commands:
- **Check clashes**: runs on the selected objects (two or more), or on every visible shape of the active document.
  If fewer than two shapes are visible (for example a file saved by a headless script, whose links open hidden), it
  checks every shape object and says so in the console. It adds a `ClashResults` group with one red solid per
  penetration piece, dims the other parts, and opens a results table. Double-click a row to zoom to that clash.
- **Clear clash results**: removes the red solids and restores the parts.
- **Export clash report**: writes markdown and CSV.

## Python (headless, also in `freecadcmd`)
```python
import clashcheck.core as cc
items = cc.collect(doc=App.ActiveDocument)                      # or cc.items_from_shapes([(label, shape), ...])
result = cc.check(items)                                        # tolerance=1e-4 mm3
print(cc.report_markdown(result))
assert result.ok                                                 # no clash, no error
```

`collect` takes Part features and App::Links, expands App::Part containers and groups, and uses each object's
global placement. A compound is split into its children (`Label[i]`), and a multi-solid shape into its solids.

## Tests
```sh
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd ClashCheck/tests/test_core.py
```
