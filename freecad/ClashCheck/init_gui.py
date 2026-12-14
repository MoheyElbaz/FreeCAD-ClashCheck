# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""
GUI entry point, imported by FreeCAD at GUI startup: registers the Clash Check workbench.

The commands, Qt and the geometry code load only when the workbench is first opened (Initialize).
"""

import os

import FreeCAD as App
import FreeCADGui as Gui

translate = App.Qt.translate
QT_TRANSLATE_NOOP = App.Qt.QT_TRANSLATE_NOOP

RESOURCES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources")
ICON = os.path.join(RESOURCES, "icons", "ClashCheck.svg")

Gui.addIconPath(os.path.join(RESOURCES, "icons"))
Gui.addLanguagePath(os.path.join(RESOURCES, "translations"))
Gui.updateLocale()


class ClashCheckWorkbench(Gui.Workbench):
    MenuText = translate("Workbench", "Clash Check")
    ToolTip = translate("Workbench", "Solid interference check: a clash is solid penetration volume, face contact is a "
                                     "valid fit")
    Icon = ICON

    def Initialize(self):
        from . import gui

        gui.register()
        self.appendToolbar(QT_TRANSLATE_NOOP("Workbench", "Clash Check"), gui.COMMANDS)
        self.appendMenu(QT_TRANSLATE_NOOP("Workbench", "Clash Check"), gui.COMMANDS)

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(ClashCheckWorkbench())
