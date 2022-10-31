# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import odoorpc

from odoo import fields, models, api, _
from odoo.tools.config import config
import logging

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = 'res.company'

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
                remote_odoo = odoorpc.ODOO(remote_host, protocol=protocol, port=remote_port, version='11.0')
            except odoorpc.error.RPCError as exc:
                _logger.info("Error loging in database\n%s" % exc.info)
            if self.remote_user and self.remote_password and (self.remote_database and self.remote_database != 'none'):
                try:
                    remote_odoo.login(self.remote_database, self.remote_user, self.remote_password)
                except odoorpc.error.RPCError as exc:
                    raise UserWarning('Not access\n%s' % exc.info)
        if remote_odoo:
            remote_odoo.config['auto_context'] = False
        return remote_odoo

    def _selection_database(self):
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
                remote_odoo = odoorpc.ODOO(remote_host, protocol=protocol, port=remote_port, version='11.0')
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
    product_sync = fields.Boolean('Synchronise product', default=True)
