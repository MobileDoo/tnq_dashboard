from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    tnq_default_dashboard_id = fields.Many2one(
        'tnq.dashboard', string='Default dashboard', ondelete='set null',
        help="Dashboard opened by Optimize > Dashboards > My dashboards.",
    )
