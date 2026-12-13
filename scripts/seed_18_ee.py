# Seed the Odoo 18 EE source DB with the test data the assignment asks for.
# Run once, on the EE source DB only, before the golden backup:
#   odoo-bin shell -d odoo-18-jk --addons-path=<18 CE>,<18 EE>,northwind_delivery_18 --no-http < scripts/seed_18_ee.py
# Idempotent enough to rerun: it skips parts that already exist.
from datetime import date

env = env  # noqa: F821  (provided by odoo shell)
ref = env.ref

# 1. Delivery zones on sale orders -------------------------------------------
Zone = env["delivery.zone"]
if not Zone.search_count([]):
    zones = Zone.create([
        {"code": "N", "name": "North"},
        {"code": "S", "name": "South"},
        {"code": "E", "name": "East"},
        {"code": "W", "name": "West"},
    ])
    orders = env["sale.order"].search([], order="id")
    for i, so in enumerate(orders):
        if i % 3 != 2:  # leave every third order without a zone
            so.delivery_zone_id = zones[i % 4]
print("zones:", Zone.search_count([]), "orders with zone:",
      env["sale.order"].search_count([("delivery_zone_id", "!=", False)]))

# 2. Studio fields and view edits, created exactly as Studio does it -----------
# (context studio=True makes web_studio register them under studio_customization)
Fields = env["ir.model.fields"].with_context(studio=True)
studio_fields = [
    ("sale.order", "x_studio_customer_po", "char", "Customer PO", None),
    ("sale.order", "x_studio_rush_order", "boolean", "Rush Order", None),
    ("res.partner", "x_studio_loyalty_tier", "selection", "Loyalty Tier",
     [("bronze", "Bronze"), ("silver", "Silver"), ("gold", "Gold")]),
    ("res.partner", "x_studio_customer_since", "date", "Customer Since", None),
]
for model, name, ttype, label, selection in studio_fields:
    if Fields.search_count([("model", "=", model), ("name", "=", name)]):
        continue
    vals = {
        "name": name,
        "model_id": env["ir.model"]._get_id(model),
        "ttype": ttype,
        "field_description": label,
        "state": "manual",
    }
    if selection:
        vals["selection_ids"] = [
            (0, 0, {"value": v, "name": n, "sequence": s}) for s, (v, n) in enumerate(selection)
        ]
    Fields.create(vals)

View = env["ir.ui.view"].with_context(studio=True)
studio_views = [
    ("sale.order", "sale.view_order_form", "Odoo Studio: sale.order.form customization",
     """<data>
  <xpath expr="//field[@name='payment_term_id']" position="after">
    <field name="x_studio_customer_po"/>
    <field name="x_studio_rush_order"/>
  </xpath>
</data>"""),
    ("res.partner", "base.view_partner_form", "Odoo Studio: res.partner.form customization",
     """<data>
  <xpath expr="//field[@name='category_id']" position="after">
    <field name="x_studio_loyalty_tier"/>
    <field name="x_studio_customer_since"/>
  </xpath>
</data>"""),
]
for model, parent, name, arch in studio_views:
    if View.search_count([("name", "=", name)]):
        continue
    View.create({
        "name": name, "type": "form", "model": model, "mode": "extension",
        "inherit_id": ref(parent).id, "priority": 99, "arch": arch,
    })

# values for the Studio fields
for i, so in enumerate(env["sale.order"].search([], order="id")):
    if not so.x_studio_customer_po and i % 2 == 0:
        so.write({"x_studio_customer_po": "PO-%05d" % (1000 + i), "x_studio_rush_order": i % 4 == 0})
tiers = ["bronze", "silver", "gold"]
for i, p in enumerate(env["res.partner"].search([("is_company", "=", True)], order="id")):
    if not p.x_studio_loyalty_tier:
        p.write({"x_studio_loyalty_tier": tiers[i % 3], "x_studio_customer_since": date(2018 + i % 7, 1 + i % 12, 1)})
print("studio xmlids:", env["ir.model.data"].search_count([("module", "=", "studio_customization")]))

# 3. Accounting history over 2024 and 2025 -----------------------------------
Move = env["account.move"]
if not Move.search_count([("invoice_date", "<", "2025-01-01"), ("move_type", "=", "out_invoice")]):
    customers = env["res.partner"].search([("customer_rank", ">", 0), ("is_company", "=", True)], limit=4, order="id")
    vendors = env["res.partner"].search([("supplier_rank", ">", 0), ("is_company", "=", True)], limit=3, order="id")
    products = env["product.product"].search([("sale_ok", "=", True), ("list_price", ">", 0)], limit=5, order="id")

    def inv(move_type, partner, d, lines):
        return Move.create({
            "move_type": move_type, "partner_id": partner.id, "invoice_date": d,
            "invoice_line_ids": [(0, 0, {"product_id": p.id, "quantity": q, "price_unit": pu}) for p, q, pu in lines],
        })

    created = Move
    for year in (2024, 2025):
        for m in (2, 5, 8, 11):
            c = customers[m % len(customers)]
            created |= inv("out_invoice", c, date(year, m, 10),
                           [(products[m % 5], 2 + m % 3, 150.0 * (1 + m % 4)), (products[(m + 1) % 5], 1, 480.0)])
        created |= inv("out_refund", customers[0], date(year, 9, 15), [(products[0], 1, 150.0)])
        for m in (3, 9):
            created |= inv("in_invoice", vendors[m % len(vendors)], date(year, m, 5),
                           [(products[2], 10, 40.0 + year % 10)])
        created |= inv("in_refund", vendors[0], date(year, 10, 1), [(products[2], 1, 45.0)])
    created.action_post()
    print("historical moves posted:", len(created))

    # 4. Bank statement lines reconciled through the EE reconciliation widget --
    bank = env["account.journal"].search([("type", "=", "bank")], limit=1)
    to_pay = created.filtered(lambda m: m.move_type == "out_invoice").sorted("invoice_date")[:6]
    for move in to_pay:
        st_line = env["account.bank.statement.line"].create({
            "journal_id": bank.id, "date": move.invoice_date.replace(day=25),
            "payment_ref": move.name, "partner_id": move.partner_id.id, "amount": move.amount_total,
        })
        wizard = env["bank.rec.widget"].with_context(default_st_line_id=st_line.id).new({})
        wizard._action_add_new_amls(move.line_ids.filtered(lambda l: l.account_type == "asset_receivable"))
        wizard._action_validate()
    print("reconciled statement lines:", env["account.bank.statement.line"].search_count([("is_reconciled", "=", True)]))

# 5. Done stock moves ----------------------------------------------------------
pickings = env["stock.picking"].search([("state", "=", "assigned")], order="id").filtered(
    lambda p: all(t == "none" for t in p.move_ids.product_id.mapped("tracking")))[:12]
for picking in pickings:
    try:
        with env.cr.savepoint():
            for move in picking.move_ids:
                move.quantity = move.product_uom_qty
            picking.move_ids.picked = True
            res = picking.with_context(skip_backorder=True, skip_sms=True).button_validate()
            if isinstance(res, dict):
                raise ValueError(res.get("res_model"))
    except Exception as e:  # noqa: BLE001  keep seeding the rest
        print("picking skipped:", picking.name, e)
print("done pickings:", env["stock.picking"].search_count([("state", "=", "done")]))

env.cr.commit()
print("SEED OK")
