# coding: utf-8
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models, fields, api, _, Command

import logging

_logger = logging.getLogger(__name__)


class StockPickingRemoteImport(models.TransientModel):
    _name = 'stock.picking.remote.import'
    _description = 'Get for remote picking data'

    import_picking_name = fields.Char('From picking',
                                      help='Remote picking name, '
                                           'if use separator need to select more from one picking')
    # 🚨 вторият позиционен аргумент на Many2many е `relation` (името на
    # SQL таблицата), а не етикет — 'From pickings' се превръщаше в име
    # на таблица с интервал и главна буква
    picking_ids = fields.Many2many('stock.picking', string='From pickings')
    add_new_rows = fields.Boolean('Adding new rows')
    migrate_only = fields.Boolean('Migrate')

    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if not res.get('picking_ids') \
                and self._context.get('active_model') == 'stock.picking' \
                and self._context.get('active_ids'):
            res['picking_ids'] = [Command.set(self._context.get('active_ids'))]
        return res

    def _lot_id(self, remote_move_line, remote, product_id):
        lot_id = False
        if remote_move_line.lot_id:
            remote_lot_name_id = remote.env['stock.production.lot']. \
                browse(remote_move_line.lot_id.id)
            lot_id = self.env['stock.lot'].search([
                ('product_id', '=', product_id.id),
                ('name', '=', remote_lot_name_id.name)],
                limit=1
            )
            if not lot_id:
                lot_id = self.env['stock.lot'].create({
                    'name': remote_lot_name_id.name,
                    'ref': remote_lot_name_id.ref,
                    'product_id': product_id.id
                })
        return lot_id

    def import_picking(self):
        for record in self:
            picking_ids = record.picking_ids
            import_picking_name = record.import_picking_name.split(',')
            if not picking_ids:
                return
            if record.migrate_only:
                step = self.env.ref('remote_multi_company.migrate_stock_picking_16_0')

            if self.env.user.company_id.remote_user \
                    and self.env.user.company_id.remote_password \
                    and self.env.user.company_id.remote_database:
                remote = self.env.user.company_id.remote_access()
                if remote:
                    for inx, picking_id in enumerate(picking_ids):
                        if inx > len(import_picking_name):
                            break
                        res_remote = remote.env['stock.picking'].search(
                            args=[("name", "=", import_picking_name[inx])]
                        )
                        if res_remote:
                            picking_ids = remote.env['stock.picking'].browse(res_remote)
                            is_locked = picking_id.is_locked
                            if picking_id.is_locked:
                                picking_id.action_toggle_is_locked()
                            picking_ir_model_data_id = self.env['ir.model.data'].search([
                                ('name', '=', f'source_stock_picking_{picking_id.id}'),
                                ('model', '=', 'stock.picking')
                            ])
                            if picking_ir_model_data_id.res_id != picking_id.id:
                                self.env['stock.picking'].browse(picking_ir_model_data_id.res_id).action_cancel()
                                picking_ir_model_data_id = False
                            for picking in picking_ids:
                                location_id = picking_id.location_id
                                location_dest_id = picking_id.location_dest_id
                                for remote_move in picking.move_ids:
                                    ir_model_data_id = self.env['ir.model.data'].search([
                                        ('name', '=', f'source_stock_move_{remote_move.id}'),
                                        ('model', '=', 'stock.move')
                                    ])

                                    remote_product_id = remote.env['product.product'].browse(remote_move.product_id.id)
                                    product_id = self.env['product.product']. \
                                        search([('default_code', '=', remote_product_id.default_code)], limit=1)
                                    remote_product_tracking = remote_product_id.tracking
                                    product_tracking = product_id.tracking

                                    if not product_id:
                                        continue

                                    if ir_model_data_id:
                                        move_id = self.env['stock.move'].browse(ir_model_data_id.res_id)
                                        if move_id:
                                            move_id.write({
                                                'move_line_ids': [Command.clear()],
                                            })
                                            move_line_ids = []
                                            for remote_move_line in remote_move.move_line_ids:
                                                lot_id = self._lot_id(remote_move_line, product_id, remote)
                                                move_line_ids.append(Command.create({
                                                    'picking_id': picking_id.id,
                                                    'product_id': product_id.id,
                                                    'product_uom_id': product_id.uom_id.id,
                                                    'lot_id': lot_id and lot_id.id or False,
                                                    'location_id': move_id.location_id.id,
                                                    'location_dest_id': move_id.location_dest_id.id,
                                                    'qty_done': remote_move_line.qty_done,
                                                    'date': fields.datetime.now(),
                                                }))
                                            move_id.write({
                                                'move_line_ids': move_line_ids,
                                                'product_uom_qty': remote_move.product_uom_qty,
                                                'product_uom': product_id.product_tmpl_id.uom_id.id,
                                            })
                                            picking_id.move_line_ids = move_id.mapped('move_line_ids')
                                            continue

                                    move_ids = picking_id.move_ids.filtered(lambda r: r.product_id == product_id)
                                    if len(move_ids.ids) > 1:
                                        move_ids = move_ids[0]
                                    if not move_ids and not record.add_new_rows:
                                        continue
                                    elif not move_ids and record.add_new_rows:
                                        oring = _('PICK/%s' % picking.name)
                                        name = '%s%s/%s>%s' % (
                                            oring,
                                            remote_move.product_id.code and '/%s: ' % remote_move.product_id.code or '/',
                                            location_id and location_id.name or "",
                                            location_dest_id and location_dest_id.name or "")
                                        move_line_ids = []

                                        for remote_move_line in remote_move.move_line_ids:
                                            lot_id = self._lot_id(remote_move_line, product_id, remote)
                                            if remote_product_tracking == product_tracking:
                                                location_dest_id = location_dest_id.get_putaway_strategy(product_id) \
                                                                   or location_dest_id
                                                move_line_ids.append(Command.create({
                                                    'picking_id': picking_id.id,
                                                    'product_id': product_id.id,
                                                    'product_uom_id': product_id.uom_id.id,
                                                    'lot_id': lot_id and lot_id.id or False,
                                                    'location_id': picking_id.location_id.id,
                                                    'location_dest_id': picking_id.location_dest_id.id,
                                                    'qty_done': remote_move_line.qty_done,
                                                    'date': fields.datetime.now(),
                                                }))
                                        move_id = self.env['stock.move'].new({
                                            'picking_id': picking_id.id,
                                            'name': name,
                                            'origin': oring,
                                            'location_id': location_id and location_id.id or False,
                                            'location_dest_id': location_dest_id and location_dest_id.id or False,
                                            'product_id': product_id.id,
                                            'product_uom_qty': remote_move.product_uom_qty,
                                            'product_uom': product_id.product_tmpl_id.uom_id.id,
                                            'move_line_ids': move_line_ids,
                                        })
                                        picking_id.move_ids += move_id
                                        picking_id.move_line_ids += move_id.mapped('move_line_ids')
                                        if not ir_model_data_id:
                                            self.env['ir.model.data'].create({
                                                'name': f'source_stock_move_{remote_move.id}',
                                                'model': 'stock.move',
                                                'module': 'remote_multi_company',
                                                'res_id': move_id.id,
                                            })
                            if not picking_ir_model_data_id:
                                self.env['ir.model.data'].create({
                                    'name': f'source_stock_picking_{picking_id.id}',
                                    'model': 'stock.move',
                                    'module': 'remote_multi_company',
                                    'res_id': picking_id.id,
                                })
                            if is_locked:
                                picking_id.action_toggle_is_locked()
        return {'type': 'ir.actions.act_window_close'}
