# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    remote_database = fields.Char('Remote database',
                                  help='Data for remote database in format <server>:<database>:<model>,<ip>')
