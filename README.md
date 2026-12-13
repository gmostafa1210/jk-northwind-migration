# Northwind: Odoo 18 EE → 19 CE migration assignment

| File | What it is |
|---|---|
| `REPORT.md` / `REPORT.pdf` | Part 1 (impact analysis), Part 2 (migration plan + recommendation), Part 5 (validation), assumptions, tools, open items (6 pages) |
| `runbook.md` | Step-by-step production migration, go/no-go and rollback |
| `migration_log.md` | Every error from Parts 3 and 4, with cause, fix and check |
| `docx/` | The same three documents as Word files |
| `validate.py` | Part 5 comparison script (XML-RPC) |
| `northwind_delivery_18/` | 18.0 addons: `northwind_delivery` (task module), `northwind_custom` (Studio fields as code) |
| `northwind_delivery_19/` | The same modules ported to 19.0 (no migration script needed, see REPORT.md) |
| `scripts/` | Seed, export, Studio protection, EE uninstall, checks, OpenUpgrade coverage, pre-upgrade fixes, drivers |
| `logs/` | Output of the final runs (`run1/` holds the first upgrade run, before fixes #5 and #6) |
| `exports/` | What `scripts/export_ee_data.py` saved before the EE uninstall (demo data only): tickets, sign requests, Documents files, Studio definitions, 18 EE financial reports (XLSX), bank reconciliation state. With real data this folder must stay out of git. |
| `screenshots/` | The migrated 19 CE database |

## Requirements

- Odoo 18.0 Enterprise + Community sources, Odoo 19.0 Community source
- OCA/OpenUpgrade branch 19.0, and `pip install openupgradelib` in the 19 venv
- PostgreSQL 16, one Python venv per Odoo version (Python 3.12 used)
- The paths are variables at the top of each driver (`ODOO18`, `ODOO18_EE`, `ODOO19`, `OPENUPGRADE`, `PY18`, `PY19`, `BACKUP`). Override them through the environment. DB access uses `PGHOST`/`PGUSER`/`PGPASSWORD`.

## How to run

```bash
export PGPASSWORD=...

# 0. Source DB (done once): 18 EE DB with the apps + demo data, then
odoo-bin -d odoo-18-jk --addons-path=$ODOO18/addons,$ODOO18_EE,northwind_delivery_18 -i northwind_delivery --stop-after-init
odoo-bin shell -d odoo-18-jk --addons-path=... --no-http < scripts/seed_18_ee.py
pg_dump -Fc -f $BACKUP/nw18_ee_golden.dump odoo-18-jk          # + filestore tar: the golden backup

# Part 3: 18 EE -> 18 CE on a copy (restore, export, protect Studio, rescue, uninstall, check, backup)
scripts/downgrade_18.sh            # -> $BACKUP/nw18_ce.dump

# Part 4: 18 CE -> 19 CE with OpenUpgrade (restore, coverage, pre-upgrade fixes, -u all, start, check, backup)
scripts/upgrade_19.sh              # -> DB nw19_ce + $BACKUP/nw19_ce.dump

# Part 5: start both servers, then compare
python3 validate.py --src http://localhost:8071 --src-db nw18_ce --dst http://localhost:8070 --dst-db nw19_ce
python3 validate.py --src http://localhost:8072 --src-db odoo-18-jk --dst http://localhost:8070 --dst-db nw19_ce   # vs original EE
```

Both drivers stop at the first failure (`set -euo pipefail`). The health check `scripts/check_ce.py` exits non-zero on any problem.

## Tools used

Odoo / OCA source code and the OpenUpgrade coverage file; the OCA GitHub repos, to check 19.0 ports.
AI: Claude (Anthropic) through Claude Code. It wrote and ran the scripts, investigated the errors, and drafted the documents, under my review.
