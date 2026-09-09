# coding: utf-8
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from itertools import groupby

from odoo import models, fields, api, _, SUPERUSER_ID
from odoo.tools import config
from werkzeug import urls

import logging

_logger = logging.getLogger(__name__)


class RemoteMultiCompanyView(models.TransientModel):
    _name = 'document.order.remote.view'
    _description = 'View remote documents'

    remote_database = fields.Char('Remote database',
                                  help='Data for remote database in format <server>:<database>:<model>,<ip>')
    remote_url = fields.Char('Remote url')
    remote_name = fields.Char('Reference')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if res.get('remote_database') or self._context.get('default_remote_database'):
            remote_database = res.get('remote_database') or self._context.get('default_remote_database')
            remote_port = 80
            scheme = 'http'
            if config.get('remote_port'):
                remote_port = int(config.get('remote_port'))
            if remote_port == 443:
                scheme = 'https'
            server, database, model_ip = remote_database.split(":")
            model, ip = model_ip.split(",")
            sub_url = False
            if model == 'purchase.order':
                sub_url = "my/purchases"
            elif model == 'sale.order':
                sub_url = "my/orders"
            remote_id = self.env['res.company'].get_remote_ip(model_ip)
            access_token = remote_id.access_token
            if not access_token:
                access_token = remote_id._get_default_access_token()
            url = "%s://%s/%s/%s?access_token=%s" % (scheme, server, sub_url, ip, access_token)
            res['remote_url'] = self._clean_website(url)
            res['remote_name'] = remote_id.name
        # 🚨 `return res` беше ВЪТРЕ в `if` ⇒ без следа към отдалечения документ
        # методът връщаше None, а ORM чака речник: „'NoneType' object is not
        # subscriptable" още при отварянето на прозореца.
        return res

    def _clean_website(self, website):
        url = urls.url_parse(website)
        if not url.scheme:
            if not url.netloc:
                url = url.replace(netloc=url.path, path='')
            website = url.replace(scheme='http').to_url()
        return website

    def action_open_url(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'name': "Remote documents",
            'url': self.remote_url,
            'target': 'current',
            'context': self._context,
        }
