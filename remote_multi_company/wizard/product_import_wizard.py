# coding: utf-8
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models, fields, api, _, SUPERUSER_ID, Command

import logging
_logger = logging.getLogger(__name__)


class RemoteMultiCompanyProductImport(models.TransientModel):
    _name = 'product.template.import'
    _description = 'Import Product template'

    product_tmpl_ids = fields.Many2many('product.template')
    default_code = fields.Char('Internal Reference')
    update_only = fields.Boolean('Update only', help='Update only pictures and datasheets')
    migrate_only = fields.Boolean('Migrate')

    def default_get(self, fields_list):
        res = super().default_get(fields_list=fields_list)
        if not res.get('product_tmpl_ids') \
                and self._context.get('active_model') == 'product.template' \
                and len(self._context.get('active_ids', [])) > 1:
            res['product_tmpl_ids'] = [Command.set(self._context['active_ids'])]
        return res

    def import_product_template(self):
        res = self.env['product.template']
        action = self.env.ref('stock.product_template_action_product').read()[0]

        if self.env.user.company_id.remote_user \
                and self.env.user.company_id.remote_password \
                and self.env.user.company_id.remote_database:
            remote = self.env.user.company_id.remote_access()
        else:
            return {'type': 'ir.actions.act_window_close'}

        for record in self:
            product_tmpl_ids = record.product_tmpl_ids

            if not product_tmpl_ids and record.default_code:
                default_code = record.default_code
                res_remote = remote.env['product.template'].search([('default_code', '=', default_code)])
                if not res_remote:
                    res_remote = remote.env['product.product'].search([
                        ('default_code', '=', default_code)])
                    products = remote.env['product.product'].browse(res_remote)
                    res_remote_new = set([])
                    for product in products:
                        res_remote_new.update([product.product_tmpl_id.id])
                    res_remote = list(res_remote_new)
                if res_remote:
                    products = remote.env['product.template'].browse(res_remote)
                    remote_category = remote.env['product.category'].browse(products[0].category_id.id)
                    local_category = self.env['product.category'].search([
                        ('complete_name', '=', remote_category.complete_name)
                    ])
                    if not local_category:
                        category = self.env.ref('remote_multi_company.migrate_product_category_16_0')
                        category.migrate([category.step], [('id', '=', remote_category.id)])

                    # res |= self.env['product.template'].prepare_from_remote_product(remote, products)
                    step = self.env.ref('remote_multi_company.migrate_product_template_16_0', raise_if_not_found=True)
                    if step:
                        step.migrate([step.step], [('id', 'in', products.ids)])

            elif not product_tmpl_ids and record.migrate_only:
                migrate_template = self.env.ref('remote_multi_company.migrate_product_template_16_0')
                self.env['base.migrate.import'].migrate([migrate_template.step])

            elif product_tmpl_ids:
                step = self.env.ref('remote_multi_company.migrate_product_template_16_0')
                search_domains, base_fields, field_mapping, relational_fields = step.generate_data()
                for product_tmpl_id in product_tmpl_ids:
                    template_ir_model_data_id = self.env['ir.model.data'].search([
                        ('res_id', '=', product_tmpl_id.id),
                        ('model', '=', 'product.template')
                    ])
                    if template_ir_model_data_id:
                        remote_id = int(template_ir_model_data_id.name.replace('source_product_template_', ''))
                        res_remote = remote.env['product.template'].browse(remote_id)
                        values = {}
                        for field in field_mapping:
                            value = res_remote.get(field, False)
                            if field in field_mapping:
                                field = field_mapping[field]
                            values[field] = value
                        product_tmpl_id.write(values)
                    res |= product_tmpl_id
        if res:
            action['domain'] = [('id', 'in', res.ids)]
        return action
