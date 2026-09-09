# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from collections import OrderedDict

from odoo import http
from odoo.exceptions import AccessError
from odoo.http import request
from odoo.tools import consteq
from odoo.tools.translate import _
from odoo.addons.portal.controllers.portal import get_records_pager, pager as portal_pager, CustomerPortal as customerportal


class CustomerPortal(customerportal):

    @http.route(['/my/purchases/<int:order_id>'], type='http', auth="public", website=True)
    def portal_my_purchase_order(self, order_id=None, access_token=None, **kw):
        order = request.env['purchase.order'].browse(order_id)
        order_sudo = order.sudo()
        try:
            # 18.0 обедини двете проверки в една; старите са @api.deprecated
            # (`odoo/orm/models.py:4162,4176`) и логват при всяко викане
            order.check_access('read')
        except AccessError:
            if not access_token or not consteq(order_sudo.access_token, access_token):
                return request.redirect('/my')
        history = request.session.get('my_purchases_history', [])
        values = {
            'order': order_sudo,
        }
        values.update(get_records_pager(history, order))
        return request.render("purchase.portal_my_purchase_order", values)
