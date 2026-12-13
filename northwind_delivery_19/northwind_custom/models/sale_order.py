from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    # names kept from Studio so the existing columns and data are reused as is
    x_studio_customer_po = fields.Char("Customer PO")
    x_studio_rush_order = fields.Boolean("Rush Order")
