# Run one step of the Enterprise downgrade on Odoo 18 (EE addons still on the path).
#   STEP=<name> odoo-bin shell -d nw18_down --addons-path=<18 CE>,<18 EE>,<custom> --no-http < scripts/uninstall_ee.py
# One step per run: an uninstall reloads the registry, so the shell env is stale afterwards.
import os

env = env  # noqa: F821  (provided by odoo shell)
step = os.environ["STEP"]
Module = env["ir.module.module"]


def ee_installed():
    return Module.search([("license", "=", "OEEL-1"), ("state", "=", "installed")])


if step == "list":
    print("EE modules installed (%d):" % len(ee_installed()))
    print(",".join(sorted(ee_installed().mapped("name"))))

elif step == "protect":
    # Studio views are re-created as code by northwind_custom; archive the Studio copies
    # first so the forms do not show each field twice while both exist.
    studio_views = env["ir.model.data"].search([("module", "=", "studio_customization"), ("model", "=", "ir.ui.view")])
    env["ir.ui.view"].browse(studio_views.mapped("res_id")).write({"active": False})
    Module.update_list()
    Module.search([("name", "=", "northwind_custom")]).button_immediate_install()

elif step == "rescue":
    # Uninstalling a module deletes every record its xmlids point to, business records
    # included (e.g. helpdesk_sale owns sale orders, product_barcodelookup owns product
    # attributes). Re-own those xmlids under __export__ (like exported records) so the
    # records stay. Only Community business models: EE config/technical data may go.
    business = ["res.partner", "res.partner.bank", "product.template", "product.product",
                "product.attribute", "product.attribute.value", "sale.order", "sale.order.line",
                "sale.order.template", "sale.order.template.line", "purchase.order", "purchase.order.line",
                "account.move", "account.move.line", "account.payment", "account.journal", "account.account",
                "stock.picking", "stock.move", "stock.quant", "stock.quant.package", "stock.lot", "crm.lead"]
    ee = ee_installed().mapped("name")
    data = env["ir.model.data"].search([("module", "in", ee), ("model", "in", business)])
    for d in data:
        print("  rescue %s.%s (%s %s)" % (d.module, d.name, d.model, d.res_id))
        d.write({"module": "__export__", "name": "%s__%s" % (d.module, d.name)})
    env.cr.commit()
    print("RESCUED %d records" % len(data))

elif step == "verify_protect":
    # every Studio field must now also be owned by northwind_custom, or uninstall drops its column
    Data = env["ir.model.data"]
    bad = []
    for d in Data.search([("module", "=", "studio_customization"), ("model", "=", "ir.model.fields")]):
        owners = Data.search([("model", "=", "ir.model.fields"), ("res_id", "=", d.res_id)]).mapped("module")
        field = env["ir.model.fields"].browse(d.res_id)
        print("  %s.%s owned by %s" % (field.model, field.name, owners))
        if "northwind_custom" not in owners:
            bad.append(field.name)
    if bad:
        raise SystemExit("NOT PROTECTED: %s" % bad)
    print("PROTECT OK")

else:
    groups = {
        # 1. apps whose data is lost anyway (exported before)
        "apps": ["helpdesk", "sign", "documents"],
        # 2. EE accounting (journal entries stay in CE `account`)
        "accounting": [m for m in ee_installed().mapped("name") if m.startswith(("account_", "accountant", "l10n_"))],
        # 3. EE website theme / website bridges (the active theme here is CE theme_default)
        "website": [m for m in ee_installed().mapped("name") if m.startswith(("theme_", "website_"))],
        # 4. Studio (its customizations were moved to northwind_custom in step "protect")
        "studio": ["web_studio"],
        # 5. leftover bridges and EE-only technical modules, except the web client
        "leftovers": [m for m in ee_installed().mapped("name") if m != "web_enterprise"],
        # 6. EE web client last
        "web": ["web_enterprise"],
    }
    mods = Module.search([("name", "in", groups[step]), ("state", "=", "installed")])
    print("uninstalling (%s): %s" % (step, ",".join(sorted(mods.mapped("name")))))
    if mods:
        mods.button_immediate_uninstall()
    env.cr.commit()
    print("EE still installed after %s: %d" % (step, len(env["ir.module.module"].search(
        [("license", "=", "OEEL-1"), ("state", "=", "installed")]))))
