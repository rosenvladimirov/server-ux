# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, tools, _
import logging

_logger = logging.getLogger(__name__)


class ProductTemplate(models.Model):
    _inherit = "product.template"

    remote_product_id = fields.Integer("Remote product ID")
    kanban_state = fields.Selection([
        ('done', 'Green'),
        ('new', 'Red')], string='Kanban State',
        copy=False, default='done', required=True,
        help="A product's kanban state indicates special situations affecting it:\n"
             " * Red indicates is new added from remote\n"
             " * Green indicates the product is ready for use")

    def get_template_values(self, remote, product, categ_id, attribute_line_ids):
        return {
            'remote_product_id': product.id,
            'kanban_state': 'new',
            'name': product.name,
            'default_code': product.default_code,
            'description': product.description,
            'sale_ok': product.sale_ok,
            'purchase_ok': product.purchase_ok,
            'type': product.type,
            'uom_id': product.uom_id.id,
            'uom_po_id': product.uom_po_id.id,
            'volume': product.volume,
            'weight': product.weight,
            'image': product.image,
            'categ_id': categ_id and categ_id[0].id or False,
            # 'no_create_variants': attribute_line_ids and 'no' or False,
            # 'product_variant_ids': variant_vals,
            'attribute_line_ids': [(0, False, {
                'attribute_id': x.id,
                'value_ids': [(6, False, x.value_ids.ids)]}) for x in attribute_line_ids],
            # 'value_ids': [(6, False, [v for v in x.value_ids.ids if v in curr_values[x]])]}) for x in attribute_line_ids]
        }

    @api.model
    def search(self, args, offset=0, limit=None, order=None, count=False):
        res = super(ProductTemplate, self).search(args, offset=offset, limit=limit, order=order, count=count)
        # _logger.info("RES 1 %s" % res)
        if self.env.user.company_id.product_sync and not res and any([x[0] == 'name' for x in args]):
            if self.env.user.company_id.remote_user \
                    and self.env.user.company_id.remote_password \
                    and self.env.user.company_id.remote_database:
                remote = self.env.user.company_id.remote_access()
                if remote:
                    res_remote = remote.env['product.template'].search(args=args,
                                                                       offset=offset,
                                                                       limit=limit,
                                                                       order=order,
                                                                       count=count)
                    if not res_remote:
                        res_remote = remote.env['product.product'].search(args=args,
                                                                          offset=offset,
                                                                          limit=limit,
                                                                          order=order,
                                                                          count=count)
                        products = remote.env['product.product'].browse(res_remote)
                        res_remote_new = set([])
                        for product in products:
                            # product_tmpl_id = self.env['product.template'].search(
                            #     [('name', '=', product.product_tmpl_id.name)])
                            # if not product_tmpl_id:
                            res_remote_new.update([product.product_tmpl_id.id])
                        res_remote = list(res_remote_new)
                        _logger.info('PRODUCT TMPL %s' % res_remote)

                    if res_remote:
                        products = remote.env['product.template'].browse(res_remote)
                        # _logger.info("PRODUCTS %s:%s" % ([x.name for x in products], args))
                        # attribute_value_ids = self.env['product.attribute.value']
                        for product in products.with_context(dict(lang=None)):
                            if not product.active:
                                continue
                            curr_values = {}
                            attribute_line_ids = self.env['product.attribute']
                            for attribute_line in product.attribute_line_ids.with_context(dict(lang=None)):
                                attribute_values = []
                                # _logger.info("attribute_line %s" % attribute_line)
                                attribute_value = remote.env['product.attribute.value'].browse(
                                    attribute_line.value_ids.ids)
                                product_attribute = self.env['product.attribute']. \
                                    search([('name', '=', attribute_line.attribute_id.name)])
                                attribute_attribute = remote.env['product.attribute'].browse(
                                    attribute_line.attribute_id.ids)
                                for value in attribute_value:
                                    curr_value = False
                                    if product_attribute:
                                        curr_value = self.env['product.attribute.value'].with_context(lang=None). \
                                            search(
                                            [('attribute_id', '=', product_attribute[0].id), ('name', '=', value.name)])
                                    if not curr_value:
                                        attribute_values.append((0, False, {'name': value.name,
                                                                            'code': value.code,
                                                                            'description_code': value.description_code,
                                                                            }))
                                    # else:
                                    #     if not curr_values.get(product_attribute):
                                    #         curr_values[product_attribute] = []
                                    #     curr_values[product_attribute] += curr_value.ids
                                    # _logger.info("value %s=>%s:%s" % (value.name, attribute_values, curr_values))
                                if not product_attribute:
                                    attribute_lines = {
                                        'name': attribute_attribute.name,
                                        'value_ids': attribute_values,
                                        'create_variant': True,
                                    }
                                    # _logger.info("attribute_attribute %s" % attribute_lines)
                                    new = self.env['product.attribute'].create(attribute_lines)
                                    attribute_line_ids |= new
                                    # if not curr_values.get(new):
                                    #     curr_values[new] = []
                                    # curr_values[new] += new.value_ids.ids
                                else:
                                    # product_attribute[0].value_ids = [(6, False, curr_values)]
                                    attribute_line_ids |= product_attribute
                                # _logger.info("attribute_attribute %s=>%s" % (attribute_attribute.name, attribute_lines))
                            category = remote.env['product.category'].browse(product.categ_id.ids)
                            categ_id = self.env['product.category'].search(
                                [('complete_name', '=', category.complete_name)])
                            # _logger.info("CATEGORY %s" % categ_id)
                            for val in attribute_line_ids:
                                if not curr_values.get(val):
                                    curr_values[val] = []
                                curr_values[val] += val.value_ids.ids

                            fields = self.get_template_values(remote, product, categ_id, attribute_line_ids)
                            # _logger.info("VALS %s" % fields)
                            new = self.create(fields)
                            product_lang = remote.env['product.template'].browse(product.ids)
                            new.name = product_lang.with_context(lang=self.env.user.lang).name
                            res |= new
        return res
