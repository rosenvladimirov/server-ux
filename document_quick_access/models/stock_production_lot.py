# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class ProductionLot(models.Model):
    _inherit = 'stock.production.lot'

    @api.multi
    def get_formview_id(self, access_uid=None):
        return self.env.ref('stock.view_production_lot_form').id

    @api.multi
    def get_treeview_id(self, access_uid=None):
        return self.env.ref('stock.view_production_lot_tree').id

    @api.multi
    def get_search_id(self, access_uid=None):
        return self.env.ref('stock.search_product_lot_filter').id
