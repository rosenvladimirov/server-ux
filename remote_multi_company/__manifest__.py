# Copyright 2022 Rosen Vladimirov, BioPrint Ltd.
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

{
    'name': 'Remote Multi Company',
    'summary': """
        Use partners and product from remote system""",
    'version': '11.0.2.0.0',
    'license': 'AGPL-3',
    'author': 'Rosen Vladimirov, BioPrint Ltd.,Odoo Community Association (OCA)',
    'website': 'https://github.com/rosenvladimirov/server-ux',
    'external_dependencies': {
        'python': [
            'odoorpc'
        ],
    },
    'depends': [
        'base',
        'product',
        'product_variant_default_code',
        'product_variant_configurator',
        'stock',
        'purchase',
        'sale',
        'sale_only_company',
        'purchase_only_company',
        'purchase_date_planned_manual',
        'stock_picking_buttons',
        'stock_putaway_product',
    ],
    'data': [
        'views/res_company_view.xml',
        'views/product_template_views.xml',
        'views/purchase_views.xml',
        'views/sale_views.xml',
        'wizard/purchase_import_wizard.xml',
        'wizard/sale_import_wizard.xml',
        'wizard/stock_import_picking.xml',
        'views/stock_picking_views.xml'
    ],
    'demo': [
    ],
}
