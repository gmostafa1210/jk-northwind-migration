from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    # names kept from Studio so the existing columns and data are reused as is
    x_studio_loyalty_tier = fields.Selection(
        [("bronze", "Bronze"), ("silver", "Silver"), ("gold", "Gold")], string="Loyalty Tier")
    x_studio_customer_since = fields.Date("Customer Since")
