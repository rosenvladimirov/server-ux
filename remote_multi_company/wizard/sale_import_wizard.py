# coding: utf-8
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from itertools import groupby

from odoo import models, fields, api, _, SUPERUSER_ID

import logging

_logger = logging.getLogger(__name__)


class RemoteMultiCompanyImportPurchase(models.TransientModel):
    _name = 'sale.order.import.purchase'
    _description = 'Import from Purchase Order Line'

    import_purchase_order_name = fields.Char('From PO', required=False)
    sale_order_id = fields.Many2one('sale.order', 'Sale Order')
    group_by_product = fields.Boolean('Group By product', default=True)

    def get_purchase_orders(self):
        purchase_ids = False
        if not (self.env.user.company_id.remote_user
                and self.env.user.company_id.remote_password
                and self.env.user.company_id.remote_database):
            raise UserWarning("Remote access is not configured")
        remote = self.env.user.company_id.remote_access()
        if remote:
            res_remote = remote.env['purchase.order'].search(args=[("name", "=", self.import_purchase_order_name)])
            if res_remote:
                purchase_ids = remote.env['purchase.order'].browse(res_remote)
        return purchase_ids, remote

    def get_product_id(self, remote, product_id):
        return remote.env['product.product'].browse(product_id.id)

    def import_purchase_order(self):
        """ Add package, multiplied by quantity in piking line """
        # sale_order_id = self._context['active_id']
        sale_order_id = exist_order = False
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url').split("//")[1]

        purchase_names = []
        partner_ref = []
        if self.sale_order_id:
            sale_order_id = self.sale_order_id
            exist_order = True

        if not sale_order_id and self._context.get('active_model') == 'sale.order':
            sale_order_id = self.env['sale.order'].browse(self._context['active_ids'])
            if len(sale_order_id.ids) > 1:
                sale_order_id = sale_order_id[0]
            if sale_order_id:
                exist_order = True
        if not sale_order_id:
            sale_order_id = self.env['sale.order'].search([('client_order_ref', '=', self.import_purchase_order_name)])
            if sale_order_id:
                exist_order = True

        purchase_ids = []
        if not (self.env.user.company_id.remote_user
                and self.env.user.company_id.remote_password
                and self.env.user.company_id.remote_database):
            raise UserWarning("Remote access is not configured")
        remote = self.env.user.company_id.remote_access()
        if remote:
            res_remote = remote.env['purchase.order'].search(args=[("name", "=", self.import_purchase_order_name)])
            if res_remote:
                purchase_ids = remote.env['purchase.order'].browse(res_remote)

        for purchase_id in purchase_ids:
            vat = remote.env['res.partner'].browse(purchase_id.partner_id.id).vat
            purchase_names.append(purchase_id.name)
            if purchase_id.partner_ref:
                partner_ref.append(purchase_id.partner_ref)
            if not exist_order and vat:
                addr = False
                partner_id = self.env['res.partner'].search([
                    ("vat", "=", vat)
                ])
                # _logger.info("PARTNERS %s:%s:%s" % (partner_id, record.company_id.partner_id.vat, record.company_id.partner_id.name))
                if len(partner_id) > 0:
                    partner_id = partner_id[0]
                if partner_id:
                    addr = partner_id.address_get(['delivery', 'invoice'])
                if not partner_id:
                    continue
                fiscal_position_id = self.env['account.fiscal.position'].\
                    get_fiscal_position(partner_id.id, addr and addr['delivery'])
                sale_order_id = self.env['sale.order'].create({
                    'partner_id': partner_id.id,
                    'partner_contact_id': next((child.id for child in partner_id.child_ids if child.type in ['delivery', 'contact', 'other', 'department', 'private', 'invocie', 'office']), False), # partner_id.child_ids and partner_id.child_ids[0].id,
                    'pricelist_id': partner_id.property_product_pricelist and partner_id.property_product_pricelist.id or False,
                    'payment_term_id': self.partner_id.property_payment_term_id and partner_id.property_payment_term_id.id or False,
                    'partner_invoice_id': addr and addr['invoice'],
                    'partner_shipping_id': addr and addr['delivery'],
                    'fiscal_position_id': fiscal_position_id,
                    'date_order': purchase_id.date_order,
                    'client_order_ref': purchase_id.name,
                })
                exist_order = True

            if not sale_order_id:
                continue
            for line in purchase_id.order_line:
                remote_product_id = line.product_id
                # _logger.info("PRODUCT IMPORT %s" % remote_product_id.default_code)
                if remote_product_id.default_code or self.env.user.company_id.remote_database == self.env.cr.dbname:
                    if self.env.user.company_id.remote_database == self.env.cr.dbname:
                        product_id = remote_product_id
                    else:
                        product_id = self.env['product.product']. \
                            search([('default_code', '=', remote_product_id.default_code)], limit=1)
                    if product_id:
                        name = product_id.display_name
                        if product_id.description_sale:
                            name += '\n' + product_id.description_sale

                        fpos = sale_order_id.fiscal_position_id or sale_order_id.partner_id.property_account_position_id
                        # If company_id is set, always filter taxes by the company
                        taxes = product_id.taxes_id.filtered(
                            lambda r: not sale_order_id.company_id or r.company_id == sale_order_id.company_id)
                        tax_id = fpos.map_tax(taxes, line.product_id,
                                              sale_order_id.partner_shipping_id) if fpos else taxes

                        new_line = self.env['sale.order.line'].create({
                            'product_id': product_id.id,
                            'name': name,
                            'order_id': sale_order_id.id,
                            'product_uom': product_id.uom_id.id,
                            'product_uom_qty': line.product_qty,
                            'price_unit': line.price_unit,
                            'tax_id': [(6, False, tax_id.ids)],
                            'remote_database': "%s:%s:%s,%s" % (remote._host,
                                                                self.env.user.company_id.remote_database,
                                                                purchase_ids._name,
                                                                purchase_id.id),
                        })
                        # sale_order_id.order_line += new_line
                        remote_database = "%s:%s:%s,%s" % (base_url,
                                                           self._cr.dbname,
                                                           new_line._name,
                                                           new_line.id)
                        line.remote_database = remote_database
            if self.group_by_product:
                order_line = self.env['sale.order.line']
                for product_id, lines in groupby(sale_order_id.order_line.sorted(lambda r: r.product_id.id),
                                                 lambda r: r.product_id):
                    group_line = list(lines)
                    new_line = group_line[0].copy()
                    new_line.order_id = sale_order_id
                    new_line.product_uom_qty = sum([x.product_uom_qty for x in group_line])
                    order_line |= new_line
                sale_order_id.order_line = order_line
            sale_order_id.origin = ','.join(purchase_names)
            if partner_ref:
                sale_order_id.client_order_ref = ','.join(partner_ref)
            if sale_order_id.order_line.filtered(lambda r: r.remote_database):
                remote_database = "%s:%s:%s,%s" % (base_url,
                                                   self._cr.dbname,
                                                   sale_order_id._name,
                                                   sale_order_id.id)
                purchase_id.remote_database = remote_database
        return {'type': 'ir.actions.act_window_close'}
