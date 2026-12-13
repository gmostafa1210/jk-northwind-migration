from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    delivery_zone_id = fields.Many2one("delivery.zone", index=True, tracking=True)
