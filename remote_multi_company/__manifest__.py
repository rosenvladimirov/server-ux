# Copyright 2022 Rosen Vladimirov, BioPrint Ltd.
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

{
    'name': 'Remote Multi Company',
    'summary': """
        * Use partners and product from remote system.
        * Use pickings from remote system. 
        * Migrate database with any version.""",
    'version': '19.0.3.1.0',
    'license': 'AGPL-3',
    'author': 'Rosen Vladimirov, BioPrint Ltd.,Odoo Community Association (OCA)',
    'website': 'https://github.com/OCA/server-ux',
    'external_dependencies': {
        'python': [
            'odoorpc'
        ],
    },
    'depends': [
        'base',
        'product',
        'stock',
        'purchase',
        'sale',
        'product_variant_create',
    ],
    'data': [
        'data/base_migrate_import_data.xml',
        'security/ir.model.access.csv',
        'views/res_company_view.xml',
        # ⛔ 'views/product_template_views.xml' — НЕ се зарежда в 19.
        # Две независими причини, всяка сама по себе си фатална при -i:
        #   1. реферира product.template.kanban_state — полето не идва нито
        #      от ядрото на 19, нито от models/product_template.py (който
        #      също е закоментиран в models/__init__.py още от 16);
        #   2. xpath //div[hasclass('oe_kanban_details')] — този клас не се
        #      среща в product.product_template_kanban_view на 19 (0 пъти).
        # Файлът е оставен в дървото — недовършена идея от 16, не боклук.
        'wizard/purchase_import_wizard.xml',
        'wizard/sale_import_wizard.xml',
        'wizard/sale_export_wizard.xml',
        'wizard/stock_import_picking.xml',
        'wizard/product_import_wizard.xml',
        'wizard/view_remote_document.xml',
        'views/purchase_views.xml',
        'views/sale_views.xml',
        # 'views/stock_picking_views.xml'
    ],
    'demo': [
    ],
}
