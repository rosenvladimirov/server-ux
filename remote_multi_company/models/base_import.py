# Part of Odoo. See LICENSE file for full copyright and licensing details.
import logging

import odoorpc

from odoo import models, fields, _
from odoo.exceptions import UserError
from odoo.tools import config

_logger = logging.getLogger(__name__)


def _ids2str(ids):
    return ','.join([str(i) for i in sorted(ids)])


class OdooClient(object):
    def __init__(self, config_odoo, rpc_lang='en_US', target_odoo=False):
        self.rpc_lang = rpc_lang
        self.odoo_config = config_odoo

        self.odoo = odoorpc.ODOO(self.odoo_config["url"],
                                 protocol=self.odoo_config["protocol"],
                                 port=int(self.odoo_config["port"]),
                                 timeout=600)
        self.target_odoo = target_odoo

        self.odoo.login(self.odoo_config["db"], login=self.odoo_config["user"], password=self.odoo_config["password"])
        if self.odoo.env._context.get('lang') != rpc_lang:
            self.odoo.env.context['lang'] = rpc_lang

        _logger.info(f"{self.odoo_config.get('db')}"
                     f"|{self.odoo_config.get('user')}"
                     f"|{self.odoo_config.get('password')}"
                     f"|{self.odoo.env.user}"
                     f"|{self.odoo.env.context}"
                     f"|{self.odoo.env._context}")

    def set_environment(self, ctx):
        ctx.update(self.odoo.env._context)
        self.odoo.env._context = ctx

    def search_and_read(self, search_read_model, search_read_domain, search_read_fields, limit=None, order='id',
                        sort_reverse=False):
        try:
            record_ids = self.odoo.env[search_read_model].search(search_read_domain, limit=limit, order=order)
            res = self.odoo.env[search_read_model].read(record_ids, search_read_fields) if record_ids else []

            # Check if order field exists in the results, then sort
            if res and order in res[0]:
                res = sorted(res, key=lambda x: x[order], reverse=sort_reverse)
            return res
        except Exception as e:
            _logger.info(f"An error occurred: {e}")
            return []

    def search_and_browse(self, search_model, search_browse_domain, limit=None):
        record_ids = self.odoo.env[search_model].search(search_browse_domain, limit=limit)
        return self.odoo.env[search_model].browse(record_ids) if record_ids else []

    # def write(self, model, vals, key_id=False):
    #     if not model:
    #         res = self.odoo.write(key_id, vals)
    #     else:
    #         res = model.write(vals)
    #     return res
    #
    # def create(self, model, vals):
    #     res = self.odoo.env[model].create(vals)
    #     return res


# Клиентите се държат живи между виковете — properties-ите се четат в цикли по
# стотици пъти, а всеки OdooClient прави login().
_KLIENTI = {}


def _klient(kluch):
    """Ленив OdooClient по конфигурационен ключ от odoo.conf."""
    stoynost = config.get(kluch)
    if not stoynost:
        raise UserError(_(
            "Migration is not configured: option '%s' is missing from the Odoo "
            "configuration file.", kluch))
    if kluch not in _KLIENTI:
        # OdooClient чака речник с url/protocol/port/db/user/password.
        # ⚖️ Плоският ini не може да носи речник — формата на конфигурацията е
        # ОТВОРЕН въпрос (виж ADR-0001). Дотогава: ясна грешка вместо TypeError
        # „string indices must be integers" от вътрешността на клиента.
        if not hasattr(stoynost, 'get'):
            raise UserError(_(
                "Option '%s' must provide a mapping with url, protocol, port, "
                "db, user and password; got a plain value instead.", kluch))
        _KLIENTI[kluch] = OdooClient(stoynost)
    return _KLIENTI[kluch]


class BaseMigrateImport(models.Model):
    _name = 'base.migrate.import'
    _description = 'Base migrate import model'
    _order = 'step'

    name = fields.Char('Name', required=True)
    step = fields.Integer(string='Step')

    source_model = fields.Char('Source model', required=True)
    target_model = fields.Char('Destination model')
    search_domain = fields.Char('Search domain')
    order_field = fields.Char('Order')
    version = fields.Float(string='Version')
    search_domains = fields.One2many('base.migrate.import.domains', 'base_field_id', 'Search domain lines')
    source_fields = fields.One2many('base.migrate.import.fields', 'base_field_id', 'Source fields')

    # 🚨 До 19.0 тези двете бяха КЛАС-АТРИБУТИ:
    #     odoo_src = OdooClient(config["remote_host"])
    #     odoo_dest = OdooClient(config["target_host"])
    # Тоест `odoorpc.ODOO(...)` + `login()` се изпълняваха при ИМПОРТА на
    # модула, а `config[...]` (с квадратни скоби, не `.get`) вдига KeyError,
    # ако ключът липсва в odoo.conf. И двете падат в `preload_registries` ⇒
    # не пада модулът, а НИКОЯ база не тръгва, докато репото е в addons path.
    # Мрежов вик при зареждане на регистъра е грешен и когато конфигът е налице.
    # Затова: лениво, кеширано, с ЧЕТИМА грешка на мястото на употребата.
    @property
    def odoo_src(self):
        return _klient('remote_host')

    @property
    def odoo_dest(self):
        return _klient('target_host')

    def map_fields(self, source_record, field_mapping):
        dest_record = {}
        for src_field, value in source_record.items():
            # Map field if it is in the field mapping, otherwise keep the same field name
            dest_field = field_mapping.get(src_field, src_field)
            dest_record[dest_field] = value
        return dest_record

    def process_relation_field(self, relation_record, field_name, relation_model):
        if field_name in relation_record:
            field_value = relation_record[field_name]
            if isinstance(field_value, (list, tuple)) \
                    and len(list(filter(str.isdigit, map(str, field_value)))) != len(field_value):
                if field_name == 'parent_id':
                    source_id = False
                    if self.source_model != 'res.partner':
                        source_id = self.odoo_src.search_and_read(
                            'ir.model.data',
                            [
                                ('res_id', '=', field_value[0]),
                                ('model', '=', relation_model)],
                            ['name', 'module']
                        )
                        _logger.info('Source parent', source_id)
                    if source_id and source_id[0]['module'] != '__export__':
                        parent_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=', source_id[0]['name']),
                                ('model', '=', relation_model)],
                            ['res_id']
                        )
                    else:
                        parent_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=', f'source_{self.source_model.replace(".", "_")}_{field_value[0]}'),
                                ('model', '=', relation_model)],
                            ['res_id']
                        )
                    _logger.info('Parent %s', parent_id)
                    if parent_id:
                        relation_record[field_name] = parent_id[0]['res_id']
                    else:
                        relation_record[field_name] = field_value[0]
                    _logger.info('Field name %s, relation model %s, field value %s, value %s',
                                 field_name, relation_model, field_value, relation_record[field_name])

                elif field_name in ['partner_id', 'partner_invoice_id', 'partner_shipping_id', 'partner_doctor_id']:
                    parent_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_res_partner_{field_value[0]}'),
                            ('model', '=', 'res.partner')],
                        ['res_id']
                    )
                    if parent_id:
                        relation_record[field_name] = parent_id[0]['res_id']
                    if not parent_id:
                        vat = self.odoo_src.search_and_read(
                            'res.partner',
                            [
                                ('id', '=', field_value[0]),
                            ],
                            ['vat']
                        )
                        if vat:
                            parent_id = self.odoo_dest.search_and_read(
                                'res.partner',
                                [
                                    ('vat', '=', vat[0]['vat'])],
                                ['name'], limit=1
                            )
                        if parent_id:
                            relation_record[field_name] = parent_id[0]['id']
                        else:
                            relation_record['block'] = True
                    _logger.info('RES Partner: Parent %s, Value: %s, Field name: %s, Record %s',
                                 parent_id, field_value, field_name, relation_record[field_name])
                elif field_name == 'product_tmpl_id':
                    parent_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_product_template_{field_value[0]}'),
                            ('model', '=', 'product.template')],
                        ['res_id']
                    )
                    if parent_id:
                        relation_record[field_name] = parent_id[0]['res_id']
                    else:
                        relation_record['block'] = True
                elif field_name == 'product_id':
                    parent_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_product_product_{field_value[0]}'),
                            ('model', '=', 'product.product')],
                        ['res_id']
                    )
                    _logger.info('Parent %s, key: %s',
                                 parent_id, f'source_product_product_{field_value[0]}')
                    if parent_id:
                        relation_record[field_name] = parent_id[0]['res_id']
                    else:
                        relation_record['block'] = True

                elif field_name == 'company_id' and field_value[0] != 1:
                    parent_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_res_company_{field_value[0]}'),
                            ('model', '=', 'res.company')],
                        ['res_id']
                    )
                    if parent_id:
                        relation_record[field_name] = parent_id[0]['res_id']
                    else:
                        relation_record['block'] = True

                elif field_name == 'product_set_id':
                    parent_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_product_set_{field_value[0]}'),
                            ('model', '=', 'product.set')],
                        ['res_id']
                    )
                    _logger.info('Parent: %s, key: %s',
                                 parent_id, f'source_product_set_{field_value[0]}')
                    if parent_id:
                        relation_record[field_name] = parent_id[0]['res_id']
                    else:
                        relation_record['block'] = True
                elif field_name == 'attribute_id':
                    parent_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_product_attribute_{field_value[0]}'),
                            ('model', '=', 'product.attribute')],
                        ['res_id']
                    )
                    if parent_id:
                        relation_record[field_name] = parent_id[0]['res_id']
                elif field_name == 'category_id' and self.source_model == 'product.uom':
                    parent_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_uom_uom_{field_value[0]}'),
                            ('model', '=', 'uom.uom')],
                        ['res_id']
                    )
                    if parent_id:
                        relation_record[field_name] = parent_id[0]['res_id']
                elif field_name == 'categ_id':
                    source_id = self.odoo_src.search_and_read(
                        'ir.model.data',
                        [
                            ('res_id', '=', field_value[0]),
                            ('model', '=', 'product.category')],
                        ['name', 'module']
                    )
                    _logger.info('Source category: %s', source_id)
                    if source_id and source_id[0]['module'] != '__export__':
                        parent_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=', source_id[0]['name']),
                                ('model', '=', 'product.category')],
                            ['res_id']
                        )
                    else:
                        parent_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=', f'source_product_category_{field_value[0]}'),
                                ('model', '=', 'product.category')],
                            ['res_id']
                        )
                    if parent_id:
                        relation_record[field_name] = parent_id[0]['res_id']
                elif field_name in ['uom_po_id', 'uom_id']:
                    source_id = self.odoo_src.search_and_read(
                        'ir.model.data',
                        [
                            ('res_id', '=', field_value[0]),
                            ('model', '=', 'product.uom')],
                        ['name', 'module']
                    )
                    _logger.info('Source category: %s', source_id)
                    if source_id and source_id[0]['module'] != '__export__':
                        parent_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=', source_id[0]['name']),
                                ('model', '=', 'uom.uom')],
                            ['res_id']
                        )
                    else:
                        parent_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=', f'source_product_uom_{field_value[0]}'),
                                ('model', '=', 'product.uom')],
                            ['res_id']
                        )
                    if parent_id:
                        relation_record[field_name] = parent_id[0]['res_id']
                elif self.source_model == 'product.properties.static':
                    parent_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_product_properties_static_dropdown_{field_value[0]}'),
                            ('model', '=', 'product.properties.static.dropdown')],
                        ['res_id']
                    )
                    _logger.info("product.properties.static: %s: %s: %s, key: %s",
                                 parent_id, field_name, field_value[0],
                                 f'source_product_properties_static_dropdown_{field_value[0]}')
                    relation_record[field_name] = parent_id[0]['res_id']
                else:
                    relation_record[field_name] = field_value[0]

            elif isinstance(field_value, (list, tuple)) \
                    and len(list(filter(str.isdigit, map(str, field_value)))) == len(field_value):
                ids_parent = []
                if field_name == 'attribute_line_ids':
                    for id_res in field_value:
                        parent_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=', f'source_product_template_attribute_line_{id_res}'),
                                ('model', '=', 'product.template.attribute.line')],
                            ['res_id']
                        )
                        if parent_id:
                            ids_parent.append(parent_id[0]['res_id'])
                elif field_name == 'value_ids':
                    for id_res in field_value:
                        parent_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=', f'source_product_attribute_value_{id_res}'),
                                ('model', '=', 'product.attribute.value')],
                            ['res_id']
                        )
                        if parent_id:
                            ids_parent.append(parent_id[0]['res_id'])
                elif field_name == 'product_template_attribute_value_ids':
                    origin_product_tmpl_id = relation_record["product_tmpl_id"]

                    product_tmpl_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_product_template_{relation_record["product_tmpl_id"][0]}'),
                            ('model', '=', 'product.template')],
                        ['res_id']
                    )

                    if product_tmpl_id:
                        relation_record['product_tmpl_id'] = product_tmpl_id[0]['res_id']

                    for id_res in field_value:
                        # get from origin
                        origin_product_attribute_value_id = self.odoo_src.search_and_read(
                            'product.attribute.value',
                            [
                                ('id', '=', id_res),
                            ],
                            ['name', 'attribute_id'],
                            order='id'
                        )
                        # attribute id
                        attribute_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=',
                                 f'source_product_attribute_{origin_product_attribute_value_id[0]["attribute_id"][0]}'),
                                ('model', '=', 'product.attribute')],
                            ['res_id']
                        )
                        dest_attribute_id = self.odoo_dest.search_and_read(
                            'product.attribute',
                            [
                                ('id', '=', attribute_id[0]['res_id']),
                            ],
                            ['name'],
                            order='id'
                        )
                        # value id
                        product_attribute_value_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=', f'source_product_attribute_value_{id_res}'),
                                ('model', '=', 'product.attribute.value'),
                            ],
                            ['res_id']
                        )
                        dest_product_attribute_value_id = self.odoo_dest.search_and_read(
                            'product.attribute.value',
                            [
                                ('id', '=', product_attribute_value_id[0]['res_id']),
                            ],
                            ['name', 'attribute_id'],
                            order='id')
                        _logger.info(
                            'Attribute filter #: \n'
                            'dest_product_attribute_value_id: %s\n'
                            'product_tmpl_id: %s\n'
                            'origin_product_tmpl_id: %s\n'
                            'origin_product_attribute_value_id: %s\n'
                            'product_attribute_value_id: %s\n'
                            'attribute_id: %s\n'
                            'dest_attribute_id: %s',
                            dest_product_attribute_value_id,
                            relation_record["product_tmpl_id"],
                            origin_product_tmpl_id,
                            origin_product_attribute_value_id,
                            product_attribute_value_id,
                            attribute_id,
                            dest_attribute_id
                        )

                        product_template_attribute_value_id = self.odoo_dest.search_and_read(
                            'product.template.attribute.value',
                            [
                                ('product_attribute_value_id', '=', product_attribute_value_id[0]['res_id']),
                                ('attribute_id', '=', attribute_id[0]['res_id']),
                                ('product_tmpl_id', '=', relation_record["product_tmpl_id"]),
                            ],
                            ['name'])

                        _logger.info('Attribute value #: %s', product_template_attribute_value_id)
                        if product_template_attribute_value_id:
                            ids_parent.append(product_template_attribute_value_id[0]['id'])

                if ids_parent:
                    _logger.info('IDS: %s', ids_parent)
                    relation_record[field_name] = ids_parent

            elif isinstance(field_value, (list, tuple)) and len(field_value) == 1:
                # If it's a single element list/tuple, unpack the single value
                relation_record[field_name] = field_value[0]

            elif field_name == 'object_id' and relation_record['object_id'].split(',')[0] == 'product.product':
                parent_id = product_product_id = False
                source_model, source_res_id = relation_record['object_id'].split(',')
                source_id = self.odoo_src.search_and_read(
                    source_model,
                    [
                        ('id', '=', source_res_id)
                    ],
                    ['name', 'product_tmpl_id']
                )
                if source_id:
                    product_product_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_product_product_{source_id[0]["id"]}'),
                            ('model', '=', 'product.product')],
                        ['res_id']
                    )
                if source_id:
                    if not product_product_id:
                        product_tmpl_id = self.odoo_dest.search_and_read(
                            'ir.model.data',
                            [
                                ('name', '=', f'source_product_template_{source_id[0]["product_tmpl_id"][0]}'),
                                ('model', '=', 'product.template')],
                            ['res_id']
                        )
                        _logger.info('product_tmpl_id: %s', product_tmpl_id)
                        if product_tmpl_id:
                            parent_id = self.odoo_dest.search_and_read(
                                'product.product',
                                [
                                    ('product_tmpl_id', '=', product_tmpl_id[0]['res_id'])
                                ],
                                ['product_prop_static_id', 'product_tmpl_id'],
                                limit=1
                            )
                    else:
                        parent_id = self.odoo_dest.search_and_read(
                            'product.product',
                            [
                                ('id', '=', product_product_id[0]['res_id'])
                            ],
                            ['product_prop_static_id'])
                if parent_id:
                    relation_record['product_prop_static_id'] = parent_id[0]['product_prop_static_id'][0]
                    existing_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_{self.source_model.replace(".", "_")}_{relation_record["id"]}'),
                            ('model', '=', self.source_model)
                        ],
                        ['res_id']
                    )
                    if not existing_id:
                        self.odoo_dest.odoo.env['ir.model.data'].create({
                            'name': f'source_{self.source_model.replace(".", "_")}_{relation_record["id"]}',
                            'model': self.source_model,
                            'module': 'remote_multi_company',
                            'res_id': relation_record['product_prop_static_id'],
                        })

                    del relation_record['object_id']
                    del relation_record['product_prop_static_id']
                else:
                    relation_record['block'] = True

            elif field_name == 'object_id' and relation_record['object_id'].split(',')[0] == 'product.template':
                parent_id = product_product_id = False
                source_model, source_res_id = relation_record['object_id'].split(',')
                source_id = self.odoo_src.search_and_read(
                    source_model,
                    [
                        ('id', '=', source_res_id)
                    ],
                    ['name']
                )
                if source_id:
                    product_product_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_product_template_{source_id[0]["id"]}'),
                            ('model', '=', 'product.template')],
                        ['res_id']
                    )
                if source_id:
                    parent_id = self.odoo_dest.search_and_read(
                        'product.template',
                        [
                            ('id', '=', product_product_id[0]['res_id'])
                        ],
                        ['product_prop_static_id'])
                if parent_id and parent_id[0]['product_prop_static_id']:
                    _logger.info('parent_id: %s', parent_id)
                    relation_record['product_prop_static_id'] = parent_id[0]['product_prop_static_id'][0]
                    existing_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_{self.source_model.replace(".", "_")}_{relation_record["id"]}'),
                            ('model', '=', self.source_model)
                        ],
                        ['res_id']
                    )
                    if not existing_id:
                        self.odoo_dest.odoo.env['ir.model.data'].create({
                            'name': f'source_{self.source_model.replace(".", "_")}_{relation_record["id"]}',
                            'model': self.source_model,
                            'module': 'remote_multi_company',
                            'res_id': relation_record['product_prop_static_id'],
                        })
                    del relation_record['object_id']
                    del relation_record['product_prop_static_id']
                else:
                    relation_record['block'] = True

    def process_record(self, active_model, active_record, relational_fields):
        for field in relational_fields:
            self.process_relation_field(active_record, field, active_model)

        # Check and modify the active record based on specific conditions
        if active_model == 'res.partner':  # Example for 'res.partner' active model
            # Check if 'company_type' is neither 'person' nor 'company'
            if active_record.get('type') == 'doctor':
                active_record['type'] = 'contact'
                active_record['medical_type'] = 'doctor'
            if active_record.get('type') == 'patient':
                active_record['type'] = 'contact'
                active_record['medical_type'] = 'patient'
            if active_record.get('type') == 'hospital':
                active_record['type'] = 'contact'
                active_record['medical_type'] = 'hospital'
            if active_record.get('l10n_bg_uic'):
                if not list(filter(str.isdigit, active_record['l10n_bg_uic'])):
                    active_record['l10n_bg_uic'] = active_record.get('vat')

                if not active_record['vat'] and not active_record['l10n_bg_uic']:
                    return active_record

                prefix = active_record['vat'] and active_record['vat'][:2] or active_record['l10n_bg_uic'][:2]
                if active_record.get('l10n_bg_uic') == active_record['vat'] \
                        and active_record['l10n_bg_uic'].upper().startswith('BG'):
                    active_record['l10n_bg_uic'] = active_record['l10n_bg_uic'][2:]
                if prefix.upper() == 'BG':
                    active_record['l10n_bg_uic_type'] = 'bg_uic'
                elif list(filter(str.isdigit, prefix)) and int(prefix) != 99 \
                        and len(active_record['l10n_bg_uic']) == 10 \
                        and active_record.get('country_id') and active_record['country_id'] == 22:
                    active_record['l10n_bg_uic_type'] = 'bg_egn'
                elif list(filter(str.isdigit, prefix)) and int(prefix) != 99 and active_record.get('country_id') \
                        and active_record['country_id'] == 22:
                    active_record['l10n_bg_uic_type'] = 'bg_uic'
                elif list(filter(str.isdigit, prefix)) and int(prefix) == 99:
                    active_record['l10n_bg_uic_type'] = 'bg_non_eu'
                else:
                    active_record['l10n_bg_uic_type'] = 'eu_vat'
            if active_record.get('vat') and active_record.get('parent_id'):
                del active_record['vat']
        elif active_model == 'product.attribute':
            active_record['create_variant'] = 'dynamic'
        elif active_model == 'product.pricelist.item' and active_record.get('base') \
                and active_record['base'] == 'competitorinfo':
            active_record['block'] = True
        elif active_record.get('currency_id') and active_record['currency_id'] == 27:
            active_record['currency_id'] = 26
        elif active_model == 'product.attribute.value' and self.target_model:
            ids_product = set([])
            attribute_id = self.odoo_dest.search_and_read(
                'ir.model.data',
                [
                    ('name', '=', f'source_product_attribute_{active_record["attribute_id"]}'),
                    ('model', '=', 'product.attribute')],
                ['res_id'])
            for product_id in active_record['product_ids']:
                id_product = self.odoo_dest.search_and_read(
                    'ir.model.data',
                    [
                        ('name', '=', f'source_product_product_{product_id}'),
                        ('model', '=', 'product.product')],
                    ['product_tmpl_id'])
                _logger.info('Product id: %s', id_product)
                ids_product.update([id_product[0]['product_tmpl_id']])
            attribute_line_id = self.odoo_dest.search_and_read(
                'product.template.attribute.line',
                [
                    ('attribute_id', '=', attribute_id[0]['res_id']),
                    ('product_tmpl_id', 'in', list(ids_product))
                ],
                ['attribute_id'],
                order='id')
            if attribute_line_id:
                active_record['attribute_line_id'] = attribute_line_id[0]['id']
        return active_record

    def process_step_mode_1(self, search_domains, base_domain, base_fields, field_mapping, relational_fields):
        # Load configuration from file
        last_id = 0
        start = True
        skips_ids = []
        if self.source_model == 'res.partner':
            source_parent_ids = self.odoo_src.search_and_read('res.company', [], ['partner_id'], order='id')
            _logger.info('Skip company ids: %s', source_parent_ids)
            parent_ids = [x['partner_id'][0] for x in source_parent_ids]
            child_ids = self.odoo_src.search_and_read('res.partner', [('parent_id', 'in', parent_ids)], [], order='id')
            parent_ids += [x['id'] for x in child_ids]
        elif self.source_model in ('product.category', 'product.product', 'product.uom.categ'):
            source_parent_ids = self.odoo_src.search_and_read(
                'ir.model.data',
                [
                    ('module', '!=', '__export__'),
                    ('model', '=', self.source_model)
                ],
                ['res_id'], order='id')
            parent_ids = [x['res_id'] for x in source_parent_ids]
        else:
            parent_ids = False

        for search_domain in search_domains:
            while start:
                if parent_ids:
                    search_domain += [('id', 'not in', parent_ids)]
                _logger.info('Domain %s', ['Search domain', ('id', '>', last_id)] + base_domain + search_domain)
                # Fetch data from source
                source_data = self.odoo_src.search_and_read(
                    self.source_model,
                    [('id', '>', last_id)] + base_domain + search_domain,
                    base_fields,
                    limit=1000,
                    order=self.order_field
                )

                if not source_data:
                    start = False
                    break
                # Process and import/update in destination
                for record in source_data:
                    last_id = record['id']
                    if self.source_model == 'product.properties.static':
                        if len([f"{k}:{v}" for k, v in record.items() if k not in ['id', 'object_id'] and v]) == 0 \
                                or not record['object_id']:
                            skips_ids.append(record['id'])
                            _logger.info("Skip record #: %s", record['id'])
                            continue

                    _logger.info(
                        'Record #: %s: %s: %s',
                        self.target_model or self.source_model,
                        [f"{k}:{v}" for k, v in record.items() if k not in ['id', 'object_id', 'image'] and v],
                        f"{record['id']}=>{last_id}")
                    mapped_record = self.map_fields(record, field_mapping)
                    processed_record = self.process_record(self.source_model, mapped_record, relational_fields)
                    if processed_record.get('block'):
                        continue
                    if processed_record.get('partner_doctor_id', None) is not None and not processed_record.get(
                            'partner_doctor_id'):
                        processed_record.update({'partner_doctor_id': processed_record.get('partner_id')})
                        _logger.info(f"Processed record is replaced with: {processed_record['partner_doctor_id']}")
                    _logger.info('Record to save #: %s', processed_record)
                    target_model = self.target_model or self.source_model
                    if self.source_model == 'product.product':
                        ids_str = self.odoo_dest.search_and_read(
                            'product.product',
                            [
                                ('product_tmpl_id', '=', processed_record['product_tmpl_id']),
                                ('combination_indices', '=',
                                 _ids2str(processed_record['product_template_attribute_value_ids']))
                            ],
                            ['name']
                        )
                        if ids_str:
                            _logger.info('Skip record %s', ids_str[0]['name'])
                            continue
                        if not processed_record['product_template_attribute_value_ids']:
                            continue
                    # Search for existing external_id in the destination database
                    existing_id = self.odoo_dest.search_and_read(
                        'ir.model.data',
                        [
                            ('name', '=', f'source_{self.source_model.replace(".", "_")}_{record["id"]}'),
                            ('model', '=', target_model)
                        ],
                        ['res_id']
                    )
                    _logger.info('existing_id: %s', existing_id)
                    # res_id = existing_id
                    if existing_id:
                        # Update existing record
                        self.odoo_dest.odoo.env[target_model].write(
                            existing_id[0]['res_id'], processed_record)
                    else:
                        # Create new record with external_id set
                        new_id = self.odoo_dest.odoo.env[target_model].create(processed_record)
                        self.odoo_dest.odoo.env['ir.model.data'].create({
                            'name': f'source_{self.source_model.replace(".", "_")}_{record["id"]}',
                            'model': target_model,
                            'module': 'remote_multi_company',
                            'res_id': new_id,
                        })
                        # res_id = new_id
        _logger.info("Skipped #: %s", skips_ids)

    def generate_data(self):
        search_domains = []
        base_fields = []
        field_mapping = {}
        relational_fields = []
        for domain in self.search_domains.sorted(lambda r: r.sequence):
            search_domains.append(domain.search_domain)

        for field in self.source_fields.sorted(lambda r: r.sequence):
            if field.skip:
                continue
            base_fields.append(field.field_name)
            if field.field_mapping:
                field_mapping[field.field_name] = field.field_mapping
            if field.relation:
                relational_fields.append(field.field_mapping)
        return search_domains, base_fields, field_mapping, relational_fields

    def migrate(self, steps, base_domain=False):
        for step in steps:
            record = self.search([('step', '=', step)])
            search_domains, base_fields, field_mapping, relational_fields = record.generate_data()
            if base_fields:
                record.process_step_mode_1(search_domains, base_domain, base_fields, field_mapping, relational_fields)


class BaseImportFields(models.Model):
    _name = 'base.migrate.import.fields'
    _description = 'Field for import'
    _order = 'sequence'

    base_field_id = fields.Many2one('base.migrate.import', string='Base', required=True, ondelete='cascade', index=True)
    field_name = fields.Char(string='Field name')
    skip = fields.Boolean(string='Skip field')
    relation = fields.Boolean(string='Relation')
    field_mapping = fields.Char(string='Field for mapping')
    search_field = fields.Char('Search field')
    compare_field = fields.Char('Compare field')
    sequence = fields.Integer(string='Sequence')
    languages = fields.Char(string='Languages')


class BaseImportDomains(models.Model):
    _name = 'base.migrate.import.domains'
    _description = 'Field for import'
    _order = 'sequence'

    base_field_id = fields.Many2one('base.migrate.import', string='Base', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(string='Sequence')
    search_domain = fields.Char('Search domain')
