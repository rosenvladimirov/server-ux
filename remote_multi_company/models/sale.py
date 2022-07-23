# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _

import logging
_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    remote_database = fields.Char('Remote database',
                                  help='Data for remote database in format <server>:<database>:<model>,<ip>')

    @api.multi
    def sale_order_export_to_purchase(self):
        if not (self.env.user.company_id.remote_user
                and self.env.user.company_id.remote_password
                and self.env.user.company_id.remote_database):
            raise UserWarning("Remote access is not configured")
        remote = self.env.user.company_id.remote_access()
        if remote:
            for record in self:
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
                    # _logger.info("ADDRESS %s" % addr)
                if not partner_id:
                    continue
                fiscal_position_id = remote.env['account.fiscal.position'].get_fiscal_position(partner_id.id)
                _logger.info("FISCAL POSITION %s" % fiscal_position_id)
                Purchase = remote.env['purchase.order']
                purchase_order_id = Purchase.create({
                    'partner_id': partner_id.id,
                    'partner_contact_id': partner_id.child_ids and partner_id.child_ids[0].id,
                    'date_order': record.date_order,
                    'fiscal_position_id': fiscal_position_id,
                    'payment_term_id': partner_id.property_supplier_payment_term_id.id,
                    'currency_id': partner_id.property_purchase_currency_id.id
                })
                purchase_order_id = Purchase.browse(purchase_order_id)
                # _logger.info("Sale Order %s" % sale_order_id)
                record.client_order_ref = purchase_order_id.name
                record.remote_database = "%s:%s:%s,%s" % (remote._host,
                                                          self.env.user.company_id.remote_database,
                                                          purchase_order_id._name,
                                                          purchase_order_id.id)

                ImportPurchase = remote.env['purchase.order.import.sale']
                wiz_import_purchase_id = ImportPurchase.create({
                    'purchase_id': purchase_order_id.id,
                    'import_sale_order_name': record.name,
                })
                purchase_import_id = ImportPurchase.browse(wiz_import_purchase_id)
                purchase_import_id.import_sale_order()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    remote_database = fields.Char('Remote database',
                                  help='Data for remote database in format <server>:<database>:<model>,<ip>')
