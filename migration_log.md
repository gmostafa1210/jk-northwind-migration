# Northwind Traders: Migration Log

*Errors hit in Parts 3 and 4 (downgrade on 18, upgrade to 19), with cause, fix and check · 13 December 2026*

*Prepared by Golam Mostafa · gmostafa1210@gmail.com*

This log lists every error and surprise I hit during Parts 3 and 4, with the cause, the fix and how I checked it.
After each fix I reran the whole chain from the golden backup. The final runs are in `logs/run_downgrade.txt` and `logs/run_upgrade.txt`.

| # | Part | Symptom | Cause | Fix | Verified |
|---|---|---|---|---|---|
| 1 | 3 | **3 sale orders, 3 order lines, 3 products, 8 product attributes, 2 quotation template lines, 1 package and 1 journal disappeared** after the Enterprise uninstall (sale orders 43 → 40). No error was logged. | Uninstalling a module deletes every record that one of its xmlids points to, including business records. `helpdesk_sale` owned the 3 orders, `stock_barcode` the products, `product_barcodelookup` the attributes, `account_loans` the journal. | New step `rescue` in `scripts/uninstall_ee.py`. Before any uninstall, it moves the xmlids of Community business models (partners, products, orders, moves, journals, stock and so on) to `__export__`, which module uninstall never processes. 28 records were rescued (`logs/rescue.txt`). | Table counts of the golden backup and the downgraded DB are now equal. |
| 2 | 3 | The Studio fields would be dropped together with `web_studio`. | Studio records belong to `studio_customization`, which depends on `web_studio`. | `northwind_custom` defines the same 4 `x_studio_*` fields in Python and the 2 view edits in XML. The `protect` step archives the Studio copies of the views, so no field shows twice, then installs the module. The fields then have a second xmlid in `northwind_custom`, and uninstall keeps records that another module still owns. | `verify_protect` checks the ownership. After the uninstall all 4 fields and their 22/11/10/10 values are still there. |
| 3 | 3 | `check_ce.py` reported `test_l10n_ch_hr_payroll_account` as an Enterprise module that was not uninstalled. | The module's state is `uninstallable` (it was never installed). The check counted every state except `uninstalled`. | The check now counts only installed and pending states. | `CHECK OK` |
| 4 | 3 | `check_ce.py` reported `/_custom/web.assets_frontend/...` assets as pointing to missing modules. | These paths are the website's own colour and SCSS customizations, stored as attachments. They are not module files. | The check skips `/_custom/` paths. | `CHECK OK` |
| 5 | 4 | `Some modules have inconsistent states, some dependencies may be missing: ['account_accountant', ... 'web_enterprise', ...]`. 41 Enterprise modules were set back to `to install`. | The rows of removed modules stay in `ir_module_module` as `uninstalled`. `openupgrade_framework` patches `update_list()` to install every `uninstalled` auto-install module whose dependencies are installed, without checking that the module's code exists. `web_enterprise` (which depends only on `web`) and the others came back that way. | `scripts/pre_upgrade_19.py` step 1 runs before OpenUpgrade. It sets every `uninstalled` row that has no code on the 19 path to `uninstallable`, the state Odoo itself uses for modules it cannot install. That covered 732 rows. | No inconsistent-state error. Final module states: 108 installed, 0 to install. |
| 6 | 4 | `bad query: DELETE FROM "res_partner" WHERE id IN (32)` ... `violates foreign key constraint "sale_order_partner_invoice_id_fkey"` (10 times). 23 partners and 1 user really were deleted (partners 43 → 20). | `openupgrade_framework` sets `demo = false` on a major upgrade so that the new demo data is not loaded. In this demo-based DB, the base demo partners have xmlids with `noupdate=False`, so at the end of `-u all` Odoo treats them as obsolete and deletes them. The ones still in use fail with the foreign-key error (OpenUpgrade deletes in safe mode); the unused ones are gone. | `pre_upgrade_19.py` step 2 reads the demo file lists of the 18 modules and sets `noupdate=True` on those xmlids (43 rows). A production DB has no demo data, so the step does nothing there. | Partners 43 → 43. No `bad query` errors. |
| 7 | 4 | `OpenUpgrade: chart template False unknown (not yet migrated?)` (twice). | The demo company "My Company (Chicago)" has no chart of accounts. The account and stock_account end-migrations skip that company and log the message. | None needed. The real company (`generic_coa`) is migrated. | Totals, trial balance and payment states match (Part 5). |
| 8 | 4 | 3 records are missing after the upgrade: `base.default_user`, `stock.stock_location_locations_partner` and `website_sale.product_attribute_brand`. | Odoo 19 no longer has these records, and 19.0 / OpenUpgrade remove them on purpose. | None needed. I checked that nothing used them: the user is the archived template user, the location has 0 stock moves, and product attribute lines stay at 8 → 8. | Not part of `validate.py`. Checked with SQL. |
| 9 | 4 | OpenUpgrade coverage: `account_check_printing`, `l10n_us` and `l10n_us_account` have no status in `modules180-190.rst`. | The 19.0 scripts are new and these modules are not reviewed yet. | None in code. Covered only indirectly by Part 5 (account balances and posted totals match). I did not review the module-level changes, for example check printing settings. Mark as **review before go-live**. | `logs/coverage.txt` |

## Tooling errors (not migration errors, listed for completeness)

| Symptom | Cause | Fix |
|---|---|---|
| Seeding: `You need to supply a Lot/Serial number for products [FURN_9001] Flipover.` | The seed script validated a picking of a lot-tracked product. | The seed now skips pickings with tracked products and puts each picking in a savepoint. |
| `odoo-bin server: error: unrecognized parameters: 'shell'` | My shell helper put the connection options before the subcommand. | `run <subcommand> <options>` helper in both drivers. |
| `option --without-demo: since 19.0, invalid boolean value: 'all'` (warning) | The 19 CLI changed this option to a boolean. | Not used by the scripts; seen only in a manual test install. |

## Checked and fine

- No Enterprise theme was installed: the website uses the Community `theme_default`, so no theme switch was needed. `website_enterprise` uninstalled without errors.
- No `database.enterprise_code` or `database.expiration_*` parameter was left (`check_ce.py` step 4).
- No views fail validation on 18 CE or on 19 CE (`check_ce.py` runs `_check_xml` on every active view).
- `northwind_delivery` needs no migration script. In 19.0 `_sql_constraints` becomes `models.Constraint`, and the database constraint name stays `delivery_zone_code_uniq`, so the existing constraint is kept as it is.
