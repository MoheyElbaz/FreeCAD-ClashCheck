# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""
Check one saved FreeCAD document headless:
    CLASHCHECK_FILE=assembly.FCStd [CLASHCHECK_OUT=report.md] freecadcmd tools/check_file.py
Every visible shape object (App::Links included) is checked against every other. Exit code 0 = no clash, no error.
"""
import importlib.util
import os
import sys

import FreeCAD as App

# the core of the clone this script is in, loaded by file path: whether or not Clash Check is also installed in
# FreeCAD's Mod folder, freecad.__path__ is left alone
_CORE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "freecad", "ClashCheck", "core.py")
_spec = importlib.util.spec_from_file_location("clashcheck_core", _CORE)
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)

path = os.environ["CLASHCHECK_FILE"]
doc = App.openDocument(path)
items = core.collect(doc=doc)
result = core.check(items)
out = os.environ.get("CLASHCHECK_OUT")
if out:
    core.write_reports(result, out)
print(f"{os.path.basename(path)}: {result.summary()}")
print("ITEMS " + ", ".join(i.label for i in items))
for c in sorted(result.clashes, key=lambda c: (c.a, c.b, c.box)):
    b = c.box
    print(f"CLASH {c.piece_a} x {c.piece_b} {c.volume:.4f} mm3 "
          f"x {b[0]:.2f}..{b[1]:.2f} y {b[2]:.2f}..{b[3]:.2f} z {b[4]:.2f}..{b[5]:.2f}")
for a, b, m in result.errors:
    print(f"ERROR {a} x {b}: {m}")
sys.stdout.flush()
os._exit(0 if result.ok else 1)
