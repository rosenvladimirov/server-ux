# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    remote_database = fields.Char('Remote database',
                                  help='Data for remote database in format <server>:<database>:<model>,<ip>')
