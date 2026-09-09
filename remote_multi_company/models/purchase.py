# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import uuid
from odoo import api, fields, models, _
from odoo.exceptions import UserError

import logging

_logger = logging.getLogger(__name__)


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    # 🚨 `access_token` НЕ се дефинира тук от 19.0 нататък: ядрото на 19 вече
    # слага `purchase.order` под `portal.mixin`, който носи същото поле
    # (`addons/portal/models/portal_mixin.py:16`). В 11.0, откъдето тръгва
    # модулът, поръчката не беше portal-ска и полето трябваше да е наше.
    # Методът обаче ОСТАВА — `document.order.remote.view` го вика ПО RPC върху
    # отдалечения (11.0) запис, а при 19↔19 върху локалния.
    def _get_default_access_token(self):
        return str(uuid.uuid4())

    remote_database = fields.Char(
        'Remote database', copy=False,
        help='Data for remote database in format <server>:<database>:<model>,<id>')

    def purchase_order_export_to_sale(self, company_id=False):
        if not (self.env.user.company_id.remote_user
                and self.env.user.company_id.remote_password
                and self.env.user.company_id.remote_database):
            raise UserError("Remote access is not configured")
        remote = self.env.user.company_id.remote_access()
        if remote:
            for record in self:
                addr = False
                if not company_id:
                    company_id = remote.env.user.company_id.ids
                    company_vat = record.company_id.remote_company
                    if company_vat:
                        company_id = remote.env['res.company'].search(args=[
                            ('vat', '=', company_vat)
                        ])

                partner_id = remote.env['res.partner'].search(args=[
                    ('is_company', '=', True),
                    ('supplier', '=', True),
                    ("vat", "=", record.company_id.partner_id.vat)
                ])
                if len(partner_id) > 0:
                    partner_id = partner_id[0]
                if partner_id:
                    partner_id = remote.env['res.partner'].browse(partner_id)
                    addr = partner_id.address_get(['delivery', 'invoice'])
                    # _logger.info("ADDRESS %s" % addr)
                if not partner_id:
                    continue
                fiscal_position_id = remote.env['account.fiscal.position']. \
                    get_fiscal_position(partner_id.id, addr and addr['delivery'])
                # _logger.info("FISCAL POSITION %s" % fiscal_position_id)
                property_product_pricelist = partner_id.property_product_pricelist
                property_payment_term_id = partner_id.property_payment_term_id
                Sale = remote.env['sale.order']
                sale_order_id = Sale.create({
                    'partner_id': partner_id.id,
                    'partner_contact_id': next((child.id for child in partner_id.child_ids if
                                                child.type in ['delivery', 'contact', 'other', 'department', 'private',
                                                               'invocie', 'office']), False),
                    # partner_id.child_ids and partner_id.child_ids[0].id,
                    'pricelist_id': property_product_pricelist and property_product_pricelist.id or False,
                    'payment_term_id': property_payment_term_id and property_payment_term_id.id or False,
                    'partner_invoice_id': addr and addr['invoice'],
                    'partner_shipping_id': addr and addr['delivery'],
                    'fiscal_position_id': fiscal_position_id,
                    'date_order': record.date_order,
                    'client_order_ref': record.name,
                    'company_id': company_id[0],
                })
                sale_order_id = Sale.browse(sale_order_id)
                # _logger.info("Sale Order %s" % sale_order_id)
                record.partner_ref = sale_order_id.name

                ImportSale = remote.env['sale.order.import.purchase']
                wiz_import_sale_id = ImportSale.create({
                    'sale_order_id': sale_order_id.id,
                    'import_purchase_order_name': record.name,
                })
                sale_import_id = ImportSale.browse(wiz_import_sale_id)
                sale_import_id.import_purchase_order()
