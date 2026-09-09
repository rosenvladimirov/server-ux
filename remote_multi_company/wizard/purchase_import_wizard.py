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
    migrate_only = fields.Boolean('Migrate')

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

    def get_product_id(self, remote, product_id):
        return remote.env['product.product'].browse(product_id.id)

    def import_sale_order(self):
        purchase_id = exist_order = False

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
                res_id = self.env['ir.model.data'].search(
                    [
                        ('name', '=', f'source_sale_order_{sale_order_id.id}'),
                        ('model', '=', 'sale.order')
                    ]
                )
                if res_id:
                    purchase_id = self.env['purchase.order'].browse(res_id.res_id)
                    self.purchase_id = purchase_id
                    exist_order = True

                remote_partner_id = remote.env['res.partner'].browse(sale_order_id.partner_id.id)
                res_id = self.env['ir.model.data'].search(
                    [
                        ('name', '=', f'source_res_partner_{remote_partner_id.id}'),
                        ('model', '=', 'res.partner')
                    ]
                )
                if res_id:
                    partner_id = self.env['res.partner'].browse(res_id.res_id)
                else:
                    partner_id = self.env['res.partner'].search([
                        ("vat", "=", remote_partner_id.vat)
                    ])

                if len(partner_id) > 0:
                    partner_id = partner_id[0]

                if not partner_id and purchase_id:
                    partner_id = purchase_id.partner_id

                if not partner_id:
                    continue

                if not exist_order:
                    fiscal_position_id = self.env['account.fiscal.position']._get_fiscal_position(partner_id.id)
                    purchase_id = self.env['purchase.order'].create({
                        'partner_id': partner_id.id,
                        'date_order': sale_order_id.confirmation_date,
                        'fiscal_position_id': fiscal_position_id,
                        'payment_term_id': partner_id.property_supplier_payment_term_id.id,
                        'currency_id': partner_id.property_purchase_currency_id.id,
                    })

                if not purchase_id:
                    continue

                for line in sale_order_id.order_line:
                    remote_product_id = line.product_id
                    res_id = self.env['ir.model.data'].search(
                        [
                            ('name', '=', f'source_product_product_{line.id}'),
                            ('model', '=', 'product.product')
                        ]
                    )
                    if res_id:
                        product_id = self.env['product.product'].browse(res_id.res_id)
                    else:
                        product_id = False
                    res_id = self.env['ir.model.data'].search(
                        [
                            ('name', '=', f'source_sale_order_line_{line.id}'),
                            ('model', '=', 'sale.order.line')
                        ]
                    )
                    if res_id:
                        new_line = self.env['purchase.order.line'].browse(res_id.res_id)
                    else:
                        new_line = False

                    # _logger.info("PRODUCT %s" % remote_product_id.ids)
                    if not new_line:
                        if not product_id and remote_product_id.default_code:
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
                                # _logger.info("FPOS %s:%s" % (company_id, fpos))
                                taxes_id = fpos.map_tax(product_id.supplier_taxes_id.
                                                        filtered(lambda r: r.company_id.id == company_id))
                            else:
                                taxes_id = fpos.map_tax(product_id.supplier_taxes_id)
                            # _logger.info("FISCAL POSITION %s:%s" % (fpos, taxes_id))
                            new_line = self.env['purchase.order.line'].create({
                                'product_id': product_id.id,
                                'name': product_id.name,
                                'order_id': purchase_id.id,
                                'date_planned': fields.Date.today(),
                                'product_uom': product_id.uom_po_id.id,
                                'product_qty': line.product_uom_qty,
                                'taxes_id': [(6, False, taxes_id.ids)],
                                'price_unit': line.price_unit * (1 - line.discount / 100),
                            })
                            self.env['ir.model.data'].create({
                                'name': f'source_sale_order_line_{line.id}',
                                'model': 'sale.order.line',
                                'module': 'remote_multi_company',
                                'res_id': new_line.id,
                            })

                if self.group_by_product:
                    order_line = self.env['purchase.order.line']
                    for product_id, lines in groupby(purchase_id.order_line.sorted(lambda r: r.product_id.id),
                                                     lambda r: r.product_id):
                        group_line = list(lines)
                        new_line = group_line[0].copy()
                        new_line.product_qty = sum([x.product_qty for x in group_line])
                        order_line |= new_line
                    purchase_id.order_line = order_line

        return {'type': 'ir.actions.act_window_close'}
