# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models, tools, fields, api, _

import logging

_logger = logging.getLogger(__name__)


class ReportCompareByAccountAbstract(models.TransientModel):
    _name = 'report.compare.accounts'
    _description = 'Compare accounts i databases report abstract'

    compare_line_ids = fields.One2many('report.lines.compare.accounts', inverse_name='report_id', string='Report lines')
    date_from = fields.Date('From date')
    date_to = fields.Date('To date')
    company_id = fields.Many2one('res.company', 'Company',
                                 default=lambda self: self.env['res.company']._company_default_get('account.account'))

    def collect_compare_data(self):
        if self.env.user.company_id.product_sync:
            if self.env.user.company_id.remote_user \
                    and self.env.user.company_id.remote_password \
                    and self.env.user.company_id.remote_database:
                remote = self.env.user.company_id.remote_access()
                if remote:
                    accounts = self.env['account.move'].\
                        search([('date', '>=', self.date_from), ('date', '<=', self.date_to)])
                    for line in accounts:
                        if line.stock_move_id:
                            res_remote_id = remote.env['account.move']. \
                                search(args=[('stock_move_id', '=', line.stock_move_id.id)])
                            if not res_remote_id:
                                res_remote_id = remote.env['stock.move']. \
                                    search(args=[('name', '=', line.stock_move_id.name)])
                                if res_remote_id:
                                    res_remote_id = remote.env['account.move'].\
                                        search(args=[('stock_move_id', '=', res_remote_id)])
                            if res_remote_id:
                                res_remote = remote.env['account.move'].browse(res_remote_id)
                                _logger.info("REMOTE %s:%s" % (res_remote, res_remote_id))
                                local_year = fields.Date.from_string(line.date).year
                                remote_year = res_remote.date.year
                                account_code_set = set([])
                                acc_diff = local_year != remote_year
                                account_code = False

                                account_ids = self.env['account.account']
                                for move_line in line.line_ids:
                                    account_ids |= move_line.account_id
                                    account_code_set.update([move_line.account_id.code])
                                for move_line in res_remote.line_ids:
                                    _logger.info("ACCOUNT %s in %s" % (move_line.account_id.code, list(account_code_set)))
                                    if move_line.account_id.code not in list(account_code_set):
                                        acc_diff = True
                                        account_code = move_line.account_id.code
                                        break
                                if acc_diff:
                                    self.env['report.lines.compare.accounts'].create({
                                        'date': line.date,
                                        'remote_date': res_remote.date,
                                        'remote_account_id': res_remote.name,
                                        'remote_stock_id': res_remote.stock_move_id.name,
                                        'remote_picking_id': res_remote.stock_move_id.picking_id.name,
                                        'account_id': line.id,
                                        'stock_id': line.stock_move_id.id,
                                        'picking_id': line.stock_move_id.picking_id.id,
                                        'remote_account_code': account_code or '-'.join(list(account_code_set)),
                                        'report_id': self.id,
                                    })
                            else:
                                account_code_set = set([])
                                account_ids = self.env['account.account']
                                for move_line in line.line_ids:
                                    account_ids |= move_line.account_id
                                    account_code_set.update([move_line.account_id.code])
                                self.env['report.lines.compare.accounts'].create({
                                    'date': line.date,
                                    'remote_date': line.date,
                                    'remote_account_id': 'N/A',
                                    'remote_stock_id': 'N/A',
                                    'remote_picking_id': 'N/A',
                                    'account_id': line.id,
                                    'stock_id': line.stock_move_id.id,
                                    'picking_id': line.stock_move_id.picking_id.id,
                                    'remote_account_code': '-'.join(list(account_code_set)),
                                    'report_id': self.id,
                                })
                    self.invalidate_cache()


class ReportLinesCompareByAccountAbstract(models.TransientModel):
    _name = 'report.lines.compare.accounts'
    _description = 'Compare accounts i databases report abstract'

    report_id = fields.Many2one('report.compare.accounts', string='Report', index=True, ondelete='cascade')
    date = fields.Date('Move date')
    account_id = fields.Many2one('account.move', string='Account move')
    stock_id = fields.Many2one('stock.move', string='Stock move')
    picking_id = fields.Many2one('stock.picking', string='Stock picking')
    # account_code = fields.Char('Account code')
    # debit = fields.Float('Debit')
    # credit = fields.Float('Credit')
    remote_date = fields.Date('Move date')
    remote_account_id = fields.Char('Account code')
    remote_stock_id = fields.Char('Stock move')
    remote_picking_id = fields.Char('Stock picking')
    remote_account_code = fields.Char('Account code')
    # remote_debit = fields.Float('Debit')
    # remote_credit = fields.Float('Credit')

