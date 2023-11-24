# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import uuid
from odoo import api, fields, models, _

import logging


_logger = logging.getLogger(__name__)


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def _get_default_access_token(self):
        return str(uuid.uuid4())

    remote_database = fields.Char('Remote database',
                                  help='Data for remote database in format <server>:<database>:<model>,<ip>')
    access_token = fields.Char('Security Token', copy=False, default=_get_default_access_token)

    @api.multi
    def purchase_order_export_to_sale(self, company_id=False):
        if not (self.env.user.company_id.remote_user
                and self.env.user.company_id.remote_password
                and self.env.user.company_id.remote_database):
            raise UserWarning("Remote access is not configured")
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
                # _logger.info("PARTNERS %s:%s:%s" % (partner_id, record.company_id.partner_id.vat, record.company_id.partner_id.name))
                if len(partner_id) > 0:
                    partner_id = partner_id[0]
                if partner_id:
                    partner_id = remote.env['res.partner'].browse(partner_id)
                    addr = partner_id.address_get(['delivery', 'invoice'])
                    # _logger.info("ADDRESS %s" % addr)
                if not partner_id:
                    continue
                fiscal_position_id = remote.env['account.fiscal.position'].\
                    get_fiscal_position(partner_id.id, addr and addr['delivery'])
                # _logger.info("FISCAL POSITION %s" % fiscal_position_id)
                Sale = remote.env['sale.order']
                sale_order_id = Sale.create({
                    'partner_id': partner_id.id,
                    'partner_contact_id': partner_id.child_ids and partner_id.child_ids[0].id,
                    'pricelist_id': partner_id.property_product_pricelist and partner_id.property_product_pricelist.id or False,
                    'payment_term_id': self.partner_id.property_payment_term_id and partner_id.property_payment_term_id.id or False,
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
                record.remote_database = "%s:%s:%s,%s" % (remote._host,
                                                          self.env.user.company_id.remote_database,
                                                          sale_order_id._name,
                                                          sale_order_id.id)

                ImportSale = remote.env['sale.order.import.purchase']
                wiz_import_sale_id = ImportSale.create({
                    'sale_order_id': sale_order_id.id,
                    'import_purchase_order_name': record.name,
                })
                sale_import_id = ImportSale.browse(wiz_import_sale_id)
                sale_import_id.import_purchase_order()


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    remote_database = fields.Char('Remote database',
                                  help='Data for remote database in format <server>:<database>:<model>,<ip>')
