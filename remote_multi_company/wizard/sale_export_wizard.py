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

    partner_id = fields.Many2one(
        'res.partner', 'Partner',
        help="Local mode: the company that will receive the purchase order — "
             "pick the partner behind it. Remote mode: the partner is matched "
             "in the remote database by its VAT number.")
    # ⚰️ `partner` не се чете от НИТО един ред код: отдалеченият път подава
    # `partner_id.vat` на `get_partner_id`, не тази стойност. Полето остава
    # само защото е заварено; извадено е от формата, за да не изглежда, че
    # въведеното в него участва в нещо.
    partner = fields.Char('Partner Vat')
    remote = fields.Boolean('Remote mode', compute='_compute_remote')
    rmc_local_mode = fields.Boolean(
        'Same database', compute='_compute_remote',
        help="The purchase order is created in this same database, in another company.")
    rmc_allowed_partner_ids = fields.Many2many(
        'res.partner', compute='_compute_rmc_allowed_partner_ids',
        help="Partners the wizard may offer. Local mode: the partners standing "
             "behind a company of this database, except the selling one. "
             "Remote mode: vendor companies, the same two criteria the module "
             "already uses when it looks a partner up in the remote database.")
    sale_order_id = fields.Many2one('sale.order', 'Sale order')

    @api.depends('rmc_local_mode', 'sale_order_id')
    def _compute_rmc_allowed_partner_ids(self):
        """Кои партньори изобщо могат да се изберат — различно за двата режима.

        ОТДАЛЕЧЕН: избраният партньор СТАВА доставчик на поръчката за покупка
        насреща (`get_partner_id` го търси там по ДДС номера му). Предлагат се
        ФИРМИ-ВЕНДОРИ — същите два критерия, с които модулът вече търси и в
        отдалечената база (`models/sale.py`: `is_company` + `supplier`), само
        че с името на полето от тази серия.
        🔑 `supplier` (булево) е от 11.0 и в 19.0 го НЯМА; тук доставчикът се
        познава по `supplier_rank > 0` (`account/models/partner.py`). Двете
        полета описват едно и също, но не са взаимозаменяеми — затова remote
        изразът остава непокътнат (ADR-0002).
        ⚠️ Ядрото НЕ слага такъв домейн на `purchase.order.partner_id`; то
        предлага вендорите като търсачен филтър (`search_default_supplier`).
        Тук домейнът е ТВЪРД съзнателно: изборът тръгва към чужда база и
        партньор без ДДС-съответствие насреща води до отказ, не до поръчка.

        ЛОКАЛЕН: партньорът сочи фирмата-ПОЛУЧАТЕЛ, а доставчик става
        продаващата фирма. Целевата фирма се намира ПО него, тъй че партньор без
        фирма зад себе си води право към `UserError`.
        ⚖️ Тук НЕ се филтрира по вендор съзнателно: `supplier_rank` расте чак при
        първата поръчка за покупка, а мерено на erp3 (10.09.2026) само 6 от 11
        фирмени партньора имат ранг > 0. Филтър би скрил останалите пет и би
        затворил кръга — не могат да станат вендори, защото не се предлагат.
        """
        Partner = self.env['res.partner']
        vsichki = self.env['res.company'].sudo().search([]).partner_id
        for record in self:
            if not record.rmc_local_mode:
                record.rmc_allowed_partner_ids = Partner.search(
                    [('supplier_rank', '>', 0), ('is_company', '=', True)])
                continue
            prodavach = record.sale_order_id.company_id.partner_id
            record.rmc_allowed_partner_ids = vsichki - prodavach

    def _compute_remote(self):
        # 🚨 `remote` лъже по име и е заварено: `True` значи, че отдалечената
        # база е ТЕКУЩАТА, тоест че режимът е ЛОКАЛЕН. Не го преименувам —
        # стои в изгледа и в чужди наследявания — но до него вече върви
        # `rmc_local_mode`, чието име казва истината, и двете тръгват от
        # един източник: `_rmc_e_lokalen()`.
        for record in self:
            lokalen = self.env.user.company_id._rmc_e_lokalen()
            record.remote = lokalen
            record.rmc_local_mode = lokalen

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
