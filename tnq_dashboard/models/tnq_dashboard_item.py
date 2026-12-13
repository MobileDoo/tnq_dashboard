"""Dashboard gadget.

Three kinds of gadgets:

* ``source``: displays an ``tnq.dashboard.source`` payload, optionally adapted
  to another display (e.g. a grouped aggregation shown as a table or a pie);
* ``records``: "Filter results" gadget: a model + domain rendered as a list
  of records the viewer can open;
* ``text``: free text written in Markdown (rendered client side).

``get_item_data`` is the only data entry point used by the client. It always
runs with the viewer's environment and never raises for data problems: errors
are returned as ``{"type": "error", "message": ...}`` so a broken gadget does
not break the whole dashboard.
"""
import logging
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import format_date
from odoo.tools.safe_eval import datetime as safe_datetime, dateutil as safe_dateutil, safe_eval, time as safe_time

_logger = logging.getLogger(__name__)

CHART_DISPLAYS = ['bar', 'line', 'area', 'pie', 'doughnut', 'stacked_bar', 'hbar']
DISPLAYS = [
    ('auto', 'Default'),
    ('number', 'Number'),
    ('bar', 'Bar chart'),
    ('hbar', 'Horizontal bar chart'),
    ('stacked_bar', 'Stacked bar chart'),
    ('line', 'Line chart'),
    ('area', 'Area chart'),
    ('pie', 'Pie chart'),
    ('doughnut', 'Doughnut chart'),
    ('table', 'Table'),
    ('gauge', 'Gauge'),
]
DATE_GRANULARITY_FORMATS = {
    'day': 'dd MMM yyyy',
    'week': "'W'w yyyy",
    'month': 'MMM yyyy',
    'quarter': 'QQQ yyyy',
    'year': 'yyyy',
}
ISO_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}')
RECORD_FIELD_FORMATS = {
    'integer': 'integer', 'float': 'float', 'monetary': 'float',
    'date': 'date', 'datetime': 'datetime', 'boolean': 'boolean',
}
MAX_RECORDS = 200


class OptDashboardItem(models.Model):
    _name = 'tnq.dashboard.item'
    _description = 'Dashboard gadget'
    _order = 'dashboard_id, y, x, id'

    dashboard_id = fields.Many2one('tnq.dashboard', required=True, index=True, ondelete='cascade')
    name = fields.Char(string='Title', translate=True)
    item_type = fields.Selection(
        [('source', 'Data source'), ('records', 'Filter results'), ('text', 'Text / Markdown')],
        string='Gadget type', required=True, default='source',
    )
    source_id = fields.Many2one('tnq.dashboard.source', string='Data source', ondelete='set null', index=True)
    display = fields.Selection(DISPLAYS, required=True, default='auto',
                               help="How the data is displayed; 'Default' uses the shape returned by the source.")
    x = fields.Integer(default=0)
    y = fields.Integer(default=0)
    w = fields.Integer(string='Width', default=4)
    h = fields.Integer(string='Height', default=3)
    config = fields.Json(
        help="Gadget settings: params (dict merged into the source params), groupby, measure, limit, order, "
             "target, min, max, thresholds, color; records gadgets: res_model, domain, fields, limit, order, "
             "date_field; text gadgets: text (Markdown).",
    )
    refresh_interval = fields.Integer(string='Auto refresh (minutes)', default=0)

    _size_positive = models.Constraint('CHECK(w > 0 AND h > 0 AND x >= 0 AND y >= 0)',
                                       'Gadget position and size must be positive.')

    @api.depends('name', 'source_id', 'item_type')
    def _compute_display_name(self):
        for item in self:
            item.display_name = item.name or item.source_id.name or dict(
                self._fields['item_type']._description_selection(self.env)).get(item.item_type)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'y' not in vals and vals.get('dashboard_id'):
                dashboard = self.env['tnq.dashboard'].browse(vals['dashboard_id'])
                vals['y'] = max([i.y + i.h for i in dashboard.item_ids] or [0])
        return super().create(vals_list)

    @api.constrains('item_type', 'source_id')
    def _check_source(self):
        for item in self:
            if item.item_type == 'source' and not item.source_id and not self.env.context.get('install_mode'):
                raise ValidationError(self.env._("A data source gadget needs a data source."))

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def _item_info(self):
        self.ensure_one()
        source = self.source_id
        return {
            'id': self.id,
            'name': self.name or '',
            'title': self.display_name,
            'item_type': self.item_type,
            'display': self.display,
            'x': self.x, 'y': self.y, 'w': self.w, 'h': self.h,
            'config': self.config or {},
            'refresh_interval': self.refresh_interval,
            'source': source and {
                'id': source.id, 'code': source.code, 'name': source.name,
                'category': source.category, 'payload_type': source.payload_type,
                'source_type': source.source_type, 'res_model': source.res_model,
                'groupby': source.groupby or '', 'measure': source.measure or '',
                'value_format': source.value_format,
                'allowed': source._tnq_user_allowed(),
            } or False,
        }

    def read_item_info(self):
        """Client-side description of the gadgets (after create / write)."""
        self.check_access('read')
        return [item._item_info() for item in self]

    def _export_json(self):
        self.ensure_one()
        return {
            'name': self.name or '',
            'item_type': self.item_type,
            'display': self.display,
            'source_code': self.source_id.code or False,
            'x': self.x, 'y': self.y, 'w': self.w, 'h': self.h,
            'config': self.config or {},
            'refresh_interval': self.refresh_interval,
        }

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def get_item_data(self, filters=None):
        """Payload of the gadget for the current user (never raises for data errors)."""
        self.ensure_one()
        try:
            self.check_access('read')
        except (AccessError, MissingError) as e:
            return self._error_payload(e)
        try:
            with self.env.cr.savepoint():
                return self._compute_payload(filters or {})
        except (AccessError, UserError, ValidationError, MissingError) as e:
            return self._error_payload(e)
        except Exception as e:  # noqa: BLE001 - a broken gadget must not break the dashboard
            _logger.exception("Dashboard gadget %s (%s) failed", self.id, self.display_name)
            return self._error_payload(e, generic=True)

    def _error_payload(self, error, generic=False):
        message = self.env._("This gadget could not be loaded.") if generic else (
            getattr(error, 'args', None) and str(error.args[0]) or str(error))
        return {'type': 'error', 'message': message,
                'detail': str(error) if generic and self.env.user.has_group('base.group_no_one') else ''}

    def _filters_env(self, filters):
        """Viewer environment, restricted to the companies picked in the filters."""
        company_ids = [int(c) for c in (filters or {}).get('company_ids') or []]
        allowed = [c for c in company_ids if c in self.env.user.company_ids.ids]
        if allowed:
            return self.with_context(allowed_company_ids=allowed)
        return self

    def _compute_payload(self, filters):
        item = self._filters_env(filters)
        if item.item_type == 'text':
            return {'type': 'text', 'markdown': (item.config or {}).get('text') or ''}
        params = item.dashboard_id._filters_to_params(filters)
        explicit_companies = bool((filters or {}).get('company_ids'))
        if item.item_type == 'records':
            return item._records_payload(params, explicit_companies)
        return item._source_payload(params, explicit_companies)

    def _extra_filter_domain(self, model, params, explicit_companies):
        """Department / company filters for models that have such fields."""
        domain = Domain.TRUE
        if params.get('department_id') and 'department_id' in model._fields \
                and model._fields['department_id'].comodel_name == 'hr.department':
            domain &= Domain('department_id', 'child_of', params['department_id'])
        if explicit_companies and 'company_id' in model._fields \
                and model._fields['company_id'].type == 'many2one' and model._fields['company_id'].store:
            domain &= Domain('company_id', 'in', params['company_ids'] + [False])
        return domain

    # -- source gadgets -------------------------------------------------
    def _source_payload(self, params, explicit_companies=False):
        source = self.source_id
        if not source:
            raise UserError(self.env._("The data source of this gadget no longer exists."))
        config = self.config or {}
        if isinstance(config.get('params'), dict):
            params.update(config['params'])
        for key in ('groupby', 'measure', 'limit', 'order'):
            if config.get(key):
                params[key] = config[key]
        if self.display in CHART_DISPLAYS:
            params['chart'] = 'bar' if self.display == 'hbar' else self.display
        if source.source_type == 'read_group':
            model = self.env[source.res_model]
            extra = self._extra_filter_domain(model, params, explicit_companies)
            if not extra.is_true():
                if params.get('extra_domain'):
                    extra &= Domain(params['extra_domain'])
                params['extra_domain'] = list(extra)
        payload = source.get_data(params)
        if not isinstance(payload, dict) or 'type' not in payload:
            raise UserError(self.env._("The data source returned an invalid payload."))
        if source.source_type == 'read_group' and payload.get('type') == 'chart':
            self._prettify_labels(payload, source, params.get('groupby', source.groupby))
        payload = self._adapt_payload(payload, self.display, config)
        if payload.get('format') == 'currency' and not payload.get('currency_id'):
            payload['currency_id'] = self.env.company.currency_id.id
        return payload

    def _prettify_labels(self, payload, source, groupby):
        """Human labels for read_group charts (selection labels, dates)."""
        if not groupby:
            return
        fname, _sep, granularity = groupby.partition(':')
        field = self.env[source.res_model]._fields.get(fname.split('.')[0])
        labels = payload.get('labels') or []
        if field and field.type == 'selection' and '.' not in fname:
            selection = dict(field._description_selection(self.env))
            payload['labels'] = [selection.get(label, label) for label in labels]
        elif field and field.type in ('date', 'datetime'):
            date_format = DATE_GRANULARITY_FORMATS.get(granularity or 'month')
            payload['labels'] = [
                format_date(self.env, label[:10], date_format=date_format)
                if isinstance(label, str) and ISO_DATE.match(label) else label
                for label in labels
            ]
        payload['labels'] = [self.env._("Undefined") if label == 'None' else label
                             for label in payload['labels']]

    @api.model
    def _adapt_payload(self, payload, display, config):
        """Convert a payload to the display chosen on the gadget."""
        config = config or {}
        ptype = payload.get('type')
        if config.get('target') not in (None, '', False) and ptype in ('number', 'gauge'):
            payload['target'] = float(config['target'])
        if not display or display == 'auto':
            return payload
        if ptype == 'chart':
            if display in CHART_DISPLAYS:
                return dict(payload, chart=display)
            datasets = payload.get('datasets') or []
            if display == 'table':
                columns = [{'key': 'label', 'label': config.get('label_title') or self.env._("Label")}]
                columns += [{'key': 'v%s' % i, 'label': ds.get('label') or '', 'format': payload.get('format')}
                            for i, ds in enumerate(datasets)]
                rows = []
                for idx, label in enumerate(payload.get('labels') or []):
                    row = {'label': label}
                    for i, ds in enumerate(datasets):
                        data = ds.get('data') or []
                        row['v%s' % i] = data[idx] if idx < len(data) else 0
                    rows.append(row)
                return {'type': 'table', 'columns': columns, 'rows': rows, 'format': payload.get('format'),
                        'currency_id': payload.get('currency_id')}
            if display in ('number', 'gauge'):
                total = sum((datasets[0].get('data') or []) if datasets else [])
                payload = {'type': 'number', 'value': total, 'format': payload.get('format'),
                           'currency_id': payload.get('currency_id'), 'target': payload.get('target')}
                ptype = 'number'
        if ptype == 'number' and display == 'gauge':
            maximum = config.get('max') or payload.get('target') or 100
            return {
                'type': 'gauge', 'value': payload.get('value') or 0,
                'min': config.get('min') or 0, 'max': maximum,
                'target': payload.get('target'),
                'thresholds': config.get('thresholds') or [],
                'format': payload.get('format'), 'unit': payload.get('unit'),
                'currency_id': payload.get('currency_id'),
            }
        if ptype == 'gauge' and display == 'number':
            return {'type': 'number', 'value': payload.get('value') or 0, 'format': payload.get('format'),
                    'unit': payload.get('unit'), 'target': payload.get('target')}
        if ptype == 'gauge' and config.get('thresholds'):
            payload['thresholds'] = config['thresholds']
        return payload

    # -- records gadgets ("Filter results") ----------------------------
    def _records_domain_context(self):
        return {
            'uid': self.env.uid,
            'user': self.env.user,
            'context_today': lambda: fields.Date.context_today(self),
            'datetime': safe_datetime,
            'dateutil': safe_dateutil,
            'relativedelta': safe_dateutil.relativedelta.relativedelta,
            'time': safe_time,
            'company_ids': self.env.companies.ids,
        }

    def _records_payload(self, params, explicit_companies=False):
        config = self.config or {}
        res_model = config.get('res_model')
        if not res_model or res_model not in self.env:
            raise UserError(self.env._("Choose a model for this gadget."))
        model = self.env[res_model]
        if model._abstract or model._transient:
            raise UserError(self.env._("The model %s cannot be listed.", res_model))
        model.check_access('read')
        domain = Domain(safe_eval(config.get('domain') or '[]', self._records_domain_context()))
        date_field = config.get('date_field')
        if date_field and date_field in model._fields:
            if params.get('date_from'):
                domain &= Domain(date_field, '>=', params['date_from'])
            if params.get('date_to'):
                domain &= Domain(date_field, '<=', params['date_to'])
        domain &= self._extra_filter_domain(model, params, explicit_companies)

        fields_info = model.fields_get(attributes=['string', 'type', 'selection'])
        requested = [f for f in (config.get('fields') or []) if f in fields_info] or ['display_name']
        limit = min(int(config.get('limit') or 20), MAX_RECORDS)
        order = config.get('order') or None
        records = model.search_read(domain, requested, limit=limit, order=order)
        count = model.search_count(domain, limit=10000)

        columns = []
        for fname in requested:
            info = fields_info[fname]
            columns.append({'key': fname, 'label': info.get('string') or fname,
                            'format': RECORD_FIELD_FORMATS.get(info['type'], 'char')})
        # x2many columns show the related names (e.g. task assignees), not a bare count
        x2many_names = {}
        for fname in requested:
            if fields_info[fname]['type'] in ('one2many', 'many2many'):
                ids = {rid for record in records for rid in (record.get(fname) or [])}
                related = self.env[model._fields[fname].comodel_name].browse(ids)
                related = related._filtered_access('read')
                x2many_names[fname] = {rec.id: rec.display_name for rec in related}
        rows = []
        for record in records:
            row = {'id': record['id']}
            for fname in requested:
                info = fields_info[fname]
                value = record.get(fname)
                if info['type'] == 'many2one':
                    value = value[1] if value else ''
                elif info['type'] in ('one2many', 'many2many'):
                    names = [x2many_names[fname][rid] for rid in (value or []) if rid in x2many_names[fname]]
                    value = ', '.join(names[:3]) + (' +%d' % (len(names) - 3) if len(names) > 3 else '')
                elif info['type'] == 'selection':
                    value = dict(info.get('selection') or []).get(value, value or '')
                elif value is False and info['type'] not in ('boolean', 'integer', 'float', 'monetary'):
                    value = ''
                row[fname] = value
            rows.append(row)
        return {
            'type': 'table',
            'columns': columns,
            'rows': rows,
            'res_model': res_model,
            'count': count,
            'action': {
                'type': 'ir.actions.act_window',
                'name': self.name or model._description,
                'res_model': res_model,
                'views': [[False, 'list'], [False, 'form']],
                'domain': list(domain),
            },
        }
