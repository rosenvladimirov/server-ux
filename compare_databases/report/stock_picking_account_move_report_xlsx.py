# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
from odoo import models
from odoo.tools import float_round

_logger = logging.getLogger(__name__)


class ReportCompareAccountMoveXlsx(models.TransientModel):
    _name = 'report.sp_acc.report_compare_accounts_xlsx'
    _inherit = 'report.report_xlsx.abstract'

    def _get_objs_for_report(self, docids, data):
        return self.env['report.compare.accounts'].browse(docids)

    def _get_ws_params(self, wb, data, objects):

        report_compare_accounts_template = {
            '1_account_id': {
                'header': {
                    'value': 'Account move',
                },
                'data': {
                    'value': self._render('account_id'),
                },
                'width': 36,
            },
            '2_stock_id': {
                'header': {
                    'value': 'Stock move',
                },
                'data': {
                    'value': self._render('stock_id'),
                },
                'width': 36,
            },
            '3_picking_id': {
                'header': {
                    'value': 'Stock picking',
                },
                'data': {
                    'value': self._render('picking_id'),
                },
                'width': 36,
            },
            '4_remote_account_id': {
                'header': {
                    'value': 'Remote account move',
                },
                'data': {
                    'value': self._render('remote_account_id'),
                },
                'width': 36,
            },
            '5_remote_stock_id': {
                'header': {
                    'value': 'Remote stock move',
                },
                'data': {
                    'value': self._render('remote_stock_id'),
                },
                'width': 36,
            },
            '6_remote_picking_id': {
                'header': {
                    'value': 'Remote stock picking',
                },
                'data': {
                    'value': self._render('remote_picking_id'),
                },
                'width': 10,
            },
            '7_remote_account_code': {
                'header': {
                    'value': 'Remote account',
                },
                'data': {
                    'value': self._render('remote_account_code'),
                },
                'width': 10,
            },
            '8_date': {
                'header': {
                    'value': 'Date',
                },
                'data': {
                    'value': self._render('date'),
                },
                'width': 10,
            },
            '9_remote_date': {
                'header': {
                    'value': 'Remote date',
                },
                'data': {
                    'value': self._render('remote_date'),
                },
                'width': 10,
            },
        }

        ws_params = {
            'ws_name': 'Manufacture material consumption',
            'generate_ws_method': '_report_compare_accounts',
            'title': 'Mrp Production Variant Report',
            'wanted_list': [k for k in sorted(
                report_compare_accounts_template.keys())],
            'col_specs': report_compare_accounts_template,
        }
        return [ws_params]

    def _report_compare_accounts(self, wb, ws, ws_params, data, objects):

        ws.set_portrait()
        ws.fit_to_pages(1, 0)
        ws.set_header(self.xls_headers['standard'])
        ws.set_footer(self.xls_footers['standard'])

        self._set_column_width(ws, ws_params)

        row_pos = 0
        row_pos = self._write_ws_title(ws, row_pos, ws_params, True)

        for o in objects:
            ws.write_row(row_pos, 0, ['Date From', 'Date to'])
            row_pos += 1
            ws.write_row(row_pos, 0, [o.date_from, o.date_to])
            row_pos += 2
            row_pos = self._write_line(ws, row_pos, ws_params, col_specs_section='header')
            ws.freeze_panes(row_pos, 0)

            total = 0.00
            for line in o.compare_line_ids:
                row_pos = self._write_line(
                    ws, row_pos, ws_params, col_specs_section='data',
                    render_space={
                        'account_id': line.account_id.name or '',
                        'stock_id': line.stock_id.name or '',
                        'picking_id': line.picking_id.name or '',
                        'remote_account_id': line.remote_account_id or '',
                        'remote_stock_id': line.remote_stock_id or '',
                        'remote_picking_id': line.remote_picking_id or '',
                        'remote_account_code': line.remote_account_code or '',
                        'date': line.date or '',
                        'remote_date': line.remote_date or '',
                    })
