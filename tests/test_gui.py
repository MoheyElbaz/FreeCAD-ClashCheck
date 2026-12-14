# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""
GUI tests for clashcheck.gui: undo, Clear, cancel, save and reopen, closed documents, export, the results table.
They need FreeCAD with its GUI, and quit it when they finish. Run:
    FreeCAD tests/test_gui.py            (macOS: /Applications/FreeCAD.app/Contents/MacOS/FreeCAD tests/test_gui.py)
    xvfb-run -a FreeCAD tests/test_gui.py      (Linux without a display)
Exit code 0 = all passed, 1 = a test failed, 2 = the run crashed before it finished.
Message boxes and the file dialog are replaced by stubs, so the run never waits for a click.
"""
import os
import sys
import tempfile
import traceback


def say(text):
    """Straight to the process's stdout: in the GUI, print() goes through FreeCAD's buffered console, and
    os._exit() would drop whatever it still holds."""
    os.write(1, (text + "\n").encode("utf-8"))


def crashed():
    """FreeCAD keeps running after an uncaught exception in a macro, so a crash would hang or read as a pass."""
    say(traceback.format_exc())
    say("CRASHED: a test raised before the run finished")
    os._exit(2)


try:
    import FreeCAD as App
    import freecad
    import FreeCADGui as Gui
    import Part

    # test the code in this checkout, also when another copy is installed in FreeCAD's Mod folder
    _PKG_PARENT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "freecad")
    for _name in [m for m in sys.modules if m == "freecad.ClashCheck" or m.startswith("freecad.ClashCheck.")]:
        del sys.modules[_name]
    if _PKG_PARENT in freecad.__path__:
        freecad.__path__.remove(_PKG_PARENT)
    freecad.__path__.insert(0, _PKG_PARENT)

    from freecad.ClashCheck import core, gui, init_gui  # noqa: F401  (init_gui adds the icon path)
except BaseException:
    crashed()


V = App.Vector
FAILS = []
TOLD = []           # messages that would have opened a message box
ASKED = []          # questions that would have opened a message box, answered with ANSWER[0]
ANSWER = [False]


def expect(name, cond, detail=""):
    say(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        FAILS.append(name)


def box(x, y, z, dx=10, dy=10, dz=10):
    return Part.makeBox(dx, dy, dz, V(x, y, z))


def part(doc, name, shape, transparency=0):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    o.ViewObject.Transparency = transparency
    return o


def results(doc):
    return sorted(o.Name for o in doc.Objects if core.is_result(o))


def names(doc):
    return sorted(o.Name for o in doc.Objects)


def assembly(name):
    """A and B penetrate (500 mm3), C is apart; the user has their own group named ClashResults."""
    doc = App.newDocument(name)
    doc.UndoMode = 1
    part(doc, "A", box(0, 0, 0), transparency=20)
    part(doc, "B", box(5, 0, 0), transparency=40)
    part(doc, "C", box(50, 0, 0))
    mine = doc.addObject("App::DocumentObjectGroup", "ClashResults")
    keep = part(doc, "Keep", box(80, 0, 0, 1, 1, 1))
    mine.addObject(keep)
    doc.recompute()
    App.setActiveDocument(doc.Name)
    doc.clearUndos()
    return doc


def transparency(doc, name):
    return doc.getObject(name).ViewObject.Transparency


def main():
    gui._tell = TOLD.append
    gui._ask = lambda text: ASKED.append(text) or ANSWER[0]

    here = os.path.realpath(os.path.join(_PKG_PARENT, "ClashCheck"))
    expect("the code under test is this checkout", os.path.realpath(os.path.dirname(gui.__file__)) == here, gui.__file__)

    # 1. a check is one undo step, and undo brings the document back as it was
    doc = assembly("gui_undo")
    before = names(doc)
    r = gui.run()
    expect("the check finds the one clash", r is not None and len(r.clashes) == 1, r and r.summary())
    expect("the check made a result group and one red solid", len(results(doc)) == 2, results(doc))
    expect("the checked parts are dimmed", (transparency(doc, "A"), transparency(doc, "B")) == (75, 75),
           (transparency(doc, "A"), transparency(doc, "B")))
    expect("the user's group named ClashResults and its part are untouched",
           doc.getObject("ClashResults") is not None and not core.is_result(doc.getObject("ClashResults"))
           and doc.getObject("Keep") is not None and doc.getObject("Keep") in doc.getObject("ClashResults").Group)
    expect("the check is one undo step", doc.UndoCount == 1, (doc.UndoCount, doc.UndoNames))
    doc.undo()
    expect("undo removes the results", names(doc) == before and not results(doc), names(doc))
    expect("undo restores the transparency", (transparency(doc, "A"), transparency(doc, "B")) == (20, 40),
           (transparency(doc, "A"), transparency(doc, "B")))

    # 2. Clear is one undo step, restores the parts and leaves the user's group alone
    gui.run()
    gui.clear()
    expect("Clear removes only the results", names(doc) == before, names(doc))
    expect("Clear restores the transparency", (transparency(doc, "A"), transparency(doc, "B")) == (20, 40),
           (transparency(doc, "A"), transparency(doc, "B")))
    undos = doc.UndoCount
    doc.undo()
    expect("Clear can be undone", len(results(doc)) == 2 and transparency(doc, "A") == 75, (undos, results(doc)))
    gui.clear()

    # 3. a second check replaces the first one's results; Clear then still restores the first values
    gui.run()
    gui.run()
    expect("a second check leaves one set of results", len(results(doc)) == 2, results(doc))
    gui.clear()
    expect("after two checks Clear restores the original transparency",
           (transparency(doc, "A"), transparency(doc, "B")) == (20, 40), (transparency(doc, "A"), transparency(doc, "B")))

    # 4. a cancelled check does not change the document, also not the earlier results
    gui.run()
    kept = (names(doc), transparency(doc, "A"), doc.UndoCount)
    real_progress = gui._Progress

    class Cancelling(real_progress):
        def __call__(self, done, total, text):
            raise core.Cancelled()

    gui._Progress = Cancelling
    r = gui.run()
    gui._Progress = real_progress
    expect("a cancelled check says it was cancelled", r is not None and r.cancelled, r and r.summary())
    expect("a cancelled check leaves the document as it was",
           (names(doc), transparency(doc, "A"), doc.UndoCount) == kept, ((names(doc), transparency(doc, "A")), kept))

    # 5. a check that fails part way leaves the document as it was (the undo step is aborted)
    real_make = core.make_result_objects

    def broken(*args, **kwargs):
        real_make(*args, **kwargs)
        raise RuntimeError("forced failure")

    core.make_result_objects = broken
    try:
        gui.run()
        raised = False
    except RuntimeError:
        raised = True
    core.make_result_objects = real_make
    expect("a failing check raises", raised)
    expect("a failing check is rolled back", (names(doc), transparency(doc, "A"), doc.UndoCount) == kept,
           ((names(doc), transparency(doc, "A"), doc.UndoCount), kept))

    # 6. the results table: double-clicking the row of a deleted clash solid does not raise
    panel = gui._PANEL[0] if gui._PANEL else None
    expect("the results panel is open", panel is not None)
    if panel is not None:
        expect("a row selects its clash solid", panel.show_row(0) is True)
        solid = [o for o in doc.Objects if core.is_result(o) and o.isDerivedFrom("Part::Feature")][0]
        doc.removeObject(solid.Name)
        expect("a row whose solid was deleted is ignored", panel.show_row(0) is False)
    gui.clear()

    # 7. save, reopen, Clear: the transparency comes back from the file (no state lost with the session)
    gui.run()
    path = os.path.join(tempfile.mkdtemp(), "clashcheck_reopen.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    App.setActiveDocument(doc.Name)
    expect("the dimmed transparency was saved", transparency(doc, "A") == 75, transparency(doc, "A"))
    gui.clear(doc)
    expect("Clear after reopening restores the transparency",
           (transparency(doc, "A"), transparency(doc, "B")) == (20, 40), (transparency(doc, "A"), transparency(doc, "B")))
    expect("Clear after reopening removes only the results", not results(doc) and doc.getObject("Keep") is not None,
           names(doc))
    App.closeDocument(doc.Name)

    # 8. a closed document's result is dropped; a new document with the same name does not inherit it
    doc = assembly("gui_reuse")
    gui.run()
    expect("the last result is kept for Export", gui.last_result(doc) is not None)
    App.closeDocument("gui_reuse")
    expect("closing the document drops its result", "gui_reuse" not in gui._LAST, list(gui._LAST))
    doc = assembly("gui_reuse")
    expect("a new document with the same name has no result", gui.last_result(doc) is None)
    expect("Export is not offered for it", gui._Export().IsActive() is False)

    # 9. export: UTF-8, and the CSV beside the report is not overwritten without asking
    a = doc.getObject("A")
    a.Label = "Gehäuse ✓"
    doc.recompute()
    gui.run()
    folder = tempfile.mkdtemp()
    md = os.path.join(folder, "report.md")
    csv_path = os.path.join(folder, "report.csv")
    with open(csv_path, "w", encoding="utf-8") as fh:
        fh.write("mine")
    real_dialog = gui.QtWidgets.QFileDialog.getSaveFileName
    gui.QtWidgets.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (md, ""))
    try:
        ANSWER[0] = False
        out = gui.export(doc)
        with open(csv_path, encoding="utf-8") as fh:
            untouched = fh.read() == "mine"
        expect("Export asks before replacing the CSV", len(ASKED) == 1 and out is None and untouched, ASKED)
        ANSWER[0] = True
        out = gui.export(doc)
        with open(md, encoding="utf-8") as fh:
            text = fh.read()
        expect("Export replaces it after a yes, in UTF-8", out == (md, csv_path) and "Gehäuse ✓" in text, out)
    finally:
        gui.QtWidgets.QFileDialog.getSaveFileName = real_dialog
    App.closeDocument(doc.Name)

    # 10. user feedback goes to a message box, not only the report view
    TOLD.clear()
    doc = App.newDocument("gui_empty")
    App.setActiveDocument(doc.Name)
    gui.run()
    gui.export(doc)
    expect("too few shapes and nothing to export are told", len(TOLD) == 2, TOLD)
    App.closeDocument(doc.Name)

    # 11. the workbench loads and registers its commands
    Gui.activateWorkbench("ClashCheckWorkbench")
    expect("the workbench registers its three commands", all(c in Gui.listCommands() for c in gui.COMMANDS),
           [c for c in gui.COMMANDS if c not in Gui.listCommands()])

    # 12. the commands: a command type, an icon found by name
    for cmd, kind in ((gui._Run(), "AlterDoc"), (gui._Clear(), "AlterDoc"), (gui._Export(), "ForEdit")):
        res = cmd.GetResources()
        expect(f"{type(cmd).__name__} has CmdType {kind}", kind in res.get("CmdType", ""), res.get("CmdType"))
        icon = Gui.getIcon(res["Pixmap"])
        expect(f"{type(cmd).__name__}'s icon is found on the icon path",
               not os.path.isabs(res["Pixmap"]) and icon is not None and not icon.isNull(), res["Pixmap"])


try:
    main()
except BaseException:
    crashed()

say(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + ', '.join(FAILS)}")
os._exit(0 if not FAILS else 1)
