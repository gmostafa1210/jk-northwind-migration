# Health check of a Community database (18 CE after downgrade, or 19 CE after upgrade).
# Run with ONLY Community + custom addons on the path:
#   odoo-bin shell -d <db> --addons-path=<CE addons>,<custom> --no-http < scripts/check_ce.py
# Prints problems; exits non-zero when any is found. FIX=1 archives broken views and
# deletes leftover EE config parameters (logged one by one).
import os

from odoo.modules.module import get_module_path

env = env  # noqa: F821  (provided by odoo shell)
fix = os.environ.get("FIX") == "1"
problems = []

# 1. modules marked installed whose code is not on the addons path
Module = env["ir.module.module"]
installed = Module.search([("state", "in", ("installed", "to upgrade", "to remove", "to install"))])
missing = [m.name for m in installed if m.name != "studio_customization" and not get_module_path(m.name, display_warning=False)]
if missing:
    problems.append("installed but no code: %s" % missing)
ee = Module.search([("license", "=", "OEEL-1"), ("state", "in", ("installed", "to upgrade", "to remove", "to install"))]).mapped("name")
if ee:
    problems.append("EE modules not uninstalled: %s" % ee)
pending = Module.search([("state", "in", ("to upgrade", "to remove", "to install"))]).mapped("name")
if pending:
    problems.append("modules in pending state: %s" % pending)

# 2. views that no longer validate (field or parent removed with an EE module)
broken = env["ir.ui.view"]
for view in env["ir.ui.view"].with_context(active_test=True).search([]):
    try:
        view._check_xml()
    except Exception as e:  # noqa: BLE001
        broken |= view
        print("  broken view %s (%s, %s): %s" % (view.id, view.xml_id or view.name, view.model, str(e).splitlines()[0][:200]))
if broken:
    if fix:
        broken.write({"active": False})
        print("  archived %d broken views" % len(broken))
    else:
        problems.append("%d broken views" % len(broken))

# 3. models still registered in ir.model whose code is gone
orphans = [m.model for m in env["ir.model"].search([]) if m.model not in env.registry]
if orphans:
    problems.append("ir.model rows without code: %s" % orphans)

# 4. Enterprise license parameters
params = env["ir.config_parameter"].search([("key", "in", ("database.enterprise_code", "database.expiration_date",
                                                           "database.expiration_reason"))])
if params:
    print("  EE params: %s" % params.mapped("key"))
    if fix:
        params.unlink()
    else:
        problems.append("EE config parameters present")

# 5. assets pointing to removed modules
# "/_custom/..." paths are website's customized SCSS stored as attachments, not module files
bad_assets = env["ir.asset"].search([]).filtered(lambda a: a.path and not a.path.startswith("/_custom/") and not get_module_path(a.path.strip("/").split("/")[0], display_warning=False))
if bad_assets:
    problems.append("ir.asset rows for missing modules: %s" % bad_assets.mapped("path"))

# 6. Studio fields kept, with data
for model, name in (("sale.order", "x_studio_customer_po"), ("sale.order", "x_studio_rush_order"),
                    ("res.partner", "x_studio_loyalty_tier"), ("res.partner", "x_studio_customer_since")):
    if name not in env[model]._fields:
        problems.append("Studio field lost: %s.%s" % (model, name))
    else:
        print("  %s.%s: %d records with a value" % (model, name, env[model].with_context(active_test=False).search_count([(name, "!=", False)])))

env.cr.commit()
print("\n".join(["PROBLEM: " + p for p in problems]) or "CHECK OK")
if problems:
    raise SystemExit(1)
