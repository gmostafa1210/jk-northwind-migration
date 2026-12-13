from odoo import fields, models


class DeliveryZone(models.Model):
    _name = "delivery.zone"
    _description = "Delivery Zone"
    _order = "code"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)

    # 19.0: models.Constraint replaces _sql_constraints. The database name stays
    # "delivery_zone_code_uniq", the same as in 18.0, so no migration script is needed.
    _code_uniq = models.Constraint("unique(code)", "The delivery zone code must be unique.")
