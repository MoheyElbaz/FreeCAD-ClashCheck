import os as _os
import sys as _sys

try:
    _addon_dir = _os.path.dirname(_os.path.abspath(__file__))
except NameError:
    import inspect as _inspect
    _addon_dir = _os.path.dirname(_os.path.abspath(_inspect.getfile(_inspect.currentframe())))
if _addon_dir not in _sys.path:
    _sys.path.insert(0, _addon_dir)


class ClashCheckWorkbench(Workbench):
    # no module-level names in the class body: FreeCAD runs InitGui.py inside a function, and a class body there
    # cannot see this file's top-level names (the workbench then silently fails to register at startup)
    MenuText = "Clash Check"
    ToolTip = "Solid interference check: a clash is solid penetration volume, face contact is a valid fit"

    def Initialize(self):
        from clashcheck import gui
        gui.register()
        self.appendToolbar("Clash Check", gui.COMMANDS)
        self.appendMenu("Clash Check", gui.COMMANDS)

    def Activated(self):
        pass

    def Deactivated(self):
        pass

    def GetClassName(self):
        return "Gui::PythonWorkbench"


ClashCheckWorkbench.Icon = _os.path.join(_addon_dir, "resources", "ClashCheck.svg")
Gui.addWorkbench(ClashCheckWorkbench())
