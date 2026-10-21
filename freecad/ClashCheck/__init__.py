# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""
Clash Check: solid interference checking for FreeCAD (see core.py for the rule).

FreeCAD imports this package at every startup, also without the GUI: keep it free of imports and work.
The headless API is ``from freecad.ClashCheck import core``.
"""

__version__ = "0.1.0"
