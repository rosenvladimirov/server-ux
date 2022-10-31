# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _

import logging

_logger = logging.getLogger(__name__)


class CompareDatabasesWizard(models.TransientModel):
    _name = "wiz.compare.databases"
    _description = 'Compare database wizard'

    date_from = fields.Date('From date', required=True)
    date_to = fields.Date('To date', required=True)

    @api.multi
    def action_compare(self):
        for record in self:
            values = self.env['report.compare.accounts'].default_get([])
            values['date_from'] = record.date_from
            values['date_to'] = record.date_to
            res = self.env['report.compare.accounts'].create(values)
            res.collect_compare_data()
            action = self.env.ref('compare_databases.report_compare_accounts_xls').read()[0]
            # _logger.info("ACTION %s" % action['context'])
            action['context'] = {
                'active_model': 'report.compare.accounts',
                'active_ids': res.ids,
            }
            return action
