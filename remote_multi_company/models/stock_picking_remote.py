# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class StockPickingRemote(models.Model):
    _name = 'stock.picking.remote'
    _description = 'Stock Picking Remote database'
    _order = 'name desc'

    name = fields.Char(string='Name')
    origin = fields.Char('Source document')
    date = fields.Datetime(string='Creation Date')
    date_done = fields.Datetime(string='Date of transfer')
