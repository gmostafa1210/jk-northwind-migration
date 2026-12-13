#!/usr/bin/env python3
"""Prepare a downgraded 18 CE database for the OpenUpgrade 19.0 run.

Usage: pre_upgrade_19.py <db> <19 addons paths, comma separated> <18 addons paths, comma separated>
DB connection from the PG* environment variables.

1. Rows of removed modules (the Enterprise apps) stay in ir_module_module as 'uninstalled'.
   openupgrade_framework's update_list() marks every uninstalled auto_install module
   'to install' once its dependencies are installed, without checking that its code exists,
   so web_enterprise & co. come back as 'to install'. Rows without code on the 19 path are
   set 'uninstallable', as Odoo does for modules it cannot install.
2. OpenUpgrade turns off demo data reload on a major upgrade, so demo records whose xmlid has
   noupdate=False (base demo partners) are deleted as "obsolete" at the end of the update.
   Their xmlids are set noupdate=True. No effect on a database without demo data.
"""
import ast
import csv
import re
import sys
from pathlib import Path

import psycopg2


def manifests(paths):
    for root in paths.split(","):
        for m in Path(root).glob("*/__manifest__.py"):
            yield m.parent, ast.literal_eval(m.read_text())


def demo_xmlids(paths):
    ids = set()
    for mod_dir, manifest in manifests(paths):
        for f in manifest.get("demo", []) + manifest.get("demo_xml", []):
            path = mod_dir / f
            if path.suffix == ".xml" and path.exists():
                found = re.findall(r'<(?:record|template|menuitem)\b[^>]*?\bid="([^"]+)"', path.read_text())
            elif path.suffix == ".csv" and path.exists():
                found = [row[0] for row in csv.reader(path.open()) if row][1:]
            else:
                continue
            ids.update(tuple(x.split(".", 1)) if "." in x else (mod_dir.name, x) for x in found)
    return ids


if __name__ == "__main__":
    db, target_paths, source_paths = sys.argv[1:4]
    available = {d.name for d, _ in manifests(target_paths)}
    assert "base" in available and "sale" in available, "19 addons path looks wrong"
    demo = demo_xmlids(source_paths)
    assert ("base", "res_partner_2") in demo, "18 demo files not found"

    with psycopg2.connect(dbname=db) as conn, conn.cursor() as cr:
        cr.execute("SELECT name FROM ir_module_module WHERE state = 'uninstalled'")
        gone = sorted(n for (n,) in cr.fetchall() if n not in available)
        cr.execute("UPDATE ir_module_module SET state = 'uninstallable' WHERE name = ANY(%s)", (gone,))
        print(f"{cr.rowcount} module rows without 19.0 code set uninstallable")

        cr.execute("CREATE TEMP TABLE demo_ids (module varchar, name varchar)")
        cr.executemany("INSERT INTO demo_ids VALUES (%s, %s)", list(demo))
        cr.execute("""UPDATE ir_model_data d SET noupdate = true FROM demo_ids x
                      WHERE d.module = x.module AND d.name = x.name AND d.noupdate IS NOT TRUE
                      RETURNING d.model""")
        by_model = {}
        for (model,) in cr.fetchall():
            by_model[model] = by_model.get(model, 0) + 1
        print(f"{sum(by_model.values())} demo xmlids set noupdate=True: {by_model}")
