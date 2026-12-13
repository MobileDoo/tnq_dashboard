"""Configurable dashboards for the Optimize suite.

A dashboard is a set of *gadgets* (``tnq.dashboard.item``) laid out on a grid
of ``columns`` columns. Gadgets display ``tnq.dashboard.source`` payloads (see
tnq_base) that are always computed with the *viewer's* environment, so record
rules and the source group restrictions apply to whoever looks at it.

Access model (see security/ir.access.csv):

* the owner reads and edits their dashboards;
* users and groups in ``share_user_ids`` / ``share_group_ids`` read them only
  (they can "duplicate to edit");
* templates (``is_template``) are readable by every internal user and editable
  by executives (and system administrators).
"""
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

EXPORT_FORMAT = 'tnq_dashboard'
EXPORT_VERSION = 1

DATE_RANGES = [
    ('this_month', 'This month'),
    ('last_month', 'Last month'),
    ('this_quarter', 'This quarter'),
    ('this_year', 'This year'),
    ('last_year', 'Last year'),
    ('last_30', 'Last 30 days'),
    ('last_90', 'Last 90 days'),
    ('last_365', 'Last 12 months'),
    ('custom', 'Custom range'),
    ('all', 'All time'),
]
INDUSTRIES = [
    ('general', 'General'),
    ('manufacturing', 'Manufacturing'),
    ('it_outsourcing', 'IT Outsourcing'),
    ('services', 'Services'),
    ('trading', 'Trading & Distribution'),
    ('other', 'Other'),
]


def resolve_date_range(range_key, today, date_from=None, date_to=None):
    """Return ``(date_from, date_to)`` (``date`` objects or ``None``) for a
    relative range key, ``today`` being the reference day."""
    if range_key == 'this_month':
        start = today.replace(day=1)
        return start, start + relativedelta(months=1, days=-1)
    if range_key == 'last_month':
        start = today.replace(day=1) - relativedelta(months=1)
        return start, start + relativedelta(months=1, days=-1)
    if range_key == 'this_quarter':
        start = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
        return start, start + relativedelta(months=3, days=-1)
    if range_key == 'this_year':
        return date(today.year, 1, 1), date(today.year, 12, 31)
    if range_key == 'last_year':
        return date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)
    if range_key == 'last_30':
        return today - timedelta(days=29), today
    if range_key == 'last_90':
        return today - timedelta(days=89), today
    if range_key == 'last_365':
        return today - relativedelta(years=1) + timedelta(days=1), today
    if range_key == 'custom':
        return (fields.Date.to_date(date_from) if date_from else None,
                fields.Date.to_date(date_to) if date_to else None)
    return None, None


class OptDashboard(models.Model):
    _name = 'tnq.dashboard'
    _description = 'Dashboard'
    _order = 'is_template, sequence, name, id'

    name = fields.Char(required=True, translate=True)
    description = fields.Text(translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    owner_id = fields.Many2one(
        'res.users', string='Owner', required=True, index=True, ondelete='cascade',
        default=lambda self: self.env.user,
    )
    columns = fields.Integer(string='Grid columns', default=12, required=True)
    is_template = fields.Boolean(string='Template', index=True,
                                 help="Templates are visible to every user in the template gallery.")
    industry = fields.Selection(INDUSTRIES, default='general', required=True)
    preview_image = fields.Image(max_width=512, max_height=512)
    item_ids = fields.One2many('tnq.dashboard.item', 'dashboard_id', string='Gadgets', copy=True)
    item_count = fields.Integer(compute='_compute_item_count')
    share_user_ids = fields.Many2many(
        'res.users', 'tnq_dashboard_share_user_rel', 'dashboard_id', 'user_id',
        string='Shared with users', help="These users can view (not edit) the dashboard.",
    )
    share_group_ids = fields.Many2many(
        'res.groups', 'tnq_dashboard_share_group_rel', 'dashboard_id', 'group_id',
        string='Shared with groups', help="Members of these groups can view (not edit) the dashboard.",
    )
    favorite_user_ids = fields.Many2many(
        'res.users', 'tnq_dashboard_favorite_rel', 'dashboard_id', 'user_id', string='Favorite of',
    )
    is_favorite = fields.Boolean(compute='_compute_is_favorite')
    refresh_interval = fields.Integer(
        string='Auto refresh (minutes)', default=0, help="Reload every gadget periodically; 0 disables it.",
    )
    # default global filters
    date_range = fields.Selection(DATE_RANGES, string='Default period', default='this_month', required=True)
    date_from = fields.Date(string='From')
    date_to = fields.Date(string='To')
    filter_department_id = fields.Integer(
        string='Default department',
        help="Id of an hr.department (only used when the HR app is installed).",
    )
    filter_company_ids = fields.Many2many('res.company', string='Default companies')
    can_edit = fields.Boolean(compute='_compute_can_edit')
    is_mine = fields.Boolean(compute='_compute_can_edit')

    _columns_range = models.Constraint('CHECK(columns BETWEEN 1 AND 24)', 'The grid must have between 1 and 24 columns.')

    @api.depends('item_ids')
    def _compute_item_count(self):
        for dashboard in self:
            dashboard.item_count = len(dashboard.item_ids)

    @api.depends_context('uid')
    @api.depends('favorite_user_ids')
    def _compute_is_favorite(self):
        for dashboard in self:
            dashboard.is_favorite = self.env.user in dashboard.favorite_user_ids

    @api.depends_context('uid')
    @api.depends('owner_id', 'is_template')
    def _compute_can_edit(self):
        for dashboard in self:
            dashboard.is_mine = dashboard.owner_id == self.env.user
            dashboard.can_edit = bool(dashboard.id) and dashboard.has_access('write')

    @api.constrains('date_range', 'date_from', 'date_to')
    def _check_dates(self):
        for dashboard in self:
            if dashboard.date_from and dashboard.date_to and dashboard.date_from > dashboard.date_to:
                raise ValidationError(self.env._("The start date must be before the end date."))

    # ------------------------------------------------------------------
    # Template protection: only executives / admins publish templates
    # ------------------------------------------------------------------
    @api.model
    def _tnq_can_manage_templates(self):
        return self.env.su or self.env.user.has_group('tnq_base.group_executive') \
            or self.env.user.has_group('base.group_system')

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('is_template') for vals in vals_list) and not self._tnq_can_manage_templates():
            raise AccessError(self.env._("Only executives can create dashboard templates."))
        return super().create(vals_list)

    def write(self, vals):
        if 'is_template' in vals and not self._tnq_can_manage_templates():
            if any(d.is_template != bool(vals['is_template']) for d in self):
                raise AccessError(self.env._("Only executives can publish or unpublish dashboard templates."))
        return super().write(vals)

    def copy_data(self, default=None):
        default = dict(default or {})
        vals_list = super().copy_data(default)
        for dashboard, vals in zip(self, vals_list):
            if 'name' not in default:
                vals['name'] = self.env._("%s (copy)", dashboard.name)
            if 'is_template' not in default:
                vals['is_template'] = False
            if 'owner_id' not in default:
                vals['owner_id'] = self.env.uid
            vals.setdefault('share_user_ids', [])
            vals.setdefault('share_group_ids', [])
            vals['favorite_user_ids'] = []
        return vals_list

    # ------------------------------------------------------------------
    # Filters
    # ------------------------------------------------------------------
    def _default_filters(self):
        self.ensure_one()
        return {
            'date_range': self.date_range or 'this_month',
            'date_from': fields.Date.to_string(self.date_from) if self.date_from else False,
            'date_to': fields.Date.to_string(self.date_to) if self.date_to else False,
            'department_id': self.filter_department_id or False,
            'company_ids': self.filter_company_ids.ids,
        }

    @api.model
    def _filters_to_params(self, filters):
        """Translate the global filters of the client into source params."""
        filters = filters or {}
        params = {}
        today = fields.Date.context_today(self)
        date_from, date_to = resolve_date_range(
            filters.get('date_range') or 'this_month', today,
            filters.get('date_from'), filters.get('date_to'),
        )
        if date_from:
            params['date_from'] = fields.Date.to_string(date_from)
        if date_to:
            params['date_to'] = fields.Date.to_string(date_to)
        company_ids = [int(c) for c in filters.get('company_ids') or []]
        allowed = self.env.user.company_ids.ids
        company_ids = [c for c in company_ids if c in allowed]
        params['company_ids'] = company_ids or self.env.companies.ids
        if filters.get('department_id'):
            params['department_id'] = int(filters['department_id'])
        return params

    @api.model
    def get_filter_options(self):
        """Choices for the header filters (only what the viewer can read)."""
        departments = []
        if 'hr.department' in self.env and self.env['hr.department'].has_access('read'):
            departments = [
                {'id': d.id, 'name': d.display_name}
                for d in self.env['hr.department'].search([], limit=200)
            ]
        companies = [{'id': c.id, 'name': c.name} for c in self.env.user.company_ids]
        return {
            'date_ranges': [
                {'id': key, 'name': label}
                for key, label in self._fields['date_range']._description_selection(self.env)
            ],
            'departments': departments,
            'companies': companies if len(companies) > 1 else [],
        }

    # ------------------------------------------------------------------
    # Client action API
    # ------------------------------------------------------------------
    def _dashboard_summary(self):
        return [{
            'id': d.id, 'name': d.name, 'is_template': d.is_template, 'is_mine': d.is_mine,
            'is_favorite': d.is_favorite, 'owner': d.owner_id.name, 'industry': d.industry,
            'description': d.description or '', 'item_count': d.item_count,
            'has_preview': bool(d.preview_image),
        } for d in self]

    @api.model
    def get_my_dashboards(self):
        """Dashboards listed in the switcher, plus the user's default one."""
        user = self.env.user
        mine = self.search([('owner_id', '=', user.id), ('is_template', '=', False)])
        shared = self.search([('owner_id', '!=', user.id), ('is_template', '=', False)])
        default = user.sudo().tnq_default_dashboard_id
        default_id = default.id if default and default.has_access('read') else False
        return {
            'mine': mine._dashboard_summary(),
            'shared': shared._dashboard_summary(),
            'default_id': default_id,
            'can_manage_templates': self._tnq_can_manage_templates(),
        }

    @api.model
    def get_landing_dashboard_id(self):
        """Dashboard opened by the menu: default, else favorite, else first own, else first shared."""
        info = self.get_my_dashboards()
        if info['default_id']:
            return info['default_id']
        candidates = info['mine'] + info['shared']
        favorite = next((d for d in candidates if d['is_favorite']), None)
        if favorite:
            return favorite['id']
        return candidates[0]['id'] if candidates else False

    @api.model
    def get_templates(self):
        """Template gallery grouped by industry."""
        labels = dict(self._fields['industry']._description_selection(self.env))
        templates = self.search([('is_template', '=', True)])
        groups = {}
        for tmpl in templates:
            groups.setdefault(tmpl.industry, []).extend(tmpl._dashboard_summary())
        order = [key for key, _label in self._fields['industry']._description_selection(self.env)]
        return [
            {'industry': key, 'label': labels.get(key, key), 'templates': groups[key]}
            for key in order if key in groups
        ]

    def get_dashboard_data(self):
        """Everything the client needs to render one dashboard."""
        self.ensure_one()
        self.check_access('read')
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description or '',
            'columns': self.columns or 12,
            'is_template': self.is_template,
            'is_mine': self.is_mine,
            'is_favorite': self.is_favorite,
            'can_edit': self.can_edit,
            'owner': self.owner_id.name,
            'refresh_interval': self.refresh_interval,
            'filters': self._default_filters(),
            'is_default': self.env.user.sudo().tnq_default_dashboard_id == self,
            'items': [item._item_info() for item in self.item_ids],
        }

    def save_layout(self, layout):
        """Persist gadget positions: ``layout`` is a list of {id, x, y, w, h}."""
        self.ensure_one()
        self.check_access('write')
        items = {item.id: item for item in self.item_ids}
        for entry in layout or []:
            item = items.get(entry.get('id'))
            if not item:
                continue
            vals = {key: max(0, int(entry[key])) for key in ('x', 'y', 'w', 'h') if key in entry}
            vals = {key: value for key, value in vals.items() if item[key] != value}
            if vals:
                item.write(vals)
        return True

    def save_default_filters(self, filters):
        """Store the header filters as the dashboard defaults (editors only)."""
        self.ensure_one()
        self.check_access('write')
        filters = filters or {}
        date_range = filters.get('date_range')
        self.write({
            'date_range': date_range if date_range in dict(DATE_RANGES) else 'this_month',
            'date_from': filters.get('date_from') or False if date_range == 'custom' else False,
            'date_to': filters.get('date_to') or False if date_range == 'custom' else False,
            'filter_department_id': int(filters.get('department_id') or 0),
            'filter_company_ids': [fields.Command.set(
                [int(c) for c in filters.get('company_ids') or [] if int(c) in self.env.user.company_ids.ids])],
        })
        return True

    def action_toggle_favorite(self):
        self.ensure_one()
        self.check_access('read')
        user = self.env.user
        if user in self.favorite_user_ids:
            self.sudo().favorite_user_ids = [fields.Command.unlink(user.id)]
        else:
            self.sudo().favorite_user_ids = [fields.Command.link(user.id)]
        return self.is_favorite

    def action_set_default(self):
        """Make this dashboard the landing dashboard of the current user."""
        self.ensure_one()
        self.check_access('read')
        self.env.user.sudo().tnq_default_dashboard_id = self
        return True

    def action_duplicate(self):
        """Copy a dashboard (own, shared or template) into a new personal dashboard."""
        self.ensure_one()
        self.check_access('read')
        data = self.export_json()
        if not self.is_template:
            data['name'] = self.env._("%s (copy)", self.name)
        result = self.import_json(data)
        return result['id']

    def action_create_from_template(self):
        self.ensure_one()
        if not self.is_template:
            raise UserError(self.env._("%s is not a template.", self.name))
        return self.action_duplicate()

    def action_open(self):
        """Open the dashboard in the client action (used from list views)."""
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'tnq_dashboard.dashboard',
            'name': self.name,
            'params': {'dashboard_id': self.id},
        }

    # ------------------------------------------------------------------
    # JSON export / import
    # ------------------------------------------------------------------
    def export_json(self):
        self.ensure_one()
        self.check_access('read')
        return {
            'format': EXPORT_FORMAT,
            'version': EXPORT_VERSION,
            'name': self.name,
            'description': self.description or '',
            'columns': self.columns,
            'industry': self.industry,
            'refresh_interval': self.refresh_interval,
            'date_range': self.date_range,
            'date_from': fields.Date.to_string(self.date_from) if self.date_from else False,
            'date_to': fields.Date.to_string(self.date_to) if self.date_to else False,
            'items': [item._export_json() for item in self.item_ids],
        }

    @api.model
    def import_json(self, data):
        """Create a personal dashboard from exported JSON.

        Gadgets whose source is unknown, or not allowed for the current user,
        are skipped and reported in ``warnings``.
        Returns ``{'id': new_dashboard_id, 'warnings': [..]}``.
        """
        if not isinstance(data, dict) or data.get('format') != EXPORT_FORMAT:
            raise UserError(self.env._("This file is not an Optimize dashboard export."))
        if int(data.get('version') or 0) > EXPORT_VERSION:
            raise UserError(self.env._("This dashboard was exported by a newer version and cannot be imported."))
        Source = self.env['tnq.dashboard.source']
        Item = self.env['tnq.dashboard.item']
        item_types = dict(Item._fields['item_type'].selection)
        displays = dict(Item._fields['display'].selection)
        warnings = []
        items_vals = []
        for entry in data.get('items') or []:
            if not isinstance(entry, dict):
                continue
            item_type = entry.get('item_type') or 'source'
            if item_type not in item_types:
                warnings.append(self.env._("Unknown gadget type %s skipped.", item_type))
                continue
            vals = {
                'name': entry.get('name') or '',
                'item_type': item_type,
                'display': entry.get('display') if entry.get('display') in displays else 'auto',
                'x': max(0, int(entry.get('x') or 0)),
                'y': max(0, int(entry.get('y') or 0)),
                'w': max(1, int(entry.get('w') or 4)),
                'h': max(1, int(entry.get('h') or 3)),
                'config': entry.get('config') if isinstance(entry.get('config'), dict) else {},
                'refresh_interval': max(0, int(entry.get('refresh_interval') or 0)),
            }
            if item_type == 'source':
                source = Source.search([('code', '=', entry.get('source_code'))], limit=1)
                if not source:
                    warnings.append(self.env._("Gadget “%(name)s” skipped: unknown data source %(code)s.",
                                               name=vals['name'], code=entry.get('source_code')))
                    continue
                if not source._tnq_user_allowed():
                    warnings.append(self.env._("Gadget “%s” skipped: you cannot use its data source.", vals['name']))
                    continue
                vals['source_id'] = source.id
            items_vals.append(fields.Command.create(vals))
        industry = data.get('industry')
        dashboard = self.create({
            'name': data.get('name') or self.env._("Imported dashboard"),
            'description': data.get('description') or False,
            'columns': min(24, max(1, int(data.get('columns') or 12))),
            'industry': industry if industry in dict(INDUSTRIES) else 'general',
            'refresh_interval': max(0, int(data.get('refresh_interval') or 0)),
            'date_range': data.get('date_range') if data.get('date_range') in dict(DATE_RANGES) else 'this_month',
            'date_from': data.get('date_from') or False,
            'date_to': data.get('date_to') or False,
            'owner_id': self.env.uid,
            'item_ids': items_vals,
        })
        return {'id': dashboard.id, 'warnings': warnings}
