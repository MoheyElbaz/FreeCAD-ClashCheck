"""
Check one saved FreeCAD document headless:
    CLASHCHECK_FILE=assembly.FCStd [CLASHCHECK_OUT=report.md] freecadcmd ClashCheck/tools/check_file.py
Every visible shape object (App::Links included) is checked against every other. Exit code 0 = no clash, no error.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import FreeCAD as App
from clashcheck import core

path = os.environ["CLASHCHECK_FILE"]
doc = App.openDocument(path)
items = core.collect(doc=doc)
result = core.check(items)
text = core.report_markdown(result)
out = os.environ.get("CLASHCHECK_OUT")
if out:
    open(out, "w").write(text)
    open(os.path.splitext(out)[0] + ".csv", "w").write(core.report_csv(result))
print(f"{os.path.basename(path)}: {result.summary()}")
print("ITEMS " + ", ".join(i.label for i in items))
for c in sorted(result.clashes, key=lambda c: (c.a, c.b, c.box)):
    b = c.box
    print(f"CLASH {c.piece_a} x {c.piece_b} {c.volume:.4f} mm3 x {b[0]:.2f}..{b[1]:.2f} y {b[2]:.2f}..{b[3]:.2f} z {b[4]:.2f}..{b[5]:.2f}")
for a, b, m in result.errors:
    print(f"ERROR {a} x {b}: {m}")
sys.stdout.flush()
os._exit(0 if result.ok else 1)
