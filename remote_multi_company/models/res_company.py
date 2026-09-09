# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import odoorpc

from odoo import fields, models, api, _
from odoo.exceptions import UserError
from odoo.tools.config import config
import logging

_logger = logging.getLogger(__name__)


def _versiya():
    """Версията на ОТДАЛЕЧЕНИЯ сървър за odoorpc.

    До 19.0 тук беше заковано `version='11.0'` — вярно за миграцията 11→16,
    от която тръгва модулът, но грешно за всяка друга посока (19↔19 включително).
    Празният речник кара odoorpc да я разпознае сам през `/web/webclient/version_info`.
    """
    versiya = config.get('remote_version')
    return {'version': versiya} if versiya else {}


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _rmc_e_lokalen(self):
        """Работим ли в ЕДНА база, вместо срещу чужд сървър.

        Модулът тръгва от миграция 11→16, тоест винаги е предполагал ДВА
        сървъра. Но същият сценарий — поръчка за продажба в едната фирма става
        поръчка за покупка в другата — е валиден и вътре в една база, между две
        фирми. Тогава odoorpc е излишен: сървърът би се логвал сам в себе си по
        мрежата, за да пише в собствената си база.

        Локално е, когато:
        * `remote_host` изобщо не е конфигуриран, ИЛИ
        * избраната отдалечена база е текущата.
        """
        self.ensure_one()
        if not config.get('remote_host'):
            return True
        return self.remote_database in (False, 'none', self.env.cr.dbname)

    def _rmc_celeva_firma(self, partner):
        """Фирмата, в която да се роди поръчката за покупка (само локален режим).

        Два източника, в този ред:
        1. `remote_company` — ДДС номерът, зададен на фирмата-източник. Изричен
           избор, затова бие всичко.
        2. партньорът на документа — ако той Е фирма от същата база. Така
           не се иска конфигурация за очевидния случай.

        Сравнява се по `commercial_partner_id`, защото клиентът често е адрес
        за доставка, а фирмата стъпва на юридическото лице.
        """
        self.ensure_one()
        Company = self.env['res.company'].sudo()
        if self.remote_company:
            firma = Company.search([('partner_id.vat', '=', self.remote_company)], limit=1)
            if firma:
                return firma
        if partner:
            targ = partner.commercial_partner_id
            firma = Company.search([('partner_id', '=', targ.id)], limit=1)
            if firma:
                return firma
        return Company.browse()

    @api.model
    def remote_access(self):
        remote_odoo = False
        remote_host = config.get('remote_host')
        remote_port = 8069
        if remote_host:
            if config.get('remote_port'):
                remote_port = int(config.get('remote_port'))
            if remote_port == 443:
                protocol = 'jsonrpc+ssl'
            else:
                protocol = 'jsonrpc'
            try:
                remote_odoo = odoorpc.ODOO(remote_host, protocol=protocol,
                                           port=remote_port, **_versiya())
            except odoorpc.error.RPCError as exc:
                _logger.info("Error loging in database\n%s" % exc.info)
            if self.remote_user and self.remote_password and (self.remote_database and self.remote_database != 'none'):
                try:
                    remote_odoo.login(self.remote_database, self.remote_user, self.remote_password)
                except odoorpc.error.RPCError as exc:
                    raise UserError(_("No access to the remote database:\n%s", exc.info))
        if remote_odoo:
            remote_odoo.config['auto_context'] = False
        return remote_odoo

    def _selection_database(self):
        # 🔀 В локален режим списъкът не идва по мрежата — базата е една и я
        # знаем. Без този клон Selection-ът стои празен („Not logged") и
        # фирмата НЕ може да бъде конфигурирана изобщо.
        tekushta = self.env.cr.dbname
        if not config.get('remote_host'):
            return [(tekushta, tekushta.upper())]
        remote_odoo = False
        remote_host = config.get('remote_host')
        remote_port = 8069
        if remote_host:
            if config.get('remote_port'):
                remote_port = int(config.get('remote_port'))
            if remote_port == 443:
                protocol = 'jsonrpc+ssl'
            else:
                protocol = 'jsonrpc'
            try:
                remote_odoo = odoorpc.ODOO(remote_host, protocol=protocol,
                                           port=remote_port, **_versiya())
            except odoorpc.error.RPCError as exc:
                _logger.info("Error loging in database\n%s" % exc.info)
        # _logger.info("REMOTE %s:%s:%s" % (self.remote_user, self.remote_password, remote_host))

        if remote_odoo:
            databases = []
            for database in remote_odoo.db.list():
                _logger.info("DATABASE %s" % database)
                databases.append((database, database.upper()))
            if databases:
                return databases
        return [('none', _('Not logged'))]

    remote_user = fields.Char('Remote user')
    remote_password = fields.Char('Remote password')
    remote_database = fields.Selection(selection=lambda self: self._selection_database(), string='Use database')
    remote_company = fields.Char('Remote company VAT')

    def get_remote_ip(self, model_ip):
        remote_id = False
        model, id = model_ip.split(",")

        if self.env.user.company_id.remote_user \
                and self.env.user.company_id.remote_password \
                and self.env.user.company_id.remote_database:

            remote = self.env.user.company_id.remote_access()
            if remote:
                remote_id = remote.env[model].search(args=[('id', '=', int(id))])
                if remote_id:
                    remote_id = remote.env[model].browse(remote_id)
        return remote_id
