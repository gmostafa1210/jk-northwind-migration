from odoo import fields, models


class DeliveryZone(models.Model):
    _name = "delivery.zone"
    _description = "Delivery Zone"
    _order = "code"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)

    _sql_constraints = [
        ("code_uniq", "unique(code)", "The delivery zone code must be unique."),
    ]
