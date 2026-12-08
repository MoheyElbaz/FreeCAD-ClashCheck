# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""
Headless tests for clashcheck.core. Run:
    freecadcmd tests/test_core.py        (macOS: /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd)
Exit code 0 = all passed, 1 = a test failed, 2 = the run crashed before it finished.
Each test asserts measured values (counts, volumes, boxes), not just "no exception".
"""
import math
import os
import sys
import traceback


def crashed():
    """freecadcmd exits 0 on an uncaught exception, so a crash would read as a pass. Exit 2 instead."""
    traceback.print_exc()
    print("\nCRASHED: a test raised before the run finished")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(2)


try:
    import FreeCAD as App
    import Part
    import freecad

    # test the code in this checkout, also when another copy is installed in FreeCAD's Mod folder:
    # FreeCAD imports freecad.ClashCheck from there at startup, so drop it and put this checkout first
    _PKG_PARENT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "freecad")
    for _name in [m for m in sys.modules if m == "freecad.ClashCheck" or m.startswith("freecad.ClashCheck.")]:
        del sys.modules[_name]
    if _PKG_PARENT in freecad.__path__:
        freecad.__path__.remove(_PKG_PARENT)
    freecad.__path__.insert(0, _PKG_PARENT)

    from freecad.ClashCheck import core
except BaseException:
    crashed()


V = App.Vector
FAILS = []


def expect(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        FAILS.append(name)


def box(x, y, z, dx=10, dy=10, dz=10):
    return Part.makeBox(dx, dy, dz, V(x, y, z))


def run(named):
    return core.check(core.items_from_shapes(named))


def main():
    # 0. the code under test is this checkout, not an installed copy
    here = os.path.realpath(os.path.join(_PKG_PARENT, "ClashCheck"))
    expect("the code under test is this checkout", os.path.realpath(os.path.dirname(core.__file__)) == here,
           core.__file__)

    # 1. nominal face contact: zero volume, never a clash
    r = run([("A", box(0, 0, 0)), ("B", box(10, 0, 0))])
    expect("face contact is not a clash", len(r.clashes) == 0 and not r.errors and r.ok, r.summary())

    # 2. a 0.1 mm penetration: one piece, exact volume 0.1 x 10 x 10 = 10 mm3
    r = run([("A", box(0, 0, 0)), ("B", box(9.9, 0, 0))])
    expect("0.1 mm penetration is one clash", len(r.clashes) == 1, r.summary())
    expect("its volume is exact", r.clashes and abs(r.clashes[0].volume - 10.0) < 1e-6, r.clashes and r.clashes[0].volume)
    expect("its box is the overlap", r.clashes and abs(r.clashes[0].box[0] - 9.9) < 1e-6 and abs(r.clashes[0].box[1] - 10.0) < 1e-6)
    expect("a clash makes the result not ok", not r.ok)

    # 3. ONE solid that penetrates in TWO separate places: two records, each with its own box (never merged)
    u = box(0, 0, 0, 30, 10, 2).fuse([box(0, 0, 2, 4, 10, 8), box(26, 0, 2, 4, 10, 8)]).removeSplitter()   # a U
    lid = box(-1, 0, 9, 32, 10, 2)                                          # sits 1 mm down into both legs
    r = run([("U", u), ("Lid", lid)])
    expect("two separate penetrations are two records", len(r.clashes) == 2, r.summary())
    xs = sorted(round(c.centre[0], 3) for c in r.clashes)
    expect("each record is at its own leg", xs == [2.0, 28.0], xs)
    expect("each leg volume is 4 x 10 x 1 = 40 mm3", all(abs(c.volume - 40.0) < 1e-6 for c in r.clashes), [c.volume for c in r.clashes])

    # 4. a box wholly inside another (boundaries never cross): still a clash
    r = run([("Outer", box(0, 0, 0, 20, 20, 20)), ("Inner", box(5, 5, 5, 2, 2, 2))])
    expect("a part inside a part is a clash", len(r.clashes) == 1 and abs(r.clashes[0].volume - 8.0) < 1e-6, r.summary())

    # 5. tolerance boundary: 5e-5 mm3 is noise, 5e-4 mm3 is a clash
    r1 = run([("A", box(0, 0, 0)), ("B", box(9.9999995, 0, 0))])      # 5e-7 x 100 = 5e-5 mm3
    r2 = run([("A", box(0, 0, 0)), ("B", box(9.999995, 0, 0))])       # 5e-6 x 100 = 5e-4 mm3
    expect("5e-5 mm3 is below the tolerance", len(r1.clashes) == 0, r1.summary())
    expect("5e-4 mm3 is a clash", len(r2.clashes) == 1, r2.summary())

    # 6. curved face contact: a cylinder standing on a plate is not a clash
    r = run([("Plate", box(-10, -10, -2, 20, 20, 2)), ("Cyl", Part.makeCylinder(3, 10, V(0, 0, 0)))])
    expect("a cylinder resting on a plate is not a clash", len(r.clashes) == 0 and not r.errors, r.summary())

    # 7. a compound is split: each child tested and labelled on its own
    comp = Part.Compound([box(0, 0, 0, 2, 2, 2), box(20, 0, 0, 2, 2, 2)])
    r = run([("Comp", comp), ("Hit", box(21, 0, 0, 2, 2, 2))])
    expect("compound child hit is reported on the right child", len(r.clashes) == 1 and r.clashes[0].piece_a == "Comp[1]",
           [c.piece_a for c in r.clashes])

    # 8. a failed boolean is an ERROR and fails the result (never a pass)
    orig = core._common


    def boom(a, b):
        raise RuntimeError("forced failure")


    core._common = boom
    r = run([("A", box(0, 0, 0)), ("B", box(5, 0, 0))])
    core._common = orig
    expect("a failed boolean is recorded as an error", len(r.errors) == 1 and "forced failure" in r.errors[0][2], r.errors)
    expect("an error makes the result not ok", not r.ok)

    # 9. document objects: an App::Link's placement, and an App::Part container's placement, are honoured
    doc = App.newDocument("clashcheck_test")
    a = doc.addObject("Part::Feature", "A")
    a.Shape = box(0, 0, 0)
    src = doc.addObject("Part::Feature", "Src")
    src.Shape = box(0, 0, 0)
    src.Visibility = False                                  # only the link is a part of the assembly
    link = doc.addObject("App::Link", "L")
    link.LinkedObject = src
    link.Placement = App.Placement(V(9.5, 0, 0), App.Rotation())
    cont = doc.addObject("App::Part", "Holder")
    inner = doc.addObject("Part::Feature", "Inner")
    inner.Shape = box(0, 0, 0, 2, 2, 2)
    cont.addObject(inner)
    cont.Placement = App.Placement(V(0, 0, 9), App.Rotation())     # inner now z 9..11: 1 mm into A
    doc.recompute()
    items = core.collect(doc=doc)
    labels = sorted(i.label for i in items)
    r = core.check(items)
    pairs = sorted((c.a, c.b) for c in r.clashes)
    expect("collect takes the link and the container's child, not the hidden source", labels == ["A", "Inner", "L"], labels)
    vols = sorted(round(c.volume, 6) for c in r.clashes)
    expect("link at x 9.5 penetrates 0.5 x 10 x 10 = 50 mm3; container child 2 x 2 x 1 = 4 mm3", vols == [4.0, 50.0], (pairs, vols))
    grp, made = core.make_result_objects(doc, r)
    expect("one result solid per clash", len(made) == 2 and all(abs(m.Shape.Volume - c.volume) < 1e-6 for m, c in zip(made, r.clashes)))
    again = sorted(i.label for i in core.collect(doc=doc))
    expect("a second collect skips the red result solids", again == ["A", "Inner", "L"], again)
    r_again = core.check(core.collect(doc=doc))
    expect("a second check gives the same clashes", sorted(round(c.volume, 6) for c in r_again.clashes) == [4.0, 50.0],
           [c.volume for c in r_again.clashes])
    App.closeDocument(doc.Name)

    # 10. reports carry every piece
    md = core.report_markdown(run([("U", u), ("Lid", lid)]))
    expect("the markdown lists both leg clashes", md.count("| U | Lid |") == 2, md[:200])


try:
    main()
except BaseException:
    crashed()

print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + ', '.join(FAILS)}")
sys.stdout.flush()
os._exit(0 if not FAILS else 1)
