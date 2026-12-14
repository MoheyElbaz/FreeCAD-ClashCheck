# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""Clash Check GUI: commands, progress, red result solids and a results table.

Every change to the document (Check, Clear) is one undo step. What Clear restores is kept in the document, on the
result group, so it still works after the file is saved and reopened. Check and Clear never run while another tool
is editing (another tool's task dialog is open, or an object is in edit mode): they would commit that tool's edit.
"""

import os
import uuid

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtGui, QtWidgets

from . import core

translate = App.Qt.translate
QT_TRANSLATE_NOOP = App.Qt.QT_TRANSLATE_NOOP

RED = (1.0, 0.0, 0.0)
DIM = 75                # transparency of the checked parts while results are shown
_LAST = {}              # doc name -> (doc, {run id: result}): this session's results of each open document, for Export
_DIMMED = {}            # doc name -> {object name: transparency before it was dimmed}: kept in case the user deletes
                        # the result group (and its restore map) by hand
_PANEL = []             # the results panel while it is open
_KEEP_RUNS = 10


def _status(text):
    mw = Gui.getMainWindow()
    if mw is not None:
        mw.statusBar().showMessage(text, 10000)


def _tell(text):
    """A message the user has to see: the report view, and a message box (not only the report view)."""
    App.Console.PrintWarning(f"Clash Check: {text}\n")
    QtWidgets.QMessageBox.information(Gui.getMainWindow(), translate("ClashCheck", "Clash Check"), text)


def _ask(text):
    answer = QtWidgets.QMessageBox.question(Gui.getMainWindow(), translate("ClashCheck", "Clash Check"), text,
                                            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                                            QtWidgets.QMessageBox.No)
    return answer == QtWidgets.QMessageBox.Yes


def last_result(doc):
    """The result shown by the document's current result group, if this session made it. Follows undo and redo:
    the group that is in the document decides, not the last command that ran."""
    if doc is None:
        return None
    entry = _LAST.get(doc.Name)
    if not entry or entry[0] is not doc:
        return None
    groups = core.result_groups(doc, core.GROUP_NAME)
    return entry[1].get(core.run_id(groups[-1])) if groups else None


def _remember(doc, run, result):
    entry = _LAST.get(doc.Name)
    runs = entry[1] if entry and entry[0] is doc else {}
    runs[run] = result
    while len(runs) > _KEEP_RUNS:
        runs.pop(next(iter(runs)))
    _LAST[doc.Name] = (doc, runs)


def _summary(result):
    s = result.stats
    text = translate("ClashCheck", "{} clash piece(s), {} error(s)").format(len(result.clashes), len(result.errors))
    if result.cancelled:
        text += translate("ClashCheck", " (CANCELLED: incomplete)")
    return text + translate("ClashCheck", "; {} items, {} pieces, {} booleans, {:.1f} s; tolerance {} mm3").format(
        s["items"], s["pieces"], s["booleans"], s["seconds"], result.tolerance)


class _DocumentWatch:
    """Drops a closed document's results, so a new document that reuses the name never sees them."""

    def slotDeletedDocument(self, doc):
        _LAST.pop(doc.Name, None)
        _DIMMED.pop(doc.Name, None)


_WATCH = _DocumentWatch()
App.addDocumentObserver(_WATCH)


class _Progress:
    """FreeCAD's own progress indicator. Escape cancels the check (FreeCAD asks first)."""

    def __init__(self):
        self.bar = App.Base.ProgressIndicator()
        self.started = False

    def __call__(self, done, total, text):
        if not self.started:
            self.bar.start(translate("ClashCheck", "Checking clashes..."), max(total, 1))
            self.started = True
        if done >= total:
            return
        try:
            self.bar.next(True)
        except (Exception, App.Base.FreeCADAbort) as ex:    # the user cancelled (FreeCADAbort is a BaseException)
            raise core.Cancelled() from ex

    def stop(self):
        if self.started:
            self.bar.stop()
            self.started = False


class ResultsPanel:
    """Task panel: one row per clash; double-click a row to select and fit that clash solid."""

    def __init__(self, doc, result, made):
        self.doc = doc
        self.closed = False
        self.form = QtWidgets.QWidget()
        self.form.destroyed.connect(self._destroyed)
        self.form.setWindowTitle(translate("ClashCheck", "Clash Check results"))
        lay = QtWidgets.QVBoxLayout(self.form)
        head = QtWidgets.QLabel(_summary(result))
        head.setWordWrap(True)
        if not result.ok:
            head.setStyleSheet("color: #b00000; font-weight: bold;")
        lay.addWidget(head)
        self.table = QtWidgets.QTableWidget(len(result.clashes) + len(result.errors), 4)
        self.table.setHorizontalHeaderLabels([translate("ClashCheck", "A"), translate("ClashCheck", "B"),
                                              translate("ClashCheck", "volume mm3"),
                                              translate("ClashCheck", "centre (x, y, z)")])
        r = 0
        for a, b, m in result.errors:
            for col, txt in enumerate([a, b, translate("ClashCheck", "ERROR"), m]):
                it = QtWidgets.QTableWidgetItem(txt)
                it.setForeground(QtGui.QBrush(QtGui.QColor("#b00000")))
                self.table.setItem(r, col, it)
            r += 1
        self._rows = {}                 # row -> name of the clash solid (never the object: it may be deleted)
        for k, c in enumerate(result.clashes):
            cx, cy, cz = c.centre
            for col, txt in enumerate([c.piece_a, c.piece_b, f"{c.volume:.4f}", f"({cx:.2f}, {cy:.2f}, {cz:.2f})"]):
                self.table.setItem(r, col, QtWidgets.QTableWidgetItem(txt))
            self._rows[r] = made[k].Name if k < len(made) else None
            r += 1
        self.table.resizeColumnsToContents()
        self.table.cellDoubleClicked.connect(self.show_row)
        lay.addWidget(self.table)

    def _destroyed(self, *_args):
        self.closed = True

    def show_row(self, row, _col=0):
        name = self._rows.get(row)
        obj = None
        try:
            obj = self.doc.getObject(name) if name else None
        except Exception:               # the document was closed
            obj = None
        if obj is None:
            _status(translate("ClashCheck", "That clash solid is no longer in the document"))
            return False
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(obj)
        Gui.SendMsgToActiveView("ViewSelection")
        return True

    def accept(self):
        return self.reject()

    def reject(self):
        _PANEL.clear()
        Gui.Control.closeDialog()
        return True

    def getStandardButtons(self):
        close = QtWidgets.QDialogButtonBox.Close
        try:
            return int(close)                       # PySide2
        except TypeError:
            return close.value                      # PySide6: enums are not ints


def _transparency(obj):
    vo = getattr(obj, "ViewObject", None)
    return None if vo is None or not hasattr(vo, "Transparency") else vo.Transparency


def _restore(doc, restore, only_dimmed=False):
    for name, value in restore.items():
        o = doc.getObject(name)
        if o is None or core.is_result(o) or _transparency(o) is None:
            continue
        if only_dimmed and _transparency(o) != DIM:
            continue                    # changed since: not ours to set back
        o.ViewObject.Transparency = value


def _ask_legacy(doc):
    """A file saved by Clash Check 0.1 kept no record of the parts it dimmed. Ask before setting the parts at its
    transparency back to opaque: one may be at 75 % on purpose."""
    if not any(core.is_legacy(g) for g in core.result_groups(doc)):
        return False
    return _ask(translate("ClashCheck", "This file has results from Clash Check 0.1, which did not record the parts' "
                                        "transparency. Set the parts at 75 % transparency back to opaque?"))


def _take_results(doc, reset_legacy=False):
    """Remove every result set and give the parts back their transparency: what each result group kept; for parts
    whose group the user deleted, what this session remembers; for a file saved by Clash Check 0.1 (which kept
    nothing), opaque, if the user said so (``reset_legacy``), and only for shape objects a check would test."""
    remembered = _DIMMED.pop(doc.Name, {})
    kept = core.remove_result_objects(doc)
    _restore(doc, kept)
    _restore(doc, {k: v for k, v in remembered.items() if k not in kept}, only_dimmed=True)
    if reset_legacy:
        parts = {it.source.Name for it in core.collect(doc=doc, visible_only=False) if it.source is not None}
        _restore(doc, {n: 0 for n in parts if n not in kept and n not in remembered}, only_dimmed=True)
        App.Console.PrintMessage("Clash Check: results from Clash Check 0.1 removed; dimmed parts set back to opaque\n")


def _dimmed_now(doc):
    return any(_transparency(o) == DIM for o in (doc.getObject(n) for n in _DIMMED.get(doc.Name, {})) if o is not None)


def _our_panel_open():
    """True while this add-on's results panel is the open task dialog. A panel closed some other way than its own
    Close button (e.g. by another tool) is forgotten here, so it is never mistaken for an open one."""
    if not _PANEL:
        return False
    panel = _PANEL[0]
    if not panel.closed and Gui.Control.activeDialog():
        try:
            content = Gui.Control.activeTaskDialog().getDialogContent()
        except Exception:               # a FreeCAD without it: the panel's destroyed signal decides
            return True
        if any(w is panel.form or w.isAncestorOf(panel.form) for w in content):   # FreeCAD wraps the form
            return True
    _PANEL.clear()
    return False


def _busy(doc):
    """Another tool is editing: its task dialog is open, or an object is in edit mode. Our undo step would commit
    that tool's open transaction, and its Cancel could no longer undo its edit."""
    if Gui.Control.activeDialog() and not _our_panel_open():
        return True
    gdoc = Gui.getDocument(doc.Name) if doc is not None else None
    return gdoc is not None and gdoc.getInEdit() is not None


def _undo_step(doc, name, change):
    """Run ``change()`` as one undo step named ``name``; on an error the document, and what this session remembers
    about it, are left as they were."""
    remembered = _DIMMED.get(doc.Name)
    doc.openTransaction(name)
    try:
        out = change()
    except Exception:
        doc.abortTransaction()
        if remembered is None:
            _DIMMED.pop(doc.Name, None)
        else:
            _DIMMED[doc.Name] = remembered
        raise
    doc.commitTransaction()
    return out


def run(objects=None, tolerance=core.DEFAULT_TOLERANCE, dim_others=True):
    doc = App.ActiveDocument
    if doc is None:
        _tell(translate("ClashCheck", "There is no active document."))
        return None
    if _busy(doc):
        _tell(translate("ClashCheck", "Another tool is editing the document. Finish or cancel it, then check again."))
        return None
    items = core.collect(objects=objects, doc=doc)
    if len(items) < 2:
        # a document saved without its GUI state (e.g. by a headless script) opens with its objects hidden:
        # check every shape object rather than nothing, and say so
        items = core.collect(objects=objects, doc=doc, visible_only=False)
        if len(items) >= 2:
            App.Console.PrintWarning("Clash Check: fewer than two visible shapes; checking all shape objects\n")
            _status(translate("ClashCheck", "Fewer than two visible shapes: checking all shape objects"))
    if len(items) < 2:
        _tell(translate("ClashCheck", "Select two or more shape objects, or open a document that has them."))
        return None
    progress = _Progress()
    try:
        result = core.check(items, tolerance=tolerance, progress=progress)
    finally:
        progress.stop()
    if result.cancelled:
        # a cancelled check leaves the document as it was: the earlier results and the parts stay untouched
        App.Console.PrintMessage("Clash Check: cancelled; the document was not changed\n")
        _status(translate("ClashCheck", "Clash check cancelled; the document was not changed"))
        return result

    run_id = uuid.uuid4().hex
    reset_legacy = _ask_legacy(doc)

    def change():
        _take_results(doc, reset_legacy)
        dimmed = [it.source for it in items if it.source is not None and _transparency(it.source) is not None]
        before = {o.Name: _transparency(o) for o in dimmed} if dim_others and result.clashes else {}
        grp, made = core.make_result_objects(doc, result, restore=before, run=run_id)
        grp.Label = translate("ClashCheck", "Clash results ({} clash, {} error)").format(len(result.clashes),
                                                                                       len(result.errors))
        for k, (o, c) in enumerate(zip(made, result.clashes), 1):
            o.Label = translate("ClashCheck", "Clash {}: {} x {} {:.3f} mm3").format(k, c.piece_a, c.piece_b, c.volume)
            vo = o.ViewObject
            if vo is not None:
                vo.ShapeColor = RED
                vo.LineColor = RED
                vo.Transparency = 0
        if before:
            _DIMMED[doc.Name] = dict(before)
        for name in before:
            o = doc.getObject(name)
            try:
                o.ViewObject.Transparency = DIM
            except Exception as ex:
                App.Console.PrintWarning(f"Clash Check: could not dim {o.Label}: {ex}\n")
        return grp, made

    grp, made = _undo_step(doc, translate("ClashCheck", "Check clashes"), change)
    _remember(doc, run_id, result)
    App.Console.PrintMessage(f"Clash Check: {result.summary()}\n")
    for a, b, m in result.errors:
        App.Console.PrintError(f"Clash Check ERROR (not tested): {a} x {b}: {m}\n")
    _status(_summary(result))
    _show_panel(ResultsPanel(doc, result, made))
    return result


def _show_panel(panel):
    """A new run replaces this add-on's own open results panel; another tool's open task dialog (a sketch, a
    placement) is never closed for it: the results then stay in the report view and the result group."""
    if Gui.Control.activeDialog():
        if not _our_panel_open():
            _status(translate("ClashCheck", "Another task dialog is open; the results are in the Clash results group"))
            return
        _PANEL.clear()
        Gui.Control.closeDialog()
    Gui.Control.showDialog(panel)
    _PANEL.append(panel)


def clear(doc=None):
    doc = doc or App.ActiveDocument
    if doc is None:
        return
    if not core.result_groups(doc) and not _dimmed_now(doc):
        _status(translate("ClashCheck", "There are no clash results to clear"))
        return
    if _busy(doc):
        _tell(translate("ClashCheck", "Another tool is editing the document. Finish or cancel it, then clear again."))
        return

    reset_legacy = _ask_legacy(doc)

    def change():
        _take_results(doc, reset_legacy)
        doc.recompute()

    _undo_step(doc, translate("ClashCheck", "Clear clash results"), change)
    if _our_panel_open():
        _PANEL.clear()
        Gui.Control.closeDialog()
    _status(translate("ClashCheck", "Clash results cleared"))


def export(doc=None):
    doc = doc or App.ActiveDocument
    result = last_result(doc)
    if result is None:
        _tell(translate("ClashCheck", "Run a clash check first."))
        return None
    path, _ = QtWidgets.QFileDialog.getSaveFileName(Gui.getMainWindow(), translate("ClashCheck", "Export clash report"),
                                                    "clash-report.md", translate("ClashCheck", "Markdown (*.md)"))
    if not path:
        return None
    csv_path = os.path.splitext(path)[0] + ".csv"
    # the file dialog asked about the .md file; the .csv beside it would be overwritten without a word
    if os.path.exists(csv_path) and not _ask(translate("ClashCheck", "{} already exists. Replace it?").format(csv_path)):
        return None
    try:
        core.write_reports(result, path, csv_path)
    except OSError as ex:
        _tell(translate("ClashCheck", "The report could not be written: {}").format(ex))
        return None
    App.Console.PrintMessage(f"Clash Check: report written to {path} and {csv_path}\n")
    _status(translate("ClashCheck", "Report written to {}").format(path))
    return path, csv_path


class _Run:
    def GetResources(self):
        return {"Pixmap": "ClashCheck.svg",
                "MenuText": QT_TRANSLATE_NOOP("ClashCheck_Run", "Check clashes"),
                "ToolTip": QT_TRANSLATE_NOOP("ClashCheck_Run",
                                             "Solid penetration (volume > 1e-4 mm3) between the selected objects, or "
                                             "every visible shape of the document. Face contact is not a clash."),
                "CmdType": "AlterDoc|ForEdit"}

    def Activated(self):
        sel = Gui.Selection.getSelection()
        run(objects=sel if len(sel) >= 2 else None)

    def IsActive(self):
        return App.ActiveDocument is not None


class _Clear:
    def GetResources(self):
        return {"Pixmap": "ClashCheckClear.svg",
                "MenuText": QT_TRANSLATE_NOOP("ClashCheck_Clear", "Clear clash results"),
                "ToolTip": QT_TRANSLATE_NOOP("ClashCheck_Clear",
                                             "Remove the red clash solids and restore the parts' transparency"),
                "CmdType": "AlterDoc|ForEdit"}

    def Activated(self):
        clear()

    def IsActive(self):
        return App.ActiveDocument is not None


class _Export:
    def GetResources(self):
        return {"Pixmap": "ClashCheckExport.svg",
                "MenuText": QT_TRANSLATE_NOOP("ClashCheck_Export", "Export clash report"),
                "ToolTip": QT_TRANSLATE_NOOP("ClashCheck_Export", "Write the last result as Markdown and CSV"),
                "CmdType": "ForEdit"}

    def Activated(self):
        export()

    def IsActive(self):
        return last_result(App.ActiveDocument) is not None


COMMANDS = ["ClashCheck_Run", "ClashCheck_Clear", "ClashCheck_Export"]


def register():
    Gui.addCommand("ClashCheck_Run", _Run())
    Gui.addCommand("ClashCheck_Clear", _Clear())
    Gui.addCommand("ClashCheck_Export", _Export())
