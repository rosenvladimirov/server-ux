# -*- coding: utf-8 -*-
# (C) 2011 Smile (<http://www.smile.fr>)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import csv
import io
from lxml import etree
import time
from xml.dom import minidom
import zipfile
import logging
_logger = logging.getLogger(__name__)

from odoo import api, fields, models, _


class BaseModuleExport(models.TransientModel):
    _name = 'base.module.export'
    _description = "Base Module Export"

    state = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Done')
    ], readonly=True, default='draft')
    start_date = fields.Datetime(
        'Records from', required=True,
        default=lambda *a: time.strftime('%Y-%m-%d %H:%M:%S'))
    date_filter = fields.Selection([
        ('create', 'created'),
        ('write', 'modified'),
        ('create_write', 'created or modified'),
    ], 'Records only', required=True, default='create_write')
    model_ids = fields.Many2many(
        'ir.model', string='Models', domain=[('transient', '=', False)])
    file = fields.Binary(filename='filename', readonly=True)
    filename = fields.Char(size=64, required=True, default='data_module.zip')
    filetype = fields.Selection([
        ('csv', 'CSV'),
        ('xml', 'XML'),
    ], required=True, default='csv')
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.user.company_id)

    def _get_models(self):
        models = self.model_ids
        if not models:
            models = [model for model in self.env['ir.model'].search(
                [('transient', '=', False)])
                if self.env[model.model]._auto]
        return models

    def _get_domain(self, model):
        domain = []
        if 'create' in self.date_filter:
            domain.append(('create_date', '>=', self.start_date))
        if 'write' in self.date_filter:
            domain.append(('write_date', '>=', self.start_date))
        if self.date_filter == 'create_write':
            domain = ['|'] + domain
        if 'company_id' in model._fields:
            domain.append(('company_id', '=', self.company_id.id))
        return domain

    def _export_ir_properties(self, models, res_ids_by_model):
        if 'ir.property' in (model.model for model in models):
            return []
        property_obj = self.env['ir.property']
        properties = property_obj.browse()
        for model in models:
            res_ids = [False] + ['%s,%s' % (model, res_id)
                                 for res_id in res_ids_by_model[model.model]]
            properties |= property_obj.search([
                ('fields_id.model_id', '=', model.id),
                ('res_id', 'in', res_ids),
            ])
        if not properties:
            return []
        fields_to_export = property_obj.get_fields_to_export()
        rows = [fields_to_export]
        rows.extend(properties.export_data(fields_to_export)['datas'])
        return [('ir.property', rows)]

    def _export_ir_model_data(self, models, res_ids_by_model, noupdate):
        if 'ir.model.data' in (model.model for model in models):
            return []
        model_data_obj = self.env['ir.model.data']
        model_data = model_data_obj.browse()
        for model in models:
            domain = [
                ('model', '=', model.model),
                ('res_id', 'in', res_ids_by_model[model.model]),
            ]
            model_data |= model_data_obj.search(domain)
        if not model_data:
            return []
        fields_to_export = model_data_obj.get_fields_to_export() + \
            ['complete_name']
        for field in ('id', 'noupdate'):
            del fields_to_export[fields_to_export.index(field)]
        rows = [fields_to_export + ['noupdate']]
        datas = model_data.export_data(fields_to_export)['datas']
        for data in datas:
            data.append(str(noupdate))
        rows.extend(datas)
        return [('ir.model.data', rows)]

    def _export_data_by_model(self):
        models = self._get_models()
        datas = self.env['ir.model'].get_ordered_model_graph(models)
        res_ids_by_model = {model.model: [] for model in models}
        for index, (model, fields_to_export) in enumerate(datas):
            res_obj = self.env[model]
            domain = self._get_domain(res_obj)
            recs = res_obj.search(res_obj._log_access and domain or [])
            if 'parent_left' in res_obj._fields:
                recs = recs.sorted(key=lambda rec: rec.parent_left)
            res_ids_by_model[model] = recs.ids
            rows = [fields_to_export]
            rows.extend(recs.export_data(fields_to_export)['datas'])
            datas[index] = (model, rows)
        datas.extend(self._export_ir_properties(models, res_ids_by_model))
        datas = self._export_ir_model_data(
            models, res_ids_by_model, False) + datas
        datas += self._export_ir_model_data(models, res_ids_by_model, True)
        return datas

    def _convert_to_csv(self, model, rows):
        output = io.StringIO()
        writer = csv.writer(output, quoting=csv.QUOTE_NONNUMERIC)
        for row in rows:
            for index, data in enumerate(row):
                if not data:
                    data = None
                if data is True:
                    data = 1
                if isinstance(data, str):
                    data = data.replace('\n', ' ').replace('\t', ' ')
                row[index] = data
            writer.writerow(row)
        return output.getvalue()

    def _convert_to_xml(self, model, rows):
        odoo_elem = etree.Element('odoo')
        data_elem = etree.SubElement(odoo_elem, 'data')
        data_elem.set('noupdate', '1')
        ir_defaults = self.env['ir.default'].get_model_defaults(model._name)
        fields_ = rows[0]
        for row in rows[1:]:
            record_elem = etree.SubElement(data_elem, 'record')
            record_elem.set('model', model._name)
            if 'id' in fields_:
                record_elem.set('id', row[fields_.index('id')])
            for field_name in fields_:
                value = row[fields_.index(field_name)]
                name = field_name.replace(':id', '')

                if name in ['id', 'parent_left', 'parent_right']:
                    continue
                elif model._name in ['account.account.tag', 'account.tax'] and \
                        name in ['color_picker', 'xml_tag', 'company_id', 'color', 'active']:
                    continue
                elif name == 'company_id' and self.company_id:
                    continue
                elif not value:
                    if name in ir_defaults and not ir_defaults[ir_defaults]:
                        continue
                    elif name not in ir_defaults:
                        continue
                field_elem = etree.SubElement(record_elem, 'field')
                _logger.info("Fields: %s -> %s = %s" % (fields_.index(field_name), field_name, value))
                field_elem.set('name', name)
                field = model._fields[name]
                if (isinstance(value, bool) or field.type == 'boolean') \
                        and field_name in ir_defaults and ir_defaults[ir_defaults]:
                    field_elem.set('eval', '%s' % value)
                    continue
                if not (isinstance(value, bool) or field.type == 'boolean') and not value:
                    continue
                if field.related:
                    continue
                if not field_name.endswith(':id'):
                    if not value:
                        continue
                    if field.type == 'selection':
                        # Contrary to CSV import, XML import requires key
                        # instead of value
                        for item in field._description_selection(self.env):
                            if item[1] == value:
                                field_elem.text = '%s' % item[0]
                    else:
                        field_elem.text = '%s' % value
                else:
                    if not value:
                        continue
                    if field.type == 'many2one':
                        field_elem.set(
                            value and 'ref' or 'eval', value or 'False')
                    elif field.type == 'many2many':
                        value = "'"+"','".join((value or '').split(','))+"'"
                        field_elem.set(
                            'eval', '[(6, 0, [%s])]' % ",".join(list(map(
                                lambda s: "ref({})".format(s),
                                (value or '').split(',')))))
                    elif field.type == 'one2many':
                        value = "'"+"','".join((value or '').split(','))+"'"
                        field_elem.set(
                            'eval', '(6, 0, [%s])' % ",".join(list(map(
                                lambda s: "ref({})".format(s),
                                (value or '').split(',')))))
        rough_string = etree.tostring(
            odoo_elem, encoding='utf-8', xml_declaration=True)
        reparsed = minidom.parseString(rough_string)
        return reparsed.toprettyxml(indent='  ', encoding='utf-8')

    def _get_data_filecontent(self):
        data_files = []
        for model, rows in self._export_data_by_model():
            args = (self.env[model], rows)
            content = getattr(self, '_convert_to_%s' % self.filetype)(*args)
            data_files.append((model, content))
        return data_files

    @staticmethod
    def _get_data_filename(models, filetype):
        if filetype != 'csv':
            models = [model.replace('.', '_') for model in models]
        filenames = []
        for model in models:
            filename = 'data/%s.%s' % (model, filetype)
            if filename in filenames:
                filenames.append('data_addition/%s.%s' % (model, filetype))
            else:
                filenames.append(filename)
        return filenames

    def _get_dependencies(self):
        modules = []
        for model in self._get_models():
            modules.extend(model.modules.split(', '))
        return ', '.join(map(lambda mod: '"%s"' % mod, set(modules)))

    @property
    def manifest_filecontent(self):
        return """{
    "name" : "Data Module",
    "version" : "1.0",
    "author" : "Smile",
    "website" : "http://www.smile.fr",
    "description": "Data module created from smile_module_record",
    "category" : "Hidden",
    "depends" : [%(dependencies)s],
    "sequence": 20,
    "data" : [
        %(data_files)s,
    ],
    "test": [],
    "auto_install": False,
    "installable": True,
    "application": False,
}"""

    @api.one
    def create_module(self):
        datas = self._get_data_filecontent()
        models = [model for model, rows in datas]
        filenames = BaseModuleExport._get_data_filename(models, self.filetype)
        zip_content = {
            '__init__.py': "#\n# Generated by smile_module_record\n#\n",
            '__manifest__.py': self.manifest_filecontent % {
                'dependencies': self._get_dependencies(),
                'data_files': ',\n        '.join(
                    map(lambda model: '"%s"' % model, filenames)),
            },
        }
        for index, filename in enumerate(filenames):
            zip_content[filename] = datas[index][1]
        output = io.BytesIO()
        zip = zipfile.ZipFile(output, 'w')
        for filename, filecontent in zip_content.items():
            info = zipfile.ZipInfo(filename)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 2175008768  # specifies mode 0644
            zip.writestr(info, filecontent)
        zip.close()
        self.write(
            {'file': base64.encodebytes(output.getvalue()), 'state': 'done'})

    @api.multi
    def set_to_draft(self):
        return self.write({'state': 'draft', 'file': False})

    @api.multi
    def open_wizard(self):
        self.ensure_one()
        return {
            'name': _('Export Customizations as a Module'),
            'view_type': 'form',
            'view_mode': 'form',
            'view_id': False,
            'res_model': 'base.module.export',
            'domain': [],
            'context': self._context,
            'type': 'ir.actions.act_window',
            'target': 'new',
            'res_id': self.id,
        }

    @api.multi
    def button_create_module(self):
        self.create_module()
        return self.open_wizard()

    @api.multi
    def button_set_to_draft(self):
        self.set_to_draft()
        return self.open_wizard()
