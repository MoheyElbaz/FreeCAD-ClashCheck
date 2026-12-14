# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Mohey Elbaz

"""
Clash Check core: solid interference between FreeCAD shapes (headless, no GUI imports).

The rule
--------
A clash is SOLID penetration: the solids of ``a.common(b)`` whose volume is above a numerical tolerance
(default 1e-4 mm3). Nominal face-to-face contact (coincident faces, distance 0) gives a zero-volume interface of
faces / edges / points: it is a valid fit and is never reported. Models stay at their true engineering dimensions;
nothing is moved apart to satisfy the check.

- Nothing is excused: there is no "expected" list and no whitelist. A designed penetration (a press fit, a supplier
  model that draws a spring uncompressed) is reported like any other; whoever reads the report judges it.
- Every penetration piece is its own record, with its own volume and box. Pieces are never merged per pair.
- A boolean that fails (an exception, or a null result) is an ERROR, and the result is not ok. It is never a pass.

Use
---
    from freecad.ClashCheck import core as cc
    items = cc.collect(doc=App.ActiveDocument)            # or cc.collect(objects=[...]) or cc.items_from_shapes(...)
    result = cc.check(items)                               # tolerance=1e-4 mm3
    print(cc.report_markdown(result))
    result.ok                                              # True only with no clash and no error
"""

import csv
import io
import os
import time

import FreeCAD as App
import Part

DEFAULT_TOLERANCE = 1e-4        # mm3: solid penetration below this is boolean noise
RESULT_MARK = "ClashCheckResult"    # property on every object make_result_objects adds
RESTORE = "ClashCheckRestore"       # property on the result group: {object name: transparency before the run}
RUN = "ClashCheckRun"               # property on the result group: an id for the run that made it
SET = "ClashCheckSet"               # property on the result group: the group name it was made with
GROUP_NAME = "ClashResults"


class Cancelled(Exception):
    """Raised by a progress callback to stop a check; the partial result is returned with cancelled=True."""


class Item:
    """One object under test: a label, its shape in the global frame, and its pieces (label, shape)."""

    def __init__(self, label, shape, pieces, source=None, name=None):
        self.label = label              # unique among the items collect returns
        self.name = name or label       # the label it was given (several items may share it)
        self.shape = shape
        self.pieces = pieces
        self.source = source            # the document object, when there is one

    def __repr__(self):
        return f"Item({self.label!r}, {len(self.pieces)} piece(s))"


class Clash:
    """One solid penetration piece between two items."""

    def __init__(self, a, b, piece_a, piece_b, volume, box, shape):
        self.a, self.b = a, b
        self.piece_a, self.piece_b = piece_a, piece_b
        self.volume = volume
        self.box = box                  # (xmin, xmax, ymin, ymax, zmin, zmax)
        self.shape = shape              # the penetration solid itself

    @property
    def centre(self):
        b = self.box
        return ((b[0] + b[1]) / 2.0, (b[2] + b[3]) / 2.0, (b[4] + b[5]) / 2.0)

    def __repr__(self):
        return f"Clash({self.piece_a} x {self.piece_b}, {self.volume:.4f} mm3)"


class Result:
    def __init__(self, tolerance):
        self.tolerance = tolerance
        self.clashes = []
        self.errors = []                # (piece_a, piece_b, message)
        self.no_solid = []              # piece labels that have no solid (cannot penetrate as a volume)
        self.cancelled = False
        self.stats = {"items": 0, "pieces": 0, "piece_pairs": 0, "broad_phase_cleared": 0, "booleans": 0,
                      "errors": 0, "seconds": 0.0}

    @property
    def ok(self):
        """No clash, no error, not cancelled."""
        return not self.clashes and not self.errors and not self.cancelled

    def summary(self):
        s = self.stats
        return (f"{len(self.clashes)} clash piece(s), {len(self.errors)} error(s)"
                + (" (CANCELLED: incomplete)" if self.cancelled else "")
                + f"; {s['items']} items, {s['pieces']} pieces, {s['piece_pairs']} piece pairs near each other, "
                  f"{s['broad_phase_cleared']} cleared by the exact broad phase, {s['booleans']} booleans, "
                  f"{s['seconds']:.1f} s; tolerance {self.tolerance} mm3")


# ---------------------------------------------------------------- collecting

def global_shape(obj):
    """The object's shape in the document's global frame: its own placement (links included) and its parents'."""
    shape = Part.getShape(obj)
    if shape.isNull():
        return shape
    try:
        own = obj.Placement if hasattr(obj, "Placement") else App.Placement()
        parents = obj.getGlobalPlacement().multiply(own.inverse())
    except Exception:
        parents = App.Placement()
    if not parents.isIdentity():
        shape = shape.copy()
        shape.transformShape(parents.toMatrix(), True)
    return shape


def pieces_of(label, shape, split_compounds=True):
    """The pieces tested against other items: a compound's children (each labelled label[i]), else its solids."""
    if split_compounds and shape.ShapeType == "Compound" and len(shape.childShapes()) > 1:
        return [(f"{label}[{i}]", child) for i, child in enumerate(shape.childShapes())]
    solids = shape.Solids
    if len(solids) > 1:
        return [(f"{label}[{i}]", s) for i, s in enumerate(solids)]
    return [(label, shape)]


def _holds_shape(obj):
    return obj.isDerivedFrom("Part::Feature") or obj.isDerivedFrom("App::Link")


def _visible(obj):
    try:
        return bool(obj.Visibility)
    except Exception:
        return True


def collect(objects=None, doc=None, split_compounds=True, visible_only=True):
    """Items from document objects. With ``objects`` (e.g. the selection), containers (App::Part, groups) are expanded
    to the shape objects inside them. Without it, every shape object of ``doc`` that is not consumed by another
    shape object (a Cut's tools, a Link's target in another file, ...) and is visible is taken."""
    if objects is None:
        doc = doc or App.ActiveDocument
        if doc is None:
            return []
        objects = []
        for o in doc.Objects:
            if not _holds_shape(o):
                continue
            # skip the inputs of other features (they are part of the feature's result, not separate parts)
            users = [u for u in o.InList if _holds_shape(u) and not u.isDerivedFrom("App::Link")]
            if users:
                continue
            objects.append(o)
    expanded, seen = [], set()

    def add(o):
        if o.Name in seen:
            return
        seen.add(o.Name)
        if o.isDerivedFrom("App::Part") or o.isDerivedFrom("App::DocumentObjectGroup"):
            for c in getattr(o, "Group", []):
                add(c)
            return
        if _holds_shape(o):
            expanded.append(o)

    for o in objects:
        add(o)
    found = []
    for o in expanded:
        if is_result(o):            # an earlier run's red solids are never parts (they would clash with everything)
            continue
        if visible_only and not _visible(o):
            continue
        shape = global_shape(o)
        if shape.isNull() or not (shape.Solids or shape.Faces):
            continue
        found.append((o, shape))
    # labels need not be unique (FreeCAD can allow duplicates): add the object name so the report tells them apart
    count = {}
    for o, _ in found:
        count[o.Label] = count.get(o.Label, 0) + 1
    items = []
    for o, shape in found:
        label = o.Label if count[o.Label] == 1 else f"{o.Label} ({o.Name})"
        items.append(Item(label, shape, pieces_of(label, shape, split_compounds), source=o, name=o.Label))
    return items


def items_from_shapes(named_shapes, split_compounds=True):
    """Items from (label, shape) pairs, for scripts that already hold the shapes in the global frame."""
    return [Item(label, shape, pieces_of(label, shape, split_compounds)) for label, shape in named_shapes]


# ---------------------------------------------------------------- the check

def _touch(a, b, pad=0.01):
    return (a.XMin - pad < b.XMax and b.XMin - pad < a.XMax and a.YMin - pad < b.YMax and
            b.YMin - pad < a.YMax and a.ZMin - pad < b.ZMax and b.ZMin - pad < a.ZMax)


def _may_overlap(pa, faces_a, pb, faces_b):
    """Exact broad phase: if no face of A comes near B's box and no face of B near A's box, the boundaries cannot
    cross, so the solids are apart or one is wholly inside the other - one point-in-solid test decides it. Any doubt
    (an exception) sends the pair on to the boolean."""
    bb_a, bb_b = pa.BoundBox, pb.BoundBox
    if any(_touch(x, bb_b) for x in faces_a) or any(_touch(x, bb_a) for x in faces_b):
        return True
    try:
        if pa.Solids and pb.Vertexes and pa.isInside(pb.Vertexes[0].Point, 1e-6, True):
            return True
        if pb.Solids and pa.Vertexes and pb.isInside(pa.Vertexes[0].Point, 1e-6, True):
            return True
    except Exception:
        return True
    return False


def _common(a, b):
    """The boolean (a separate function so a test can make it fail)."""
    return a.common(b)


def penetrations(a, b, tolerance=DEFAULT_TOLERANCE):
    """The solid penetration pieces of two shapes: [(volume, box, solid)]. Raises on a failed boolean."""
    sa, sb = a.Solids, b.Solids
    if not sa or not sb:
        return []
    c = _common(Part.Compound(sa) if len(sa) > 1 else sa[0], Part.Compound(sb) if len(sb) > 1 else sb[0])
    if c is None or c.isNull():
        raise RuntimeError("null boolean result")
    out = []
    for s in c.Solids:
        v = abs(s.Volume)
        if v > tolerance:
            bb = s.BoundBox
            out.append((v, (bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax), s))
    return out


def check(items, tolerance=DEFAULT_TOLERANCE, pairs=None, progress=None):
    """Test every pair of items (or only ``pairs``: a set of (label_a, label_b)) piece by piece.
    Labels are only names: two items may share one. A name in ``pairs`` matches an item by its label or by the name
    it was given (``collect`` adds the object name to a shared label), so it takes every item with that name: it tests
    more, never less. A pair that matches no two items is an error, never a pass. The work is keyed by item and piece
    position, never by label.
    ``progress(done, total, text)`` may raise Cancelled to stop. Returns a Result."""
    t0 = time.time()
    res = Result(tolerance)
    res.stats["items"] = len(items)
    res.stats["pieces"] = sum(len(it.pieces) for it in items)
    res.no_solid = sorted(lab for it in items for lab, s in it.pieces if not s.Solids)
    faces = {}                      # (item index, piece index) -> face boxes
    if pairs is None:
        todo = [(i, j) for i in range(len(items)) for j in range(i + 1, len(items))]
    else:
        todo, matched = [], set()
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                names_i = {items[i].label, getattr(items[i], "name", items[i].label)}
                names_j = {items[j].label, getattr(items[j], "name", items[j].label)}
                hit = {(a, b) for a, b in pairs if (a in names_i and b in names_j) or (a in names_j and b in names_i)}
                if hit:
                    todo.append((i, j))
                    matched |= hit
        for a, b in sorted(set(pairs) - matched):
            res.errors.append((a, b, "no such pair of items: not tested"))
    try:
        for n, (i, j) in enumerate(todo):
            A, B = items[i], items[j]
            if progress:
                progress(n, len(todo), f"{A.label} x {B.label}")
            if not _touch(A.shape.BoundBox, B.shape.BoundBox):
                continue
            for ka, (la, pa) in enumerate(A.pieces):
                for kb, (lb, pb) in enumerate(B.pieces):
                    if not _touch(pa.BoundBox, pb.BoundBox):
                        continue
                    res.stats["piece_pairs"] += 1
                    if (i, ka) not in faces:
                        faces[(i, ka)] = [f.BoundBox for f in pa.Faces]
                    if (j, kb) not in faces:
                        faces[(j, kb)] = [f.BoundBox for f in pb.Faces]
                    if not _may_overlap(pa, faces[(i, ka)], pb, faces[(j, kb)]):
                        res.stats["broad_phase_cleared"] += 1
                        continue
                    if not pa.Solids or not pb.Solids:
                        continue
                    res.stats["booleans"] += 1
                    try:
                        found = penetrations(pa, pb, tolerance)
                    except Exception as ex:          # fail closed: an untested pair is an error, not a pass
                        res.errors.append((la, lb, f"{type(ex).__name__}: {str(ex)[:120]}"))
                        continue
                    for v, box, solid in found:
                        c = Clash(A.label, B.label, la, lb, v, box, solid)
                        c.name_a, c.name_b = getattr(A, "name", A.label), getattr(B, "name", B.label)
                        res.clashes.append(c)
        if progress:
            progress(len(todo), len(todo), "done")
    except Cancelled:
        res.cancelled = True
    res.stats["errors"] = len(res.errors)
    res.stats["seconds"] = time.time() - t0
    return res


# ---------------------------------------------------------------- reports

def report_markdown(result, notes=None):
    """One line per penetration piece. ``notes``: optional {(a, b): text} shown beside a clash (never excusing it),
    keyed by item labels or by the names the items were given."""
    notes = notes or {}
    lines = ["# Clash check", "", f"Rule: a clash is solid penetration above {result.tolerance} mm3 (the solids of "
             "a.common(b)); nominal face contact has zero volume and is not a clash.", "",
             f"**{result.summary()}**", ""]
    if result.errors:
        lines += ["## Errors (the pair was NOT tested)", ""] + [f"- {a} x {b}: {m}" for a, b, m in result.errors] + [""]
    lines += ["## Clashes", "", "| # | A | B | volume mm3 | centre (x, y, z) | box x / y / z | note |", "|---|---|---|---|---|---|---|"]
    for k, c in enumerate(sorted(result.clashes, key=lambda c: (c.a, c.b, c.box)), 1):
        b, (cx, cy, cz) = c.box, c.centre
        na, nb = getattr(c, "name_a", c.a), getattr(c, "name_b", c.b)
        note = (notes.get((c.a, c.b)) or notes.get((c.b, c.a)) or notes.get((na, nb)) or notes.get((nb, na)) or "")
        lines.append(f"| {k} | {c.piece_a} | {c.piece_b} | {c.volume:.4f} | ({cx:.2f}, {cy:.2f}, {cz:.2f}) | "
                     f"{b[0]:.2f}..{b[1]:.2f} / {b[2]:.2f}..{b[3]:.2f} / {b[4]:.2f}..{b[5]:.2f} | {note} |")
    if not result.clashes:
        lines.append("| - | - | - | - | - | - | none |")
    if result.no_solid:
        lines += ["", f"Pieces with no solid (open faces only; they cannot be volume-tested): {len(result.no_solid)}: "
                  + "; ".join(result.no_solid[:50])]
    return "\n".join(lines) + "\n"


def write_reports(result, md_path, csv_path=None):
    """Write the markdown report to ``md_path`` and the CSV beside it (same name, .csv), both UTF-8.
    Returns (md_path, csv_path)."""
    csv_path = csv_path or os.path.splitext(md_path)[0] + ".csv"
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(report_markdown(result))
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:      # the csv module writes its own \r\n
        fh.write(report_csv(result))
    return md_path, csv_path


def report_csv(result):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["kind", "item_a", "item_b", "piece_a", "piece_b", "volume_mm3", "cx", "cy", "cz",
                "xmin", "xmax", "ymin", "ymax", "zmin", "zmax", "message"])
    for c in result.clashes:
        w.writerow(["clash", c.a, c.b, c.piece_a, c.piece_b, f"{c.volume:.6f}", *[f"{v:.4f}" for v in c.centre],
                    *[f"{v:.4f}" for v in c.box], ""])
    for a, b, m in result.errors:
        w.writerow(["error", "", "", a, b, "", "", "", "", "", "", "", "", "", "", m])
    return buf.getvalue()


def _mark_result(o):
    o.addProperty("App::PropertyBool", RESULT_MARK, "Clash Check", "Made by Clash Check; never checked as a part")
    setattr(o, RESULT_MARK, True)


def is_result(o):
    """True for a result solid or group made by make_result_objects (also after the file is saved and reopened)."""
    return bool(getattr(o, RESULT_MARK, False))


def restore_map(group):
    """What a result group restores on Clear: {object name: transparency before the run}."""
    out = {}
    for name, value in dict(getattr(group, RESTORE, {}) or {}).items():
        try:
            out[name] = int(value)
        except ValueError:
            pass
    return out


def is_legacy(group):
    """A result group saved by Clash Check 0.1, which kept no restore map."""
    return is_result(group) and not hasattr(group, RESTORE)


def run_id(group):
    return getattr(group, RUN, "")


def result_groups(doc, group_name=None):
    """The result groups make_result_objects added to ``doc`` (found by their mark, never by their name), or only
    those made with ``group_name``."""
    out = []
    for o in doc.Objects:
        if is_result(o) and o.isDerivedFrom("App::DocumentObjectGroup"):
            if group_name is None or getattr(o, SET, GROUP_NAME) == group_name:
                out.append(o)
    return out


def remove_result_objects(doc, group_name=None):
    """Delete the result groups (all, or those made with ``group_name``) and the result solids in them, and nothing
    else: a user's object in a result group is only taken out of it, and a copy of a result solid that the user keeps
    elsewhere stays. Returns the merged restore map of the removed groups."""
    restore = {}
    for grp in result_groups(doc, group_name):
        restore.update(restore_map(grp))
        for o in list(grp.Group):
            if is_result(o) and doc.getObject(o.Name) is not None:
                doc.removeObject(o.Name)
        if doc.getObject(grp.Name) is not None:
            doc.removeObject(grp.Name)
    return restore


def make_result_objects(doc, result, group_name=GROUP_NAME, *, restore=None, run=None):
    """Replace the results made earlier with ``group_name`` by one Part::Feature per penetration piece, in a new
    group. ``restore`` ({object name: transparency}) is kept on the group, so Clear can restore it after a save and
    reopen; ``run`` is an id for this run. An object of the user's that has the group's name is never touched:
    FreeCAD gives the new group another name."""
    remove_result_objects(doc, group_name)
    grp = doc.addObject("App::DocumentObjectGroup", group_name)
    _mark_result(grp)
    grp.addProperty("App::PropertyMap", RESTORE, "Clash Check", "Transparency of the checked parts before the run")
    setattr(grp, RESTORE, {name: str(int(v)) for name, v in (restore or {}).items()})
    grp.addProperty("App::PropertyString", RUN, "Clash Check", "The run that made these results")
    setattr(grp, RUN, run or "")
    grp.addProperty("App::PropertyString", SET, "Clash Check", "The group name these results were made with")
    setattr(grp, SET, group_name)
    grp.Label = f"Clash results ({len(result.clashes)} clash, {len(result.errors)} error)"
    made = []
    for k, c in enumerate(result.clashes, 1):
        o = doc.addObject("Part::Feature", f"Clash{k:03d}")
        o.Shape = c.shape
        o.Label = f"Clash {k}: {c.piece_a} x {c.piece_b} {c.volume:.3f} mm3"
        _mark_result(o)
        grp.addObject(o)
        made.append(o)
    doc.recompute()
    return grp, made
