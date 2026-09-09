# coding: utf-8
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models, api, _


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    remote_user = fields.Char(related='company_id.remote_user')
    remote_password = fields.Char(related='company_id.remote_password')
    remote_database = fields.Selection(related='company_id.remote_database')
    remote_company = fields.Char(related='company_id.remote_company')
