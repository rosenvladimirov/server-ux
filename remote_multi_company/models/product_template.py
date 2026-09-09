# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, tools, _
import logging

_logger = logging.getLogger(__name__)

# EXCLUDE_FIELDS = (
#     'id',
#     'create_uid',
#     'create_date',
#     'write_date',
#     'write_uid',
#     '__last_update',
#     'attribute_line_ids',
#     'categ_id',
# )


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def prepare_from_remote_product(self, remote, products):
        step = self.env.ref('remote_multi_company.migrate_product_template_16_0', raise_if_not_found=True)
        if step and remote:
            step.migrate([step.step], [('id', 'in', products.ids)])

    # def prepare_from_remote_product(self, remote, products):
    #     new = self.env['product.template']
    #
    #     for product in products.with_context(dict(lang=None)):
    #         if not product.active:
    #             continue
    #         curr_values = {}
    #         attribute_line_ids = self.env['product.attribute']
    #         for attribute_line in product.attribute_line_ids.with_context(dict(lang=None)):
    #             attribute_values = []
    #             # _logger.info("attribute_line %s" % attribute_line)
    #             attribute_value = remote.env['product.attribute.value'].browse(
    #                 attribute_line.value_ids.ids)
    #             product_attribute = self.env['product.attribute']. \
    #                 search([('name', '=', attribute_line.attribute_id.name)])
    #             attribute_attribute = remote.env['product.attribute'].browse(
    #                 attribute_line.attribute_id.ids)
    #             for value in attribute_value:
    #                 curr_value = False
    #                 if product_attribute:
    #                     curr_value = self.env['product.attribute.value'].with_context(lang=None). \
    #                         search(
    #                         [('attribute_id', '=', product_attribute[0].id), ('name', '=', value.name)])
    #                 if not curr_value:
    #                     attribute_values.append((0, False, {'name': value.name,
    #                                                         'code': value.code,
    #                                                         'description_code': value.description_code,
    #                                                         }))
    #             if not product_attribute:
    #                 attribute_lines = {
    #                     'name': attribute_attribute.name,
    #                     'value_ids': attribute_values,
    #                     # 'create_variant': True,
    #                 }
    #                 # _logger.info("attribute_attribute %s" % attribute_lines)
    #                 attribute = self.env['product.attribute'].create(attribute_lines)
    #                 attribute_line_ids |= attribute
    #                 curr_values[attribute_line] = attribute
    #             else:
    #                 # product_attribute[0].value_ids = [(6, False, curr_values)]
    #                 attribute_line_ids |= product_attribute
    #                 curr_values[attribute_line] = product_attribute
    #
    #             # _logger.info("attribute_attribute %s=>%s" % (attribute_attribute.name, attribute_lines))
    #         category = remote.env['product.category'].browse(product.categ_id.ids)
    #
    #         _logger.info("Category %s" % category.display_name)
    #         categ_id = self.with_context(dict(self._context, lang=False)).env['product.category'].search(
    #             [('complete_name', '=', category.complete_name)])
    #         if not categ_id:
    #             raise UserWarning(_("The Category in remote server is not hire. "
    #                                 "Please create it:\n%s") % category.display_name)
    #         value_fields = {}
    #         if 17 > float(remote.version) >= 16:
    #             value_fields = self.get_template_values_16(remote, product, categ_id, attribute_line_ids,
    #                                                        attribute_remote_ids=curr_values)
    #         elif 17 > float(remote.version) >= 11:
    #             value_fields = self.get_template_values_11(remote, product, categ_id, attribute_line_ids,
    #                                                        attribute_remote_ids=curr_values)
    #
    #         # _logger.info("VALS %s" % fields)
    #         if value_fields:
    #             new = self.create(value_fields)
    #             product_lang = remote.env['product.template'].browse(product.ids)
    #             new.name = product_lang.with_context(lang=self.env.user.lang).name
    #     return new
