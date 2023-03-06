# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.multi
    def get_formview_id(self, access_uid=None):
        return self.env.ref('product.product_normal_form_view').id

    @api.multi
    def get_treeview_id(self, access_uid=None):
        return self.env.ref('product.product_product_tree_view').id
