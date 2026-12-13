#!/usr/bin/env python3
"""List the installed modules of a DB with their OpenUpgrade 18.0 -> 19.0 coverage status.

Usage: openupgrade_coverage.py <db> <path to OpenUpgrade>/docsource/modules180-190.rst
DB connection from the usual PG* environment variables (PGHOST, PGUSER, PGPASSWORD).
"""
import re
import sys

import psycopg2

db, rst = sys.argv[1], sys.argv[2]
status = {}
for line in open(rst):
    marker = re.search(r"\|(new|del)\|", line)
    line = re.sub(r"\|(new|del)\|", "", line)
    cells = [c.strip() for c in re.split(r"[|+]", line)[1:-1]]
    if len(cells) >= 3 and cells[0] and not cells[0].startswith(("Module", "=", "-")):
        st = cells[1] or (f"({marker.group(1)})" if marker else "")
        status[cells[0]] = (st, cells[2])

with psycopg2.connect(dbname=db) as conn, conn.cursor() as cr:
    cr.execute("SELECT name FROM ir_module_module WHERE state = 'installed' ORDER BY name")
    installed = [r[0] for r in cr.fetchall()]

todo = []
for name in installed:
    st, info = status.get(name, ("NOT LISTED", "custom or not in Odoo 19 CE"))
    print(f"{name:45} {st or '(no status)':15} {info}")
    if st not in ("Done", "Nothing to do"):
        todo.append(name)
print(f"\n{len(installed)} installed, {len(todo)} without 'Done'/'Nothing to do': {', '.join(todo)}")
