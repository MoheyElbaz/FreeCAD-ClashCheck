# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""Clash Check GUI: commands, progress, red result solids and a results table."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import core

ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "icons")
RED = (1.0, 0.0, 0.0)
_LAST = {}          # doc name -> (result, objects made, {object name: previous transparency})
_PANEL = []        # the results panel while it is open


def _icon(name):
    return os.path.join(ICON_DIR, name)


def _progress_dialog(total_text="Checking clashes..."):
    dlg = QtGui.QProgressDialog(total_text, "Cancel", 0, 100, Gui.getMainWindow())
    dlg.setWindowModality(QtCore.Qt.WindowModal)
    dlg.setMinimumDuration(0)
    return dlg


class ResultsPanel:
    """Task panel: one row per clash; double-click a row to select and fit that clash solid."""

    def __init__(self, doc, result, made):
        self.doc, self.result, self.made = doc, result, made
        self.form = QtGui.QWidget()
        self.form.setWindowTitle("Clash Check results")
        lay = QtGui.QVBoxLayout(self.form)
        head = QtGui.QLabel(result.summary())
        head.setWordWrap(True)
        if not result.ok:
            head.setStyleSheet("color: #b00000; font-weight: bold;")
        lay.addWidget(head)
        self.table = QtGui.QTableWidget(len(result.clashes) + len(result.errors), 4)
        self.table.setHorizontalHeaderLabels(["A", "B", "volume mm3", "centre (x, y, z)"])
        r = 0
        for a, b, m in result.errors:
            for col, txt in enumerate([a, b, "ERROR", m]):
                it = QtGui.QTableWidgetItem(txt)
                it.setForeground(QtGui.QBrush(QtGui.QColor("#b00000")))
                self.table.setItem(r, col, it)
            r += 1
        self._rows = {}
        for k, c in enumerate(result.clashes):
            cx, cy, cz = c.centre
            for col, txt in enumerate([c.piece_a, c.piece_b, f"{c.volume:.4f}", f"({cx:.2f}, {cy:.2f}, {cz:.2f})"]):
                self.table.setItem(r, col, QtGui.QTableWidgetItem(txt))
            self._rows[r] = made[k] if k < len(made) else None
            r += 1
        self.table.resizeColumnsToContents()
        self.table.cellDoubleClicked.connect(self.show_row)
        lay.addWidget(self.table)

    def show_row(self, row, _col):
        obj = self._rows.get(row)
        if obj is None:
            return
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(obj)
        Gui.SendMsgToActiveView("ViewSelection")

    def accept(self):
        return self.reject()

    def reject(self):
        _PANEL.clear()
        Gui.Control.closeDialog()
        return True

    def getStandardButtons(self):
        return int(QtGui.QDialogButtonBox.Close)


def run(objects=None, tolerance=core.DEFAULT_TOLERANCE, dim_others=True):
    doc = App.ActiveDocument
    if doc is None:
        App.Console.PrintWarning("Clash Check: no active document\n")
        return None
    items = core.collect(objects=objects, doc=doc)
    if len(items) < 2:
        # a document saved without its GUI state (e.g. by a headless script) opens with its objects hidden:
        # check every shape object rather than nothing, and say so
        items = core.collect(objects=objects, doc=doc, visible_only=False)
        if len(items) >= 2:
            App.Console.PrintWarning("Clash Check: fewer than two visible shapes; checking all shape objects\n")
    if len(items) < 2:
        App.Console.PrintWarning("Clash Check: fewer than two shape objects to check\n")
        return None
    dlg = _progress_dialog()

    def progress(done, total, text):
        dlg.setMaximum(max(total, 1))
        dlg.setValue(done)
        dlg.setLabelText(f"Checking {text}")
        QtGui.QApplication.processEvents()
        if dlg.wasCanceled():
            raise core.Cancelled()

    result = core.check(items, tolerance=tolerance, progress=progress)
    dlg.close()
    clear(doc)
    grp, made = core.make_result_objects(doc, result)
    previous = {}
    for o in made:
        vo = o.ViewObject
        vo.ShapeColor = RED
        vo.LineColor = RED
        vo.Transparency = 0
    if dim_others and made:
        for it in items:
            o = it.source
            if o is not None and hasattr(o, "ViewObject") and o.ViewObject is not None:
                try:
                    previous[o.Name] = o.ViewObject.Transparency
                    o.ViewObject.Transparency = 75
                except Exception:
                    pass
    _LAST[doc.Name] = (result, made, previous)
    App.Console.PrintMessage(f"Clash Check: {result.summary()}\n")
    for a, b, m in result.errors:
        App.Console.PrintError(f"Clash Check ERROR (not tested): {a} x {b}: {m}\n")
    _show_panel(ResultsPanel(doc, result, made))
    return result


def _show_panel(panel):
    """A new run replaces this add-on's own open results panel; another tool's open task dialog (a sketch, a
    placement) is never closed for it: the results then stay in the report view and the ClashResults group."""
    if Gui.Control.activeDialog():
        if not _PANEL:
            App.Console.PrintWarning("Clash Check: another task dialog is open; results are in the ClashResults group\n")
            return
        _PANEL.clear()
        Gui.Control.closeDialog()
    Gui.Control.showDialog(panel)
    _PANEL.append(panel)


def clear(doc=None):
    doc = doc or App.ActiveDocument
    if doc is None:
        return
    last = _LAST.pop(doc.Name, None)
    if last:
        for name, tr in last[2].items():
            o = doc.getObject(name)
            if o is not None and o.ViewObject is not None:
                o.ViewObject.Transparency = tr
    grp = doc.getObject("ClashResults")
    if grp is not None:
        for o in list(grp.Group):
            doc.removeObject(o.Name)
        doc.removeObject(grp.Name)
        doc.recompute()


def export(doc=None):
    doc = doc or App.ActiveDocument
    last = _LAST.get(doc.Name) if doc else None
    if not last:
        App.Console.PrintWarning("Clash Check: run a check first\n")
        return
    path, _ = QtGui.QFileDialog.getSaveFileName(Gui.getMainWindow(), "Export clash report", "clash-report.md",
                                                "Markdown (*.md)")
    if not path:
        return
    with open(path, "w") as fh:
        fh.write(core.report_markdown(last[0]))
    with open(os.path.splitext(path)[0] + ".csv", "w") as fh:
        fh.write(core.report_csv(last[0]))
    App.Console.PrintMessage(f"Clash Check: report written to {path} (+ .csv)\n")


class _Run:
    def GetResources(self):
        return {"Pixmap": _icon("ClashCheck.svg"), "MenuText": "Check clashes",
                "ToolTip": "Solid penetration (volume > 1e-4 mm3) between the selected objects, or every visible shape "
                           "of the document. Face contact is not a clash."}

    def Activated(self):
        sel = Gui.Selection.getSelection()
        run(objects=sel if len(sel) >= 2 else None)

    def IsActive(self):
        return App.ActiveDocument is not None


class _Clear:
    def GetResources(self):
        return {"Pixmap": _icon("ClashCheckClear.svg"), "MenuText": "Clear clash results",
                "ToolTip": "Remove the red clash solids and restore the parts' transparency"}

    def Activated(self):
        clear()

    def IsActive(self):
        return App.ActiveDocument is not None


class _Export:
    def GetResources(self):
        return {"Pixmap": _icon("ClashCheckExport.svg"), "MenuText": "Export clash report",
                "ToolTip": "Write the last result as markdown and CSV"}

    def Activated(self):
        export()

    def IsActive(self):
        return App.ActiveDocument is not None and App.ActiveDocument.Name in _LAST


COMMANDS = ["ClashCheck_Run", "ClashCheck_Clear", "ClashCheck_Export"]


def register():
    Gui.addCommand("ClashCheck_Run", _Run())
    Gui.addCommand("ClashCheck_Clear", _Clear())
    Gui.addCommand("ClashCheck_Export", _Export())
