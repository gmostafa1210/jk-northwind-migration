# Northwind Traders: Migration Runbook

*Odoo 18 Enterprise → Odoo 19 Community, path B (downgrade on 18, then OpenUpgrade) · step-by-step migration and rollback · 13 December 2026*

*Prepared by Golam Mostafa · gmostafa1210@gmail.com*

This runbook follows path **B** (downgrade on 18, then OpenUpgrade), the approach recommended in REPORT.md Part 2. The migration commands (steps 6.2, 6.3 and 7) ran in rehearsal 1 (Parts 3–5 of this repo); steps 6.4 and 6.5 are not rehearsed yet.
If the day-25 gate switches to the insurance path A (Odoo's upgrade service to 19 EE, then downgrade on 19), steps 1–3 and 7–10 stay the same. Step 6 then becomes: restore Odoo's upgraded DB, then run the same export / protect / rescue / uninstall steps with the 19 EE addons path.

Roles: **MIG** runs the commands, **FIN** is the finance key user, **OPS** owns DNS and servers, **PO** gives go / no-go.

## 0. Rehearsal timings (this repo, demo-size DB)

| Step | Time |
|---|---|
| Restore golden backup + export EE data + protect Studio + uninstall 78 EE modules + CE check | 2 min 38 s |
| OpenUpgrade `-u all` (98 modules) | 2 min 46 s |
| `validate.py` | < 10 s |

For about 40,000 invoices, expect the OpenUpgrade run to be the long step: plan 2–4 h of runtime, and replace this with the time measured in rehearsal 2 on a copy of production.

## 1. Pre-checks (D-14)

- [ ] List installed modules on production and compare them with the rehearsal list (`logs/ee_modules.txt`, `logs/coverage.txt`). Any new module goes through `scripts/openupgrade_coverage.py`.
- [ ] Versions: Odoo 18.0 EE source at the production revision; 18.0 CE and 19.0 CE checkouts; OCA/OpenUpgrade 19.0 at a pinned commit (rehearsed: `e891804`); `openupgradelib` in the 19 venv; PostgreSQL 16.
- [ ] Disk space: at least 4 × (DB size + filestore size) free on the migration server.
- [ ] Access: PostgreSQL superuser on both servers, SSH, DNS panel, the Odoo subscription account (needed only for path A).
- [ ] Website theme: identify it and decide keep or switch (section 3b).
- [ ] Confirm the 60-day subscription end date. Cutover must be at least 10 days before it, so a failed attempt can be retried on Enterprise.

## 2. Backups (D-14, then before every step)

```bash
pg_dump -Fc -f nw18_ee_golden.dump <prod_db>
tar -C ~/.local/share/Odoo/filestore -czf nw18_ee_golden_filestore.tgz <prod_db>
sha256sum nw18_ee_golden* > nw18_ee_golden.sha256
```

- [ ] **Restore test**: restore into a scratch DB, start Odoo 18 EE on it, open one invoice and one attachment.
- [ ] Copy the golden files to a second machine. Nobody writes to them again.

## 3. Exports of data that will be lost (D-7, repeated at cutover)

`scripts/export_ee_data.py` runs inside `downgrade_18.sh`, and can also run alone on a copy:

- Helpdesk tickets (CSV), their chatter (JSON) and attachments. These are later imported into OCA `helpdesk_mgmt`.
- Signed PDFs and the list of sign requests.
- Documents files, with the folder tree as directories.
- Studio field definitions (JSON) and view arch (XML).
- Financial reports for 2024–2026 (XLSX): P&L, balance sheet, trial balance, general ledger, aged receivable, aged payable. FIN signs these off as the reference figures.
- Bank statement lines with their reconciliation state (CSV).

## 3b. Website theme (decided in rehearsal 1)

The Northwind website uses a theme that comes with Enterprise. Find it:

```sql
SELECT w.name, m.name, m.license FROM website w JOIN ir_module_module m ON m.id = w.theme_id;
```

- **Odoo design theme** (`theme_*` from `odoo/design-themes`): these are LGPL-3 and public on GitHub with 18.0 and 19.0 branches (checked 2026-12-13), so **keep the theme**. Check out design-themes 18.0 and 19.0 and add them to the addons paths: `CE_PATH` in `downgrade_18.sh`, `UPGRADE_PATH` and `CE_PATH` in `upgrade_19.sh`. OpenUpgrade has no scripts for themes; a theme holds only views and assets, which `-u all` reloads. If the path is forgotten, `check_ce.py` stops the run with "installed but no code".
- **Theme with no usable 19.0 code** (for example a paid third-party theme without a 19.0 release): switch each website (normally one) to a Community theme on a copy before the downgrade, then use that copy as the source:

```bash
createdb nw18_theme && pg_restore --no-owner -d nw18_theme nw18_ee_final.dump   # + copy the filestore
odoo-bin shell -d nw18_theme --addons-path=<18 CE>,<18 EE>,<custom> --no-http <<'EOF'
website = env['website'].search([], limit=1)
env.ref('base.module_theme_default').with_context(website_id=website.id).button_choose_theme()
env.cr.commit()
EOF
pg_dump -Fc -f nw18_ee_theme.dump nw18_theme   # + filestore tar, then: SRC=nw18_ee_theme scripts/downgrade_18.sh
```

- Either way: save screenshots of the main pages (home, shop, a product page, contact) on 18 EE and compare them on the rehearsal DB. Pages edited in the website builder are website-specific copies of theme views; after a theme switch they keep the old theme's snippets and CSS classes and need manual fixes.
- Not rehearsed in this repo: the demo site uses the Community `theme_default`.

## 4. Rehearsals (rehearsal 1: days 6–20, rehearsal 2: by day 25)

For each rehearsal, on a copy of the latest production backup:

```bash
export PGPASSWORD=...                  # plus the ODOO18 / ODOO19 / OPENUPGRADE path variables if not the defaults
SRC=<backup name> scripts/downgrade_18.sh   # Part 3 -> nw18_ce.dump
scripts/upgrade_19.sh                       # Part 4 -> nw19_ce.dump
python3 validate.py --src <18 EE url> --src-db <copy> --dst <19 url> --dst-db nw19_ce
```

- [ ] Time every step and write the times into section 0.
- [ ] Any new error goes into `migration_log.md`, is fixed in the scripts, and the rehearsal is rerun from the backup.
- [ ] FIN and key users test the rehearsal DB for 2 days (checklist in step 8).
- [ ] **Day-25 gate:** rehearsal 2 must finish with `validate.py` at 0 mismatches and no new log errors. If it does not, switch to the insurance path A (see the top of this file) while the subscription is still active.
- [ ] Dress rehearsal (D-7): the full cutover sequence of step 6 on a fresh production copy, timed. Its times set the freeze window.

## 5. Freeze and notice (D-7 / D-0)

- [ ] D-7: email to users with the freeze window, what changes (no Helpdesk / Sign / Documents / Studio; the new reconciliation and report apps) and where old tickets and signed contracts will be kept.
- [ ] D-1: `rsync -a` the production filestore to the migration server (the long copy, done ahead).
- [ ] D-0 18:00 (Friday): users logged out, scheduled actions and the incoming mail server stopped, Odoo 18 EE put in maintenance mode (proxy page).

## 6. Cutover (D-0, Friday evening → Saturday)

```bash
# 6.1 final backup of production, then a final filestore sync
pg_dump -Fc -f nw18_ee_final.dump <prod_db>
rsync -a --delete <prod>:~/.local/share/Odoo/filestore/<prod_db>/ ~/.local/share/Odoo/filestore/nw18_ee_final/
tar -C ~/.local/share/Odoo/filestore -czf nw18_ee_final_filestore.tgz nw18_ee_final

# 6.2 downgrade on 18 (restore, export, protect Studio, rescue, uninstall EE, CE check, backup)
# (theme kept: design-themes on the addons paths; theme switched: run section 3b first and use SRC=nw18_ee_theme)
SRC=nw18_ee_final scripts/downgrade_18.sh          # stops on the first failed check

# 6.3 upgrade to 19 CE (restore, coverage, pre-upgrade fixes, OpenUpgrade, start, CE check, backup)
scripts/upgrade_19.sh

# 6.4 install the OCA replacements on the migrated DB
odoo-bin -d nw19_ce -i account_reconcile_oca,account_financial_report,mis_builder,account_statement_import_file,helpdesk_mgmt,dms --stop-after-init

# 6.5 import Helpdesk tickets and Documents from the exports (import scripts not written yet, see REPORT.md)
```

## 7. Validation

```bash
python3 validate.py --src <18 EE url> --src-db nw18_ee_final --dst <19 url> --dst-db nw19_ce | tee validate_cutover.txt
```

The only allowed differences are `helpdesk.ticket`, `sign.request` and `documents.document`.

## 8. Smoke tests (FIN + key users, Saturday)

The manual checklist from REPORT.md Part 5: invoices and taxes, trial balance and P&L per year against the exported XLSX, aged balances, reconciled bank lines, stock per warehouse, an order → delivery → invoice flow, delivery zone and ex-Studio fields, contacts, website and shop, mail in and out, access rights, and old tickets and contracts in their new place.

## 9. Go / no-go (Saturday 16:00, PO)

**Go** only when all of these hold:
- `validate.py` exits 0.
- The trial balance per year equals the EE export to the cent.
- No ERROR in `upgrade.log` except the known ones in `migration_log.md` (#7).
- FIN signs off the smoke tests.

Then: point DNS at the 19 server, start cron and incoming mail, and send the users a "we are live" email.

**No-go** on any failed check that cannot be fixed and re-validated by Sunday 12:00. Then roll back.

## 10. Rollback

Nothing in the procedure changes the 18 EE production server or its DB, so rollback means going back to it:

1. OPS points DNS back to the 18 EE server (TTL lowered to 300 s on D-2).
2. Take the 18 EE server out of maintenance mode, then re-enable cron and incoming mail.
3. If the 18 EE DB was touched by mistake, restore it: `dropdb <prod_db>; createdb <prod_db>; pg_restore --no-owner -d <prod_db> nw18_ee_final.dump`, and restore the filestore from `nw18_ee_final_filestore.tgz`.
4. Tell users that the work they did on 19 after go-live (if any) must be re-entered. Keep that window short: decide by Monday 10:00 at the latest.
5. Write the cause into `migration_log.md` and plan the next attempt, which must still be before the subscription ends.

## Downtime

The freeze starts Friday 18:00 and the target go-live is Saturday 16:00. The work itself is 4–8 h (final backup, downgrade, upgrade, validation), and the rest of the window is buffer for the smoke tests. Ways to reduce it:
- Two timed rehearsals.
- The filestore rsync and the exports done ahead.
- A weekend cutover.
- A faster server with more workers and RAM for the upgrade run.
- Exports at cutover limited to the delta since D-7.
