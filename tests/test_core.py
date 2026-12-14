# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""
Headless tests for clashcheck.core. Run:
    freecadcmd tests/test_core.py        (macOS: /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd)
Exit code 0 = all passed, 1 = a test failed, 2 = the run crashed before it finished.
Each test asserts measured values (counts, volumes, boxes), not just "no exception".
"""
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
    import freecad
    import Part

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

    # 11. labels are not identities: two items may share a label, and the face cache must not mix them up.
    # The first "P" (at the origin) fills the cache; the second "P" and a third "P" penetrate each other far away.
    # Their corners are outside each other, so only their own faces can show the overlap.
    r = run([("P", box(0, 0, 0)), ("Q", box(5, 0, 0)),
             ("P", box(100, 100, 100)), ("P", box(95, 101, 101, 10, 8, 8))])
    far = [c for c in r.clashes if c.box[0] >= 90]
    expect("a clash between items that share a label is found", len(far) == 1 and abs(far[0].volume - 5 * 8 * 8) < 1e-6,
           r.summary())

    # 12. collect gives duplicate labels apart, so the report says which object is which
    prefs = App.ParamGet("User parameter:BaseApp/Preferences/Document")
    allowed = prefs.GetBool("DuplicateLabels", False)
    prefs.SetBool("DuplicateLabels", True)            # FreeCAD's "allow duplicate object labels" preference
    doc = App.newDocument("clashcheck_labels")
    for name, x in (("Bolt", 0), ("Bolt001", 5)):
        o = doc.addObject("Part::Feature", name)
        o.Shape = box(x, 0, 0)
        o.Label = "Bolt"
    nut = doc.addObject("Part::Feature", "Nut")
    nut.Shape = box(12, 0, 0)                          # into Bolt001 (x 5..15) only
    doc.recompute()
    items = core.collect(doc=doc)
    labels = sorted(i.label for i in items)
    expect("duplicate labels get the object name", labels == ["Bolt (Bolt)", "Bolt (Bolt001)", "Nut"], labels)
    r = core.check(items, pairs={("Bolt", "Nut")})
    expect("pairs given by the shared label test every item with it",
           [(c.a, c.b) for c in r.clashes] == [("Bolt (Bolt001)", "Nut")] and not r.errors, r.summary())
    md = core.report_markdown(r, notes={("Nut", "Bolt"): "press fit"})
    expect("a note given by the shared label is shown", "press fit" in md)
    r = core.check(items, pairs={("Bolt", "Washer")})
    expect("a pair that matches no items is an error, never a pass",
           not r.ok and r.errors == [("Bolt", "Washer", "no such pair of items: not tested")], r.errors)
    App.closeDocument(doc.Name)
    prefs.SetBool("DuplicateLabels", allowed)

    # 13. a user's own group named ClashResults, and what is in it, is never deleted
    doc = App.newDocument("clashcheck_group")
    a = doc.addObject("Part::Feature", "A")
    a.Shape = box(0, 0, 0)
    b = doc.addObject("Part::Feature", "B")
    b.Shape = box(5, 0, 0)
    mine = doc.addObject("App::DocumentObjectGroup", "ClashResults")
    keep = doc.addObject("Part::Feature", "Keep")
    keep.Shape = box(50, 0, 0, 1, 1, 1)
    mine.addObject(keep)
    doc.recompute()
    r = core.check([i for i in core.collect(doc=doc) if i.label in ("A", "B")])
    grp, made = core.make_result_objects(doc, r, restore={"A": 20})
    expect("the user's group and its part survive a run",
           doc.getObject("ClashResults") is not None and doc.getObject("Keep") is not None and grp.Name != "ClashResults",
           [o.Name for o in doc.Objects])
    expect("the result group keeps what to restore", core.restore_map(grp) == {"A": 20}, core.restore_map(grp))
    grp2, made2 = core.make_result_objects(doc, r)
    expect("a second run replaces only the earlier results",
           len(core.result_groups(doc)) == 1 and len([o for o in doc.Objects if core.is_result(o)]) == 1 + len(made2),
           [o.Name for o in doc.Objects])
    expect("the user's group still survives the second run",
           doc.getObject("ClashResults") is not None and doc.getObject("Keep") is not None, [o.Name for o in doc.Objects])
    restore = core.remove_result_objects(doc)
    expect("removing results deletes only result objects",
           not [o for o in doc.Objects if core.is_result(o)] and {o.Name for o in doc.Objects} == {"A", "B", "ClashResults", "Keep"},
           [o.Name for o in doc.Objects])
    expect("removing results gives back what to restore", restore == {}, restore)

    # 13b. named result sets: the old positional call works, and one set never replaces another
    g1, m1 = core.make_result_objects(doc, r, "Run1")
    g2, m2 = core.make_result_objects(doc, r, "Run2")
    expect("make_result_objects(doc, result, name) still works, and both sets are kept",
           len(core.result_groups(doc)) == 2 and len(core.result_groups(doc, "Run1")) == 1, [o.Name for o in doc.Objects])
    core.make_result_objects(doc, r, "Run1")
    expect("a new Run1 replaces only Run1", len(core.result_groups(doc, "Run1")) == 1 and
           len(core.result_groups(doc, "Run2")) == 1 and doc.getObject(g2.Name) is g2, [o.Name for o in doc.Objects])

    # 13c. a copy of a result solid that the user keeps outside the group is not deleted
    kept = doc.copyObject(m2[0])
    core.remove_result_objects(doc)
    expect("a copied result solid outside the group survives", doc.getObject(kept.Name) is not None and
           not core.result_groups(doc), [o.Name for o in doc.Objects])
    App.closeDocument(doc.Name)

    # 14. reports are written as UTF-8, CSV with one line ending per row
    import tempfile
    tmp = tempfile.mkdtemp()
    md_path = os.path.join(tmp, "report.md")
    r = run([("Gehäuse ✓", box(0, 0, 0)), ("ナット", box(5, 0, 0))])
    md_out, csv_out = core.write_reports(r, md_path)
    with open(md_out, "rb") as fh:
        md_bytes = fh.read()
    with open(csv_out, "rb") as fh:
        csv_bytes = fh.read()
    expect("the markdown report is UTF-8", "Gehäuse ✓".encode() in md_bytes and "ナット".encode() in md_bytes)
    calls = []
    real_open = open

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return real_open(*args, **kwargs)

    core.open = spy                     # the module's own name: what write_reports opens files with
    try:
        core.write_reports(r, md_path)
    finally:
        del core.open
    expect("write_reports asks for UTF-8 and no newline translation (else Windows writes \\r\\r\\n)",
           len(calls) == 2 and calls[0].get("encoding") == "utf-8" and calls[1].get("encoding") == "utf-8"
           and calls[1].get("newline") == "", calls)
    expect("the CSV has no doubled line endings", b"\r\r\n" not in csv_bytes and csv_bytes.count(b"\r\n") == 2, csv_bytes[:80])


try:
    main()
except BaseException:
    crashed()

print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + ', '.join(FAILS)}")
sys.stdout.flush()
os._exit(0 if not FAILS else 1)
