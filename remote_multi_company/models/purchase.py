# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _

import logging
_logger = logging.getLogger(__name__)


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    remote_database = fields.Char('Remote database',
                                  help='Data for remote database in format <server>:<database>:<model>,<ip>')

    @api.multi
    def purchase_order_export_to_sale(self):
        if not (self.env.user.company_id.remote_user
                and self.env.user.company_id.remote_password
                and self.env.user.company_id.remote_database):
            raise UserWarning("Remote access is not configured")
        remote = self.env.user.company_id.remote_access()
        if remote:
            for record in self:
                addr = False
                partner_id = remote.env['res.partner'].search(args=[
                    ('is_company', '=', True),
                    ('supplier', '=', True),
                    ("name", "=", record.partner_id.name)
                ])
                if len(partner_id.ids) > 0:
                    partner_id = partner_id[0]
                if partner_id:
                    addr = partner_id.address_get(['delivery', 'invoice'])
                    _logger.info("ADDRESS %s" % addr)
                Sale = remote.env['sale.order']
                Sale.create({
                    'partner_id': partner_id.id,
                    'partner_contact_id': partner_id.child_ids and partner_id.child_ids[0].id,
                    'pricelist_id': partner_id.property_product_pricelist and partner_id.property_product_pricelist.id or False,
                    'payment_term_id': self.partner_id.property_payment_term_id and partner_id.property_payment_term_id.id or False,
                    'partner_invoice_id': addr and addr['invoice'],
                    'partner_shipping_id': addr and addr['delivery'],
                })
                sale_order_id = Sale.browse(1)
                _logger.info("Sale Order %s" % sale_order_id)
                ImportSale = remote.env['sale.order.import.purchase']
                ImportSale.create({
                    'sale_order_id': sale_order_id.id,
                    'import_purchase_order_name': record.name,
                })
                purchase_import_id = ImportSale.browse(1)
                purchase_import_id.import_purchase_order()
