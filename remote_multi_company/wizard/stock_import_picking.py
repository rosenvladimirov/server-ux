# coding: utf-8
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models, fields, api, _

import logging

_logger = logging.getLogger(__name__)


class StockPickingRemoteImport(models.TransientModel):
    _name = 'stock.picking.remote.import'
    _description = 'Get for remote picking data'

    import_picking_name = fields.Char('From picking', required=True)
    picking_id = fields.Many2one('stock.picking', 'From picking', ondelete='restrict')

    @api.multi
    def import_picking(self):
        for record in self:
            picking_id = record.picking_id
            if self._context.get('active_model') == 'stock.picking':
                picking_id = self.env['stock.picking'].browse(self._context['active_ids'])
            if not picking_id:
                return
            if self.env.user.company_id.remote_user \
                    and self.env.user.company_id.remote_password \
                    and self.env.user.company_id.remote_database:
                remote = self.env.user.company_id.remote_access()
                if remote:
                    res_remote = remote.env['stock.picking'].search(args=[("name", "=", record.import_picking_name)])
                    if res_remote:
                        picking_ids = remote.env['stock.picking'].browse(res_remote)
                        is_locked = picking_id.is_locked
                        if picking_id.is_locked:
                            picking_id.action_toggle_is_locked()
                            for picking in picking_ids:
                                for remote_move in picking.move_lines:
                                    remote_product_id = remote.env['product.product'].browse(remote_move.product_id.id)
                                    product_id = self.env['product.product']. \
                                        search([('default_code', '=', remote_product_id.default_code)], limit=1)
                                    if not product_id:
                                        continue
                                    move_line = picking_id.move_lines.filtered(lambda r: r.product_id == product_id)
                                    if len(move_line.ids) > 1:
                                        move_line = move_line[0]
                                    if not move_line:
                                        continue
                                    move_lines = []
                                    for remote_move_line in remote_move.move_line_ids:
                                        lot_id = False
                                        # lot_name = ''
                                        if remote_move_line.lot_id:
                                            remote_lot_name_id = remote.env['stock.production.lot']. \
                                                browse(remote_move_line.lot_id.id)
                                            lot_name = ''.join(filter(str.isdigit, remote_lot_name_id.name))
                                            lot_id = self.env['stock.production.lot']. \
                                                search([('product_id', '=', product_id.id), ('name', '=', lot_name)],
                                                       limit=1)
                                            if not lot_id:
                                                lot_id = self.env['stock.production.lot'].create({
                                                    'name': lot_name,
                                                    'ref': remote_lot_name_id.ref,
                                                    'product_id': product_id.id
                                                })
                                        location_dest_id = move_line.location_dest_id.get_putaway_strategy(product_id).id or move_line.location_dest_id.id
                                        move_lines.append((0, False, {
                                            'picking_id': picking_id.id,
                                            'product_id': product_id.id,
                                            'product_uom_id': product_id.uom_id.id,
                                            'lot_id': lot_id and lot_id.id or False,
                                            'location_id': move_line.location_id.id,
                                            'location_dest_id': location_dest_id,
                                            'ordered_qty': remote_move_line.qty_done,
                                            'qty_done': remote_move_line.qty_done,
                                            'date': fields.datetime.now(),
                                        }))
                                    move_line.move_line_ids = move_lines
                        if is_locked:
                            picking_id.action_toggle_is_locked()
