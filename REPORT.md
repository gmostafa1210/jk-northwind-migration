# Northwind Traders: Odoo 18 Enterprise to 19 Community Migration Report

*Impact analysis, migration plan and validation (Parts 1, 2 and 5) · 13 December 2026*

*Prepared by Golam Mostafa · gmostafa1210@gmail.com*

## Summary

- I migrated a seeded Odoo 18 EE database (Sales, Purchase, Inventory, Accounting, CRM, Website, Helpdesk, Sign, Documents, Studio, 78 EE modules) to **Odoo 19 CE**: first by downgrading on 18, then with OCA OpenUpgrade.
- `validate.py`, comparing the **original 18 EE database with the migrated 19 CE database**: 87 checks equal, 0 mismatches. The only 3 differences are the expected ones (Helpdesk, Sign, Documents records), which were exported before uninstall.
- The rehearsal surfaced three data-loss problems that no error message pointed to. Each one now has a fix in the scripts:
  1. Uninstalling an EE module deletes business records it owns by xmlid.
  2. OpenUpgrade re-queues the removed EE modules for install.
  3. OpenUpgrade deletes demo-owned partners.

  Details are in `migration_log.md`.
- **Recommendation: path B** (downgrade on 18, then OpenUpgrade), the path rehearsed here and fully under our control. Path A (Odoo's upgrade to 19 EE) is kept as insurance while the subscription runs, with a decision gate on day 25. Reasoning is in Part 2; the runbook is in `runbook.md`.

---

## Part 1: Impact analysis

### 1.1 What happens to each Enterprise app

| EE app (modules) | Data after the move to CE | Replacement on 19 CE |
|---|---|---|
| **Accounting** (`account_accountant`, `account_reports`, `account_followup`, `account_asset`, `account_batch_payment`, bank import, `l10n_us_reports`, ...) | **Kept:** journal entries, lines, payments, bank statement lines and their reconciliations (all in CE `account`). Rehearsal: 6/6 reconciled lines still reconciled, account balances identical. **Lost:** the bank reconciliation widget, financial reports, follow-up levels and reports, asset boards, batch payments, OFX/CAMT/CSV import, US 1099 and NACHA. | OCA `account_reconcile_oca`, `account_financial_report` (TB, GL, aged, open items), `mis_builder` (P&L, balance sheet), `account_statement_import_file` + `_camt`/`_ofx`, `account_asset_management`, `account_credit_control` (follow-ups). All have a 19.0 port (checked on GitHub, 2026-12-13). |
| **Studio** (`web_studio`) | Custom fields and edited views are **deleted** with `studio_customization`, unless moved first. | Rebuilt as code in `northwind_custom`. The same field names keep the existing columns and data (done; see the log, #2). |
| **Helpdesk** (`helpdesk`, `helpdesk_sale`, `website_helpdesk`, `crm_helpdesk`) | Tickets, stages, SLAs and ratings are **deleted**. Sale orders that `helpdesk_sale` created would be deleted too (log #1). | Export done (23 tickets, 38 messages, attachments). Import into OCA `helpdesk_mgmt` (19.0). |
| **Sign** | Requests, templates and signed items are **deleted**. | Export signed PDFs and attach them to the partner or contract. Here: 2 requests, none completed, so no PDFs. |
| **Documents** (+ `documents_account`, `_product`, `_sign`, `_spreadsheet`) | Document records, folders and tags are **deleted**. Attachments linked to records (for example vendor bills) stay on those records. | Export done (16 files with folder paths). OCA `dms` (19.0), or keep them as attachments. |
| **Spreadsheet / dashboards** (`spreadsheet_edition`, `spreadsheet_dashboard_*`) | EE dashboards and spreadsheets are lost. | CE `spreadsheet_dashboard` (read-only standard dashboards), `mis_builder`. |
| **Website EE** (`website_enterprise`, `website_studio`, `website_sale_dashboard`) | Pages stay. The EE configurator and dashboard are lost. A theme whose code is missing on the CE path leaves the site unstyled, and pages edited in the website builder (website-specific copies of theme views) keep theme-specific snippets. | Odoo's own themes (`odoo/design-themes`) are LGPL-3 and public for 18.0 and 19.0, so the theme can be **kept** by adding that repo to the addons paths. Switch to a CE theme first only if no 19.0 code exists (runbook section 3b). |
| **Barcode** (`stock_barcode`) | The scanner app is lost. Lots and packages stay. | CE barcode fields. OCA `stock_barcodes` has no 19.0 port yet (checked 2026-12-13): if warehouse scanning is needed, this is a gap. |
| **`web_enterprise`, `web_mobile`, `web_gantt`, `web_map`, `web_cohort`, `web_grid`** | UI only, no business data. | CE web client. |
| **Avatax** (`account_avatax*`) | Avatax tax computation is lost. The posted taxes on invoices stay. | A real US company needs a replacement tax engine before go-live. **Open decision.** |

### 1.2 Hidden risks

1. **Uninstall deletes business records owned by EE xmlids.** Seen in the rehearsal: 3 sale orders, 3 products, 8 product attributes, a journal and a package, with no error. Fixed by the `rescue` step. In production, run the same query before uninstalling: business records whose xmlid belongs to an EE module.
2. **Studio** goes with `web_studio`: fields, views, and any report or email template that uses `x_studio_*` fields. These must be moved to code first and checked after (fixed, log #2).
3. **Daily finance work stops on day one**: no reconciliation widget, no financial reports, no follow-ups until the OCA apps are installed and FIN is trained. Install them during the cutover and train FIN during rehearsal 2, not after go-live.
4. **EE bridge modules installed automatically**: 78 EE modules for 9 apps. Many are auto-installed bridges (`sale_account_accountant`, `crm_helpdesk`, `website_sale_external_tax`, ...). The uninstall script works from the full `OEEL-1` list, not the app names.
5. **OpenUpgrade 19.0 is new.** 3 installed modules have no coverage status (`account_check_printing`, `l10n_us`, `l10n_us_account`). The framework also has 2 behaviours that hurt a downgraded DB (log #5, #6).
6. **The website theme.** Odoo's design themes are not in the Community source, so a CE-only addons path leaves the theme installed without code. They are LGPL-3 and public, so they can be kept (runbook section 3b). Pages edited in the website builder must be checked after any theme change. Not rehearsed: the demo site uses `theme_default`.
7. **External integrations** that call EE endpoints (Documents email aliases, Helpdesk email aliases, bank sync) stop working. The 28 mail aliases of Documents and Helpdesk are removed with the apps: incoming mail to them bounces after cutover.
8. **Financial figures for audit**: the EE financial reports cannot be reproduced exactly with other tools. The XLSX exports from the EE system are the reference.

### 1.3 Exported before uninstalling (done by `scripts/export_ee_data.py`, output in `exports/`)

Helpdesk tickets with chatter and attachments · sign requests and signed PDFs · Documents files with folder paths · Studio field definitions and view XML · 18 XLSX financial reports (P&L, balance sheet, trial balance, general ledger, aged receivable and payable, for 2024, 2025 and 2026) · bank statement lines with reconciliation state · full DB dump and filestore before and after each step.

---

## Part 2: Migration plan

### 2.1 Comparison

| | **A.** Odoo upgrade to 19 EE, then downgrade on 19 | **B.** Downgrade on 18, then OpenUpgrade (rehearsed here) | **C.** Fresh 19 CE + import |
|---|---|---|---|
| History kept | Full | Full, where the OpenUpgrade scripts cover the modules | Partial: reconciliations, stock valuation history and chatter are lost or very costly |
| Upgrade risk | Low: Odoo's scripts are tested on many databases | Medium: the 19.0 scripts are new, and we own every fix (3 found in one rehearsal) | High for data quality |
| Downgrade risk | The same EE → CE downgrade, done on 19 (needs rehearsal on 19) | Done and rehearsed on 18 | None |
| Cost | Covered by the active subscription (expires in 60 days) | Free, plus our time | Free, plus a lot of manual work |
| Control | The DB is sent to Odoo's servers | Full control, on our own server | Full control |
| Effort | Low to medium | Medium | High |
| Turnaround | Depends on Odoo's upgrade queue and test cycles (days to weeks) | Under 1 h per rehearsal here | Weeks |

### 2.2 Recommendation

**For the real Northwind: B (downgrade on 18, then OpenUpgrade), with A as the insurance.**

- **The deadline favours the path we control.** One full B rehearsal (restore, downgrade, upgrade, validate) took about 6 minutes on the demo-size DB, and well under a day on the real size. That leaves room for many rehearsals in 60 days. With A, every test cycle waits on Odoo's upgrade queue, and we still have to write and rehearse the downgrade on 19 ourselves.
- **B is proven, not assumed.** Parts 3–5 are rehearsal 1 of this plan. The rehearsal found 3 silent data-loss problems, fixed them in the scripts, and ended at 0 validation mismatches against the original EE database. The runbook's migration and validation commands are the ones that ran.
- **B's main risk is the young OpenUpgrade 19.0 scripts.** We own every gap: 3 installed modules have no coverage status yet, and 2 framework behaviours needed a fix. This risk is visible and testable before cutover, and the validation script and the reference XLSX exports catch any figure that moves.
- **A is the insurance, not the plan.** The subscription stays active until day 60, so in week 1 we request an upgraded test copy from Odoo, if Northwind accepts sending a copy of the database to Odoo. If rehearsal 2 of B is not clean by **day 25**, we switch to A: the same downgrade scripts run on 19 EE, with the same validation.
- **C is rejected:** reconciliations, stock valuation history and chatter would be lost or rebuilt by hand. That goes against "keep as much data and history as possible".

### 2.3 Timeline in the 60 days

| Days | Work |
|---|---|
| 1–5 | Pre-checks, golden backup + restore test, request an Odoo-upgraded test copy (insurance A), install and try the OCA replacements on a copy |
| 6–20 | Rehearsal 1 of B on a production copy (real timings), fixes, helpdesk/documents import scripts, FIN training on the OCA apps |
| 21–25 | Rehearsal 2 of B. **Day 25 gate:** clean → continue with B; not clean → switch to A |
| 26–35 | UAT by FIN and key users on the rehearsal DB, timed dress rehearsal, go/no-go criteria agreed |
| 36–45 | Cutover weekend (freeze Friday 18:00, go-live Saturday 16:00) |
| 46–60 | Hypercare. Rollback to the 18 EE server is still possible while the subscription runs. |

### 2.4 Downtime

Estimate: 4–8 h of work for about 40,000 invoices (the OpenUpgrade run is the long step at 2–4 h, plus the final backup, downgrade and validation), inside a freeze from Friday 18:00 to Saturday 16:00. Reduced by timed rehearsals, filestore rsync and exports done ahead, a weekend cutover, and a faster server for the upgrade run. Details, cutover steps and rollback: see `runbook.md`.

---

## Part 5: Validation

### 5.1 Script

`validate.py` reads both databases over XML-RPC, using only `search_count`/`search_read` (it avoids the `read_group` change in 19). It checks:

- **Record counts:** partners, products, sale and purchase orders and lines, journal items, bank statement lines (all and reconciled), payments, pickings, stock moves, quants, CRM leads, delivery zones, Helpdesk / Sign / Documents records; account moves per `move_type`.
- **Posted totals and residuals** per year and per type (`out_invoice`, `out_refund`, `in_invoice`, `in_refund`, ...), and invoice counts per payment state.
- **Trial balance:** balance per account over all posted lines.
- **Stock on hand** per product and internal location.
- **Studio fields and delivery zone:** the number of filled records, and a checksum of every (record, value) pair.

It prints a table and exits 1 on any difference that is not in the expected list.

### 5.2 Results

| Comparison | Equal | Expected differences | Mismatches |
|---|---|---|---|
| 18 CE (`nw18_ce`) → 19 CE (`nw19_ce`) | 90 | 0 | **0** |
| 18 EE golden (`odoo-18-jk`) → 19 CE (`nw19_ce`) | 87 | 3 | **0** |

Example figures (identical on both sides): customer invoices posted 2024 $7,920.00, 2025 $7,920.00, 2026 $124,500.00; 43 sale orders and 70 lines; 6 reconciled bank lines; 22/11 sale orders with Customer PO / Rush Order; 10 partners with a loyalty tier; 29 orders with a delivery zone. Full output: `logs/validate_*.txt`.

**Expected differences:**
- `helpdesk.ticket` 23 → n/a, `sign.request` 2 → n/a, `documents.document` 26 → n/a. These apps do not exist in CE. The data is in the exports.

**Differences outside the script, explained in `migration_log.md` #8:**
- 3 records that 19 removes on purpose (an archived template user, an unused view location, an unused attribute).
- More attachments, because 19 regenerates its asset bundles.

**Before the fixes**, the same script and SQL comparisons caught these losses (log #1 and #6):
- 3 sale orders lost in the downgrade.
- 23 partners lost in the upgrade.

### 5.3 Manual checks before go-live

- [ ] Open recent invoices, refunds and vendor bills: amounts, taxes, payment state.
- [ ] Trial balance and P&L per year (OCA reports) equal the EE XLSX exports.
- [ ] Aged receivable / payable equal the exports.
- [ ] Bank statement lines still reconciled; reconcile a new line with `account_reconcile_oca`.
- [ ] Stock on hand per warehouse.
- [ ] An end-to-end sale → delivery → invoice → payment, and a purchase → receipt → bill.
- [ ] Sale orders show the delivery zone; contacts and orders show the ex-Studio fields with their values.
- [ ] Customers and contacts complete (count + spot checks).
- [ ] Website pages and the shop work on the CE theme.
- [ ] Outgoing and incoming mail; the removed EE mail aliases are replaced or announced.
- [ ] User access rights per group.
- [ ] Old tickets and signed contracts can be found in their new place.

Screenshots of the migrated 19 CE database: `screenshots/` (a sale order with the zone and ex-Studio fields and the tracking message from 18, invoices 2024–2026, a partner with ex-Studio fields, stock on hand).

---

## Custom module port (`northwind_delivery`)

- Version `18.0.1.0.0` → `19.0.1.0.0`. In 19.0, `_sql_constraints` becomes `_code_uniq = models.Constraint(...)`.
- Views, the access CSV and the `sales_team` groups are unchanged in 19.0.
- **No migration script.** The schema is identical, and `models.Constraint` produces the same database name (`delivery_zone_code_uniq`) as the 18.0 `_sql_constraints`. A script would be needed only for a rename (`openupgrade.rename_fields` / `rename_models` in `migrations/19.0.1.0.0/pre-migration.py`).
- `northwind_custom` (the ex-Studio module) is ported the same way and also needs no script.

## Assumptions

- Demo and trial data only. The source DB is a local Odoo 18.0 EE database with demo data (`odoo-18-jk`), seeded with `scripts/seed_18_ee.py`: 2024–2025 history, refunds, bills, reconciled bank lines, done pickings, Studio fields and zones.
- **Scale:** the demo has 4 Studio fields, 2 edited views and 23 tickets; Northwind has 14 fields, 6 views and about 2,500 tickets. The same scripts apply. The export already writes every Studio field definition and view XML, so moving 14 fields and 6 views into `northwind_custom` is the same mechanical work (estimated 1–2 h), and `verify_protect` checks every Studio field whatever the count. The ticket export loops over all tickets and writes attachments to disk, so 2,500 tickets should take minutes. For about 40,000 invoices, see the downtime estimate (2.4).
- **Website theme:** the demo site uses the Community `theme_default`, so the theme step (runbook section 3b) is written but not rehearsed.
- Local sources: 18.0 EE (revision `5f96f15bf6`), 18.0 CE (`e7ec50602`), 19.0 CE (`d6a1b959ce`), OCA/OpenUpgrade 19.0 (`e891804`), openupgradelib 3.13.7, PostgreSQL 16, Python 3.12.
- Ports: 18 CE on 8071 and 19 CE on 8070 during validation (8069 was used by the EE server). `validate.py` takes the URLs as arguments.
- The final migrated DB is also loaded as `odoo-19-jk`.

## Tools used

- Odoo and OCA source code, read directly (uninstall, `_process_end`, OpenUpgrade framework patches, the coverage file).
- OCA GitHub, to check the 19.0 ports of the replacement modules.
- **AI:** Claude (Anthropic), through Claude Code. It wrote and ran the scripts, investigated the errors in the source code, and drafted these documents. I reviewed the results and can explain each step.

## Not finished / next steps

- Import scripts for Helpdesk → `helpdesk_mgmt` and Documents → `dms`. Exports exist; imports not written.
- The OCA replacement apps are not installed on the migrated DB, and the EE XLSX reports have not been reconciled against OCA report output.
- Path A has not been tried: it needs the Odoo upgrade service and the real subscription.
- `l10n_us`, `l10n_us_account` and `account_check_printing` have no OpenUpgrade coverage status; their changes have not been reviewed one by one.
- Timings come from a small demo DB. Real timings for about 40,000 invoices need a rehearsal on a production copy.
- Screenshots only, no screen recording.
- The Avatax replacement for US sales tax is an open business decision.
