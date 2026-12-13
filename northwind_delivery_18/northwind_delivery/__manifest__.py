{
    "name": "Northwind Delivery Zones",
    "summary": "Delivery zone on sale orders",
    "version": "18.0.1.0.0",
    "category": "Sales",
    "author": "Northwind",
    "license": "LGPL-3",
    "depends": ["sale_management"],
    "data": [
        "security/ir.model.access.csv",
        "views/delivery_zone_views.xml",
        "views/sale_order_views.xml",
    ],
    "installable": True,
}
