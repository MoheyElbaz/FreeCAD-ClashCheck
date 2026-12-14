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
    from PySide import QtCore, QtWidgets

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


class OtherTool:
    """Another tool's task dialog (a sketch, a placement): Clash Check must never close or commit it."""

    def __init__(self):
        self.form = QtWidgets.QWidget()

    def reject(self):
        Gui.Control.closeDialog()
        return True


def answer_box(button):
    """Click ``button`` on the message box that is about to open (the real QMessageBox, under PySide2 or 6)."""
    def click():
        box = QtWidgets.QApplication.activeModalWidget()
        if isinstance(box, QtWidgets.QMessageBox):
            box.button(button).click()
        elif box is not None:
            box.close()
    QtCore.QTimer.singleShot(300, click)


def real_message_boxes():
    """The message box calls themselves, before they are replaced by stubs for the rest of the run."""
    answer_box(QtWidgets.QMessageBox.Ok)
    gui._tell("test message")
    answer_box(QtWidgets.QMessageBox.Yes)
    yes = gui._ask("test question")
    answer_box(QtWidgets.QMessageBox.No)
    no = gui._ask("test question")
    expect("the real message box and question work (yes, no)", yes is True and no is False, (yes, no))


def main():
    real_message_boxes()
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

    # 11a. another tool is editing: Check and Clear refuse, and never close or commit its edit
    doc = assembly("gui_busy")
    gui.run()
    Gui.Control.closeDialog()                     # our panel closed by something other than its Close button
    other = OtherTool()
    Gui.Control.showDialog(other)
    doc.openTransaction("Other tool's edit")
    doc.getObject("C").Placement = App.Placement(V(0, 50, 0), App.Rotation())
    TOLD.clear()
    kept = (names(doc), doc.UndoCount)
    r1 = gui.run()
    gui.clear()
    expect("Check and Clear refuse while another tool edits, and say so",
           r1 is None and len(TOLD) == 2 and (names(doc), doc.UndoCount) == kept, (TOLD, names(doc)))
    expect("the other tool's dialog is still open", Gui.Control.activeDialog() and not gui._PANEL)
    doc.abortTransaction()
    expect("the other tool's Cancel still undoes its edit", doc.getObject("C").Placement.Base == V(0, 0, 0),
           doc.getObject("C").Placement.Base)
    Gui.Control.closeDialog()
    gui.clear()

    # 11b. through the command, as from the toolbar: one undo step
    Gui.activateWorkbench("ClashCheckWorkbench")
    doc.clearUndos()
    Gui.Selection.clearSelection()
    Gui.runCommand("ClashCheck_Run")
    expect("the Check command is one undo step", doc.UndoCount == 1 and len(results(doc)) == 2,
           (doc.UndoNames, results(doc)))

    # 11c. Export follows undo and redo
    expect("Export has the result after a check", gui.last_result(doc) is not None)
    doc.undo()
    expect("after undoing the check Export has nothing", gui.last_result(doc) is None)
    doc.redo()
    expect("after redoing it Export has the result again", gui.last_result(doc) is not None)
    gui.clear()
    expect("after Clear Export has nothing", gui.last_result(doc) is None)
    doc.undo()
    expect("after undoing Clear Export has the result again", gui.last_result(doc) is not None)
    gui.clear()

    # 11d. the result group deleted by hand: Clear still restores the parts (this session remembers)
    TOLD.clear()
    gui.run()
    for name in results(doc):
        doc.removeObject(name)
    expect("the parts are still dimmed", transparency(doc, "A") == 75)
    gui.clear()
    expect("Clear restores the parts after the group was deleted by hand",
           (transparency(doc, "A"), transparency(doc, "B")) == (20, 40), (transparency(doc, "A"), transparency(doc, "B")))

    # 11d2. a check that fails after the group was deleted by hand still lets Clear restore the parts
    gui.run()
    for name in results(doc):
        doc.removeObject(name)
    real_make = core.make_result_objects

    def broken(*args, **kwargs):
        raise RuntimeError("forced failure")

    core.make_result_objects = broken
    try:
        gui.run()
    except RuntimeError:
        pass
    core.make_result_objects = real_make
    gui.clear()
    expect("after a failed check, Clear still restores the parts",
           (transparency(doc, "A"), transparency(doc, "B")) == (20, 40), (transparency(doc, "A"), transparency(doc, "B")))

    # 11e. a copy of a red solid that the user keeps is not deleted by the next Clear
    gui.run()
    solid = [o for o in doc.Objects if core.is_result(o) and o.isDerivedFrom("Part::Feature")][0]
    kept_copy = doc.copyObject(solid)
    gui.clear()
    expect("a kept copy of a red solid survives Clear", doc.getObject(kept_copy.Name) is not None and not
           core.result_groups(doc), names(doc))
    App.closeDocument(doc.Name)

    # 11f. a file saved by Clash Check 0.1 (no restore map): its results are removed, and the parts at 75 % are set
    # back to opaque only if the user says so (0.1 did not record which parts it dimmed)
    for answer in (False, True):
        doc = assembly(f"gui_legacy_{int(answer)}")
        old = doc.addObject("App::DocumentObjectGroup", "ClashResults001")
        core._mark_result(old)                       # 0.1 marked the group but kept no restore map
        doc.getObject("A").ViewObject.Transparency = 75
        doc.getObject("B").ViewObject.Transparency = 75
        ASKED.clear()
        ANSWER[0] = answer
        gui.clear()
        got = (transparency(doc, "A"), transparency(doc, "B"))
        expect(f"Clear removes 0.1 results and asks first ({'yes' if answer else 'no'})",
               not core.result_groups(doc) and len(ASKED) == 1 and got == ((0, 0) if answer else (75, 75)),
               (names(doc), ASKED, got))
        App.closeDocument(doc.Name)
    ANSWER[0] = False

    # 11g. Escape: whatever FreeCAD's progress indicator raises on cancel becomes a cancelled check
    for kind in (RuntimeError, App.Base.FreeCADAbort):
        class Bar:
            def start(self, *a):
                pass

            def next(self, *a, kind=kind):
                raise kind("abort")

            def stop(self):
                pass

        prog = gui._Progress()
        prog.bar = Bar()
        try:
            prog(0, 3, "A x B")
            got = None
        except core.Cancelled:
            got = "Cancelled"
        except BaseException as ex:
            got = type(ex).__name__
        expect(f"a {kind.__name__} from the progress bar cancels the check", got == "Cancelled", got)

    # 11h. an object in edit mode is another tool editing too, also when that tool opens no task dialog
    # (FreeCAD's own edit modes all open one; a scripted feature's need not)
    class EditsWithoutDialog:
        def __init__(self, vobj):
            vobj.Proxy = self

        def setEdit(self, vobj, mode=0):
            return True

        def unsetEdit(self, vobj, mode=0):
            return True

    doc = assembly("gui_edit")
    feature = doc.addObject("App::FeaturePython", "Scripted")
    EditsWithoutDialog(feature.ViewObject)
    TOLD.clear()
    gdoc = Gui.getDocument(doc.Name)
    gdoc.setEdit(feature, 0)
    situation = (gdoc.getInEdit() is not None, bool(Gui.Control.activeDialog()))
    r = gui.run()
    gdoc.resetEdit()
    expect("Check refuses while an object is in edit mode with no task dialog", situation == (True, False) and
           r is None and len(TOLD) == 1 and not results(doc), (situation, TOLD, results(doc)))
    App.closeDocument(doc.Name)

    # 11i. translations: every language file has every current string, its .qm matches it, and FreeCAD uses it
    import glob
    import xml.etree.ElementTree as ET
    folder = os.path.join(_PKG_PARENT, "ClashCheck", "resources", "translations")

    def messages(path):
        root = ET.parse(path).getroot()
        return {(c.find("name").text, m.find("source").text): m.find("translation")
                for c in root.iter("context") for m in c.iter("message")}

    template = set(messages(os.path.join(folder, "ClashCheck.ts")))
    languages = sorted(glob.glob(os.path.join(folder, "ClashCheck_*.ts")))
    expect("there is at least one translation", bool(languages), languages)
    for ts in languages:
        lang = os.path.basename(ts)[len("ClashCheck_"):-len(".ts")]
        msgs = messages(ts)
        done = {k for k, tr in msgs.items() if tr.text and tr.get("type") not in ("unfinished", "obsolete", "vanished")}
        expect(f"{lang}: every current string is translated", template <= done, sorted(template - done)[:5])
        qt = QtCore.QTranslator()
        loaded = qt.load(ts[:-3] + ".qm")
        wrong = [k for k in template if k in msgs and qt.translate(k[0], k[1]) != msgs[k].text]
        expect(f"{lang}: the .qm file matches the .ts file (run lrelease)", loaded and not wrong, wrong[:3])

    if hasattr(Gui, "setLocale"):
        before = App.Qt.translate("ClashCheck_Run", "Check clashes")
        Gui.setLocale("ar")
        arabic = App.Qt.translate("ClashCheck_Run", "Check clashes")
        Gui.setLocale("en")
        expect("FreeCAD shows the Arabic text when the language is Arabic",
               before == "Check clashes" and arabic == "افحص التداخل", (before, arabic))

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
