# coding: utf-8
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from itertools import groupby

from odoo import models, fields, api, _, SUPERUSER_ID
from odoo.exceptions import UserError

import logging

_logger = logging.getLogger(__name__)


class RemoteMultiCompanyExportPurchase(models.TransientModel):
    _name = 'sale.order.export.purchase'
    _description = 'Export from Sale Order Line'

    partner_id = fields.Many2one('res.partner', 'Partner')
    partner = fields.Char('Partner Vat')
    remote = fields.Boolean('Remote mode', compute='_compute_remote')
    sale_order_id = fields.Many2one('sale.order', 'Sale order')

    def _compute_remote(self):
        # 🚨 Името лъже и е заварено: `remote = True` значи, че отдалечената
        # база е ТЕКУЩАТА, тоест че режимът е ЛОКАЛЕН. Не го преименувам —
        # полето стои в изгледа и в чужди наследявания — но източникът вече е
        # един: `_rmc_e_lokalen()`, за да не се разминават двете проверки.
        for record in self:
            record.remote = self.env.user.company_id._rmc_e_lokalen()

    def get_partner_id(self, remote, partner):
        # 🚨 До 19.0 връщаше `remote.env['product.product'].browse(...)` —
        # ПРОДУКТИ с id-тата на партньори (copy-paste). После `partner_id.id`
        # отиваше в `purchase.order.partner_id`, тоест поръчката се пишеше на
        # произволен трети запис, без нито една грешка по пътя.
        # `search` през odoorpc връща списък от id-та, не recordset.
        partner_ids = remote.env['res.partner'].search(args=[('vat', '=', partner)])
        return remote.env['res.partner'].browse(partner_ids) if partner_ids else False

    def export_sale_order(self):
        for record in self:
            if not record.sale_order_id:
                raise UserError(_("No sale order to export."))
            # 🔀 Локален режим: няма чужд сървър, няма търсене на партньор по
            # ДДС — партньорът от уизарда отива направо надолу.
            if self.env.user.company_id._rmc_e_lokalen():
                record.sale_order_id.sale_order_export_to_purchase(
                    record.partner_id.id if record.partner_id else False)
                continue
            if not (self.env.user.company_id.remote_user
                    and self.env.user.company_id.remote_password
                    and self.env.user.company_id.remote_database):
                raise UserError(_("Remote access is not configured."))
            remote = self.env.user.company_id.remote_access()
            if not remote:
                continue
            partner_id = record.partner_id
            # при remote-режим партньорът се търси в отдалечената база по ДДС №
            if record.partner_id and not record.remote:
                partner_id = record.get_partner_id(remote, record.partner_id.vat)
            if not partner_id:
                raise UserError(_(
                    "No partner with VAT %s was found in the remote database.",
                    record.partner_id.vat or ''))
            # 🚨 До 19.0 тук стоеше `self.env['sale.order'].sale_order_...(...)`,
            # тоест викът тръгваше по ПРАЗЕН recordset. Методът се върти по
            # `for record in self` ⇒ цикълът не влизаше нито веднъж и бутонът
            # „Export" се затваряше МЪЛЧЕШКОМ, без поръчка и без грешка.
            # Поръчката идва от контекста (`default_sale_order_id: active_id`).
            if not record.sale_order_id:
                raise UserError(_("No sale order to export."))
            record.sale_order_id.sale_order_export_to_purchase(partner_id.ids)
        return {'type': 'ir.actions.act_window_close'}
