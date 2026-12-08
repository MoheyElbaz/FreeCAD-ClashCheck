# Security policy

## Supported versions
Only the latest release gets fixes. A security fix is released as a new version on `main`.

| Version | Supported |
|---------|-----------|
| 0.1.x   | yes       |

## Reporting a problem
Please do not open a public issue for a security problem. Report it privately instead:

- on GitHub: **Security → Report a vulnerability** in this repository, or
- by email to the maintainer address in [package.xml](package.xml).

Say what is affected, how to reproduce it, and which FreeCAD and Clash Check versions you used. I reply within
7 days. Once a fix is released, the advisory says which versions are affected and what to do.

## What the add-on does
Clash Check makes no network connections and sends no data anywhere. It reads only the open FreeCAD document (or, in
`tools/check_file.py`, the file you pass it). It writes files only when you export a report: a Markdown file at the
path you choose and a CSV file next to it.
