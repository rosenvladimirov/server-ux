# coding: utf-8
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from itertools import groupby

from odoo import models, fields, api, _, SUPERUSER_ID

import logging
_logger = logging.getLogger(__name__)


class RemoteMultiCompanyPurchaseImport(models.TransientModel):
    _name = 'purchase.order.import.sale'
    _description = 'Import From Sale Order Line'

    import_sale_order_name = fields.Char('From SO', required=True)
    purchase_id = fields.Many2one('purchase.order', 'Purchase order')
    group_by_product = fields.Boolean('Group By product', default=True)

    @api.one
    def get_sale_orders(self):
        sale_orders = False
        if not (self.env.user.company_id.remote_user
                and self.env.user.company_id.remote_password
                and self.env.user.company_id.remote_database):
            raise UserWarning("Remote access is not configured")
        remote = self.env.user.company_id.remote_access()
        if remote:
            res_remote = remote.env['sale.order'].search(args=[("name", "=", self.import_sale_order_name)])
            if res_remote:
                sale_orders = remote.env['sale.order'].browse(res_remote)
            else:
                raise UserWarning("Sale order %s not found" % self.import_sale_order_name)
        return sale_orders, remote

    @api.one
    def get_product_id(self, remote, product_id):
        return remote.env['product.product'].browse(product_id.id)

    @api.multi
    def import_sale_order(self):
        """ Add package, multiplied by quantity in piking line """
        # purchase_order_id = self._context['active_id']
        purchase_id = exist_order = False
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url').split("//")[1]

        if self.purchase_id:
            purchase_id = self.purchase_id
            exist_order = True

        if not purchase_id and self._context.get('active_model') == 'purchase.order':
            purchase_id = self.env['purchase.order'].browse(self._context['active_ids'])
            if len(purchase_id.ids) > 1:
                purchase_id = purchase_id[0]
            if purchase_id:
                exist_order = True

        sale_order_ids = []
        if not (self.env.user.company_id.remote_user
                and self.env.user.company_id.remote_password
                and self.env.user.company_id.remote_database):
            raise UserWarning("Remote access is not configured")
        remote = self.env.user.company_id.remote_access()
        if remote:
            res_remote = remote.env['sale.order'].search(args=[("name", "=", self.import_sale_order_name)])
            if res_remote:
                sale_order_ids = remote.env['sale.order'].browse(res_remote)
            else:
                raise UserWarning("Sale order %s not found" % self.import_sale_order_name)

        if sale_order_ids:
            purchase_id.origin = ", ".join([x.name for x in sale_order_ids])
            for sale_order_id in sale_order_ids:
                vat = remote.env['res.partner'].browse(sale_order_id.partner_id.id).vat

                if not exist_order and vat:
                    partner_id = self.env['res.partner'].search([
                        ("vat", "=", vat)
                    ])
                    # _logger.info("PARTNERS %s:%s:%s" % (partner_id, record.company_id.partner_id.vat, record.company_id.partner_id.name))
                    if len(partner_id) > 0:
                        partner_id = partner_id[0]
                    if not partner_id:
                        continue
                    fiscal_position_id = self.env['account.fiscal.position'].get_fiscal_position(partner_id.id)
                    # _logger.info("FISCAL POSITION %s" % fiscal_position_id)
                    purchase_id = self.env['purchase.order'].create({
                        'partner_id': partner_id.id,
                        'partner_contact_id': partner_id.child_ids and partner_id.child_ids[0].id,
                        'date_order': sale_order_id.confirmation_date,
                        'fiscal_position_id': fiscal_position_id,
                        'payment_term_id': partner_id.property_supplier_payment_term_id.id,
                        'currency_id': partner_id.property_purchase_currency_id.id,
                    })
                    exist_order = True

                if not purchase_id:
                    continue
                for line in sale_order_id.order_line:
                    remote_product_id = line.product_id
                    _logger.info("PRODUCT %s" % remote_product_id.ids)
                    if remote_product_id.default_code or self.env.user.company_id.remote_database == self.env.cr.dbname:
                        remote_database = "%s:%s:%s,%s" % (remote._host,
                                                           self.env.user.company_id.remote_database,
                                                           sale_order_id._name,
                                                           sale_order_id.id)
                        if self.env.user.company_id.remote_database == self.env.cr.dbname:
                            product_id = self.env['product.product'].browse(remote_product_id.ids)
                        else:
                            product_id = self.env['product.product']. \
                                search([('default_code', '=', remote_product_id.default_code)], limit=1)
                        if product_id:
                            product_lang = product_id.with_context(
                                lang=purchase_id.partner_id.lang,
                                partner_id=purchase_id.partner_id.id,
                            )
                            name = product_lang.display_name
                            if product_lang.description_purchase:
                                name += '\n' + product_lang.description_purchase

                            # qty = uom_id._compute_quantity(line.product_uom_qty, uom_id)
                            fpos = purchase_id.fiscal_position_id
                            if self.env.uid == SUPERUSER_ID:
                                company_id = purchase_id.company_id.id
                                _logger.info("FPOS %s:%s" % (company_id, fpos))
                                taxes_id = fpos.map_tax(product_id.supplier_taxes_id.
                                                        filtered(lambda r: r.company_id.id == company_id))
                            else:
                                taxes_id = fpos.map_tax(product_id.supplier_taxes_id)
                            # _logger.info("FISCAL POSITION %s:%s" % (fpos, taxes_id))
                            new_line = self.env['purchase.order.line'].create({
                                'product_id': product_id.id,
                                'name': product_id.name,
                                'order_id': purchase_id.id,
                                'discount': line.discount,
                                'date_planned': fields.Date.today(),
                                'product_uom': product_id.uom_po_id.id,
                                'product_qty': line.product_uom_qty,
                                'taxes_id': [(6, False, taxes_id.ids)],
                                'price_unit': line.price_unit * (1 - line.discount / 100),
                                'remote_database': remote_database,
                                'date_confirmed': sale_order_id.confirmation_date,
                            })
                            # purchase_id.order_line += new_line
                            remote_database = "%s:%s:%s,%s" % (base_url,
                                                               self._cr.dbname,
                                                               new_line._name,
                                                               new_line.id)
                            line.remote_database = remote_database
                if self.group_by_product:
                    order_line = self.env['purchase.order.line']
                    for product_id, lines in groupby(purchase_id.order_line.sorted(lambda r: r.product_id.id),
                                                     lambda r: r.product_id):
                        group_line = list(lines)
                        new_line = group_line[0].copy()
                        new_line.product_qty = sum([x.product_qty for x in group_line])
                        order_line |= new_line
                    purchase_id.order_line = order_line
                if purchase_id.order_line.filtered(lambda r: r.remote_database):
                    remote_database = "%s:%s:%s,%s" % (base_url,
                                                       self._cr.dbname,
                                                       purchase_id._name,
                                                       purchase_id.id)
                    sale_order_id.remote_database = remote_database
        return {'type': 'ir.actions.act_window_close'}
