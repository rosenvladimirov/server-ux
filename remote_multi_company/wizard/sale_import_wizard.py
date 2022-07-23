# coding: utf-8
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models, fields, api, _, SUPERUSER_ID

import logging

_logger = logging.getLogger(__name__)


class RemoteMultiCompanyImportPurchase(models.TransientModel):
    _name = 'sale.order.import.purchase'
    _description = 'Import from Purchase Order Line'

    import_purchase_order_name = fields.Char('From PO', required=False)
    sale_order_id = fields.Many2one('sale.order', 'Sale Order')

    @api.one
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

    @api.one
    def get_product_id(self, remote, product_id):
        return remote.env['product.product'].browse(product_id.id)

    @api.multi
    def import_purchase_order(self):
        """ Add package, multiplied by quantity in piking line """
        # sale_order_id = self._context['active_id']
        sale_order_id = False
        if self.sale_order_id:
            sale_order_id = self.sale_order_id

        if not sale_order_id and self._context.get('active_model') == 'sale.order':
            sale_order_id = self.env['sale.order'].browse(self._context['active_ids'])
            if len(sale_order_id.ids) > 1:
                sale_order_id = sale_order_id[0]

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

        if purchase_ids:
            for purchase_id in purchase_ids:
                for line in purchase_id.order_line:
                    remote_product_id = line.product_id
                    _logger.info("PRODUCT IMPORT %s" % remote_product_id.default_code)
                    if remote_product_id.default_code:
                        product_id = self.env['product.product']. \
                            search([('default_code', '=', remote_product_id.default_code)], limit=1)
                        if product_id:
                            name = product_id.name_get()[0][1]
                            if product_id.description_sale:
                                name += '\n' + product_id.description_sale

                            fpos = sale_order_id.fiscal_position_id or sale_order_id.partner_id.property_account_position_id
                            # If company_id is set, always filter taxes by the company
                            taxes = product_id.taxes_id.filtered(
                                lambda r: not sale_order_id.company_id or r.company_id == sale_order_id.company_id)
                            tax_id = fpos.map_tax(taxes, line.product_id,
                                                  sale_order_id.partner_shipping_id) if fpos else taxes

                            new_line = self.env['sale.order.line'].new({
                                'product_id': product_id.id,
                                'name': name,
                                # 'order_id': sale_order_id,
                                'product_uom': product_id.uom_id.id,
                                'product_uom_qty': line.product_qty,
                                'price_unit': line.price_unit,
                                'tax_id': [(6, False, tax_id.ids)],
                                'remote_database': "%s:%s:%s,%s" % (remote._host,
                                                                    self.env.user.company_id.remote_database,
                                                                    purchase_ids._name,
                                                                    purchase_id.id),
                            })
                            sale_order_id.order_line += new_line
        return {'type': 'ir.actions.act_window_close'}
