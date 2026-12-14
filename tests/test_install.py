# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""
Install test: with Clash Check copied into FreeCAD's user Mod folder (as the Addon Manager installs it), FreeCAD
loads it at startup from there, lists the workbench, and the workbench registers its commands. Run in the GUI:
    FreeCAD tests/test_install.py          (Linux without a display: xvfb-run -a FreeCAD tests/test_install.py)
Exit code 0 = all passed, 1 = a test failed, 2 = the run crashed before it finished.
"""
import os
import sys
import traceback


def say(text):
    os.write(1, (text + "\n").encode("utf-8"))


FAILS = []


def expect(name, cond, detail=""):
    say(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        FAILS.append(name)


try:
    import FreeCAD as App
    import FreeCADGui as Gui

    mod_dir = os.path.realpath(os.path.join(App.getUserAppDataDir(), "Mod", "ClashCheck"))
    pkg = sys.modules.get("freecad.ClashCheck")
    where = os.path.realpath(os.path.dirname(pkg.__file__)) if pkg else None
    expect("FreeCAD imported Clash Check at startup from the Mod folder",
           where is not None and where.startswith(mod_dir + os.sep), (where, mod_dir))
    expect("the workbench is listed", "ClashCheckWorkbench" in Gui.listWorkbenches(), sorted(Gui.listWorkbenches()))
    Gui.activateWorkbench("ClashCheckWorkbench")
    cmds = [c for c in Gui.listCommands() if c.startswith("ClashCheck_")]
    expect("the workbench registers its commands", sorted(cmds) == ["ClashCheck_Clear", "ClashCheck_Export",
                                                                    "ClashCheck_Run"], cmds)
    expect("the version FreeCAD loaded is this checkout's", pkg is not None and pkg.__version__ == App.Metadata(
        os.path.join(mod_dir, "package.xml")).Version, getattr(pkg, "__version__", None))
except BaseException:
    say(traceback.format_exc())
    say("CRASHED: a test raised before the run finished")
    os._exit(2)

say(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + ', '.join(FAILS)}")
os._exit(0 if not FAILS else 1)
