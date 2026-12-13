from odoo import api, fields, models


class MailActivity(models.Model):
    _inherit = 'mail.activity'

    @api.model
    def _tnq_dash_my_activities(self, params):
        """Table of the current user's next activities (overdue first)."""
        limit = int(params.get('limit') or 10)
        activities = self.search([('user_id', '=', self.env.uid)], order='date_deadline asc, id asc', limit=limit)
        today = fields.Date.context_today(self)
        rows = []
        for activity in activities:
            rows.append({
                'id': activity.id,
                'deadline': fields.Date.to_string(activity.date_deadline),
                'type': activity.activity_type_id.name or '',
                'summary': activity.summary or activity.res_name or '',
                'document': activity.res_name or '',
                'late': bool(activity.date_deadline and activity.date_deadline < today),
            })
        return {
            'type': 'table',
            'columns': [
                {'key': 'deadline', 'label': self.env._("Due date"), 'format': 'date'},
                {'key': 'type', 'label': self.env._("Type")},
                {'key': 'summary', 'label': self.env._("Summary")},
                {'key': 'document', 'label': self.env._("Document")},
            ],
            'rows': rows,
            'res_model': 'mail.activity',
            'row_class_field': 'late',
        }

    @api.model
    def _tnq_dash_activity_completion(self, params):
        """Share of the current user's activities that are not overdue (gauge)."""
        today = fields.Date.context_today(self)
        total = self.search_count([('user_id', '=', self.env.uid)])
        late = self.search_count([('user_id', '=', self.env.uid), ('date_deadline', '<', today)])
        value = round(100.0 * (total - late) / total, 1) if total else 100.0
        return {
            'type': 'gauge', 'value': value, 'min': 0, 'max': 100, 'unit': '%', 'format': 'percent',
            'thresholds': [{'value': 60, 'color': 'danger'}, {'value': 85, 'color': 'warning'},
                           {'value': 100, 'color': 'success'}],
            'help': self.env._("%(late)s overdue out of %(total)s activities", late=late, total=total),
        }
