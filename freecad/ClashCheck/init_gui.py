# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""
GUI entry point, imported by FreeCAD at GUI startup: registers the Clash Check workbench.

The commands, Qt and the geometry code load only when the workbench is first opened (Initialize).
"""

import os

import FreeCADGui as Gui

ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "icons", "ClashCheck.svg")


class ClashCheckWorkbench(Gui.Workbench):
    MenuText = "Clash Check"
    ToolTip = "Solid interference check: a clash is solid penetration volume, face contact is a valid fit"
    Icon = ICON

    def Initialize(self):
        from . import gui

        gui.register()
        self.appendToolbar("Clash Check", gui.COMMANDS)
        self.appendMenu("Clash Check", gui.COMMANDS)

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(ClashCheckWorkbench())
