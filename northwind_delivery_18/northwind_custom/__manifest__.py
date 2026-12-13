{
    "name": "Northwind Customizations (ex-Studio)",
    "summary": "Studio fields and view edits kept as code, so Studio can be uninstalled",
    "version": "18.0.1.0.0",
    "category": "Hidden",
    "author": "Northwind",
    "license": "LGPL-3",
    # no dependency on web_studio: this module must survive its uninstall
    "depends": ["sale_management", "contacts"],
    "data": [
        "views/sale_order_views.xml",
        "views/res_partner_views.xml",
    ],
    "installable": True,
}
