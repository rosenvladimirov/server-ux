# Copyright 2022 Rosen Vladimirov, BioPrint Ltd.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    'name': 'Compare Databases',
    'summary': """
        Compare records in two databases""",
    'version': '11.0.1.0.0',
    'license': 'AGPL-3',
    'author': 'Rosen Vladimirov, BioPrint Ltd.,Odoo Community Association (OCA)',
    'website': 'https://github.com/rosenvladimirov/server-ux',
    'external_dependencies': {
        'python': [
            'odoorpc'
        ],
    },
    'conflicts': [
        'remote_multi_company',
    ],
    'depends': [
        'account',
        'stock',
        'report_xlsx',
    ],
    'data': [
        'views/res_company_view.xml',
        'report/compare_databases.xml',
        'wizards/compare_databases.xml'
    ],
    'demo': [
    ],
}
