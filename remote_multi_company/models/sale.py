# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


# Формат на следата към отдалечения документ: <server>:<database>:<model>,<id>
# Пише се от wizard-ите, чете се от бутона „View remote" в изгледа и се разбива
# в `document.order.remote.view.default_get`. Дефиницията ЛИПСВАШЕ до 19.0 —
# `views/sale_views.xml` реферираше поле, което никой модел не носеше.
SLEDA_HELP = 'Data for remote database in format <server>:<database>:<model>,<id>'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    remote_database = fields.Char('Remote database', copy=False, help=SLEDA_HELP)
    rmc_purchase_order_id = fields.Many2one(
        'purchase.order', 'Generated Purchase Order', copy=False, readonly=True)

    def sale_order_export_to_purchase(self, partner_id=False):
        # 🔀 Един и същ сценарий, два свята. Ако отдалечената база е текущата
        # (или чужд сървър изобщо не е конфигуриран), поръчката за покупка се
        # ражда ТУК, през ORM-а и `with_company`. Тръгването по odoorpc в този
        # случай значи сървърът да се логва сам в себе си по мрежата.
        if self.env.user.company_id._rmc_e_lokalen():
            return self._rmc_iznesi_lokalno(partner_id=partner_id)
        if not (self.env.user.company_id.remote_user
                and self.env.user.company_id.remote_password
                and self.env.user.company_id.remote_database):
            raise UserError(_("Remote access is not configured."))
        remote = self.env.user.company_id.remote_access()
        if remote:
            for record in self:
                company_id = remote.env.user.company_ids[0]
                company_vat = record.company_id.remote_company
                if company_vat:
                    company_id = remote.env['res.company'].search(args=[
                        ('vat', '=', company_vat)
                    ])
                if not partner_id:
                    partner_id = remote.env['res.partner'].search(args=[
                        ('is_company', '=', True),
                        ('supplier', '=', True),
                        ("vat", "=", record.company_id.partner_id.vat)
                    ])
                    if len(partner_id) > 0:
                        partner_id = partner_id[0]
                    if partner_id:
                        partner_id = remote.env['res.partner'].browse(partner_id)
                else:
                    # 🚨 До 19.0 това browse беше под условие
                    # `remote_database == cr.dbname`; инак `partner_id` оставаше
                    # плосък СПИСЪК и `partner_id.id` два реда по-долу гърмеше с
                    # AttributeError. Партньорът така или иначе живее в
                    # отдалечената база — браузва се безусловно.
                    partner_id = remote.env['res.partner'].browse(partner_id)

                        # _logger.info("ADDRESS %s" % addr)
                if not partner_id:
                    continue
                fiscal_position_id = remote.env['account.fiscal.position'].get_fiscal_position(partner_id.id)
                Purchase = remote.env['purchase.order']
                purchase_order_id = Purchase.create({
                    'partner_id': partner_id.id,
                    'partner_contact_id': next((child.id for child in partner_id.child_ids if child.type in ['delivery', 'contact', 'other', 'department', 'private', 'invocie', 'office']), False), # partner_id.child_ids and partner_id.child_ids[0].id,
                    'date_order': record.date_order,
                    'fiscal_position_id': fiscal_position_id,
                    'payment_term_id': partner_id.property_supplier_payment_term_id.id,
                    'currency_id': partner_id.property_purchase_currency_id.id,
                    'company_id': company_id[0],
                })
                purchase_order_id = Purchase.browse(purchase_order_id)
                record.client_order_ref = purchase_order_id.name
                ImportPurchase = remote.env['purchase.order.import.sale']
                wiz_import_purchase_id = ImportPurchase.create({
                    'purchase_id': purchase_order_id.id,
                    'import_sale_order_name': record.name,
                })
                purchase_import_id = ImportPurchase.browse(wiz_import_purchase_id)
                purchase_import_id.import_sale_order()


    def _rmc_iznesi_lokalno(self, partner_id=False):
        """Поръчка за покупка в ДРУГА фирма от СЪЩАТА база.

        Продуктите, мерните единици и партньорите са общи, затова тук няма
        мапване — има смяна на фирмата. Данъците обаче НЕ са общи: те са на
        фирма, и редовете на продажбата носят данъците на продавача. Затова
        всеки ред получава данъците за ПОКУПКА на целевата фирма, прекарани
        през нейната фискална позиция.
        """
        PurchaseOrder = self.env['purchase.order']
        sazdadeni = PurchaseOrder.browse()
        # 🚨 Подателите не са единни: уизардът праща `partner_id.ids` (СПИСЪК),
        # а бутонът — един int. `browse` приема и двете, но списък с повече от
        # един запис би счупил `.commercial_partner_id.id` по-надолу мълчаливо.
        podaden = self.env['res.partner'].browse(partner_id) if partner_id \
            else self.env['res.partner'].browse()
        if len(podaden) > 1:
            podaden = podaden[0]
        for record in self:
            if record.rmc_purchase_order_id:
                raise UserError(_(
                    "Sale order %(so)s already generated purchase order %(po)s.",
                    so=record.name, po=record.rmc_purchase_order_id.name))
            firma = record.company_id._rmc_celeva_firma(podaden or record.partner_id)
            if not firma:
                raise UserError(_(
                    "No company in this database matches the customer of %s. Set "
                    "the 'Remote company VAT' on %s, or use a customer that is a "
                    "company of this database.", record.name, record.company_id.name))
            if firma == record.company_id:
                raise UserError(_(
                    "The target company is the same as the selling company (%s).",
                    firma.name))
            # Доставчикът за целевата фирма е юридическото лице на продавача.
            dostavchik = record.company_id.partner_id.commercial_partner_id
            if not dostavchik:
                raise UserError(_(
                    "Company %s has no partner record to act as vendor.",
                    record.company_id.name))

            PO = PurchaseOrder.with_company(firma).sudo()
            fp = self.env['account.fiscal.position'].with_company(firma).sudo()\
                ._get_fiscal_position(dostavchik)
            po_vals = {
                'company_id': firma.id,
                'partner_id': dostavchik.id,
                'origin': record.name,
                'partner_ref': record.name,
                'date_order': record.date_order,
                'currency_id': record.currency_id.id,
                'fiscal_position_id': fp.id if fp else False,
                'payment_term_id': dostavchik.with_company(firma).property_supplier_payment_term_id.id,
                'order_line': [(0, 0, record._rmc_red_za_pokupka(line, firma, fp))
                               for line in record.order_line
                               if not line.display_type],
            }
            # 🚨 `picking_type_id` е NOT NULL, а default-ът му се смята ПРЕДИ
            # подадения `company_id` ⇒ при create за ЧУЖДА фирма остава празен и
            # INSERT-ът пада с NotNullViolation. Задава се изрично — но НЕ със
            # свой домейн: ядрото търси на три степени (склад на фирмата → тип
            # БЕЗ склад → същото сред архивните), а прясна фирма без склад има
            # само типове без склад. Домейн по `warehouse_id.company_id` пропуска
            # точно тях. Полето и методът идват от едно място (`purchase_stock`,
            # auto_install), затова се проверява полето.
            if 'picking_type_id' in PO._fields:
                tip = PO._get_picking_type(firma.id)
                if not tip:
                    raise UserError(_(
                        "Company %s has no incoming operation type; a purchase "
                        "order cannot be created for it.", firma.name))
                po_vals['picking_type_id'] = tip.id
            porachka = PO.create(po_vals)
            porachka.message_post(body=_(
                "Created from sale order %(so)s of company %(co)s.",
                so=record.name, co=record.company_id.name))
            record.rmc_purchase_order_id = porachka.id
            if not record.client_order_ref:
                record.client_order_ref = porachka.name
            sazdadeni |= porachka
        return sazdadeni

    def _rmc_red_za_pokupka(self, line, firma, fp):
        """Стойностите на един ред от покупката, от ред на продажбата."""
        product = line.product_id
        danaci = product.with_company(firma).supplier_taxes_id.filtered(
            lambda t: t.company_id == firma)
        if fp:
            danaci = fp.map_tax(danaci)
        # Цената на покупката е тази на продажбата СЛЕД отстъпката: отстъпката е
        # търговско условие на продавача и няма какво да търси в поръчката на купувача.
        cena = line.price_unit * (1.0 - (line.discount or 0.0) / 100.0)
        return {
            'product_id': product.id,
            'name': line.name,
            'product_qty': line.product_uom_qty,
            'product_uom_id': line.product_uom_id.id,
            'price_unit': cena,
            'tax_ids': [(6, 0, danaci.ids)],
            'date_planned': line.order_id.date_order,
        }


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # `sale_import_wizard` подава това поле в create() на реда; без дефиниция
    # целият импорт падаше с „Invalid field 'remote_database'"
    remote_database = fields.Char('Remote database', copy=False, help=SLEDA_HELP)
