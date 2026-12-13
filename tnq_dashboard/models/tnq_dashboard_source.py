from odoo import api, models


class OptDashboardSource(models.Model):
    _inherit = 'tnq.dashboard.source'

    @api.model
    def get_library_sources(self):
        """``get_available_sources`` plus what the gadget editor needs
        (model, default groupby / measure) — tnq_base's contract is unchanged."""
        sources = self.get_available_sources()
        extra = {s.id: s for s in self.browse([s['id'] for s in sources])}
        for data in sources:
            src = extra[data['id']]
            data.update({
                'res_model': src.res_model,
                'groupby': src.groupby or '',
                'measure': src.measure or '',
            })
        return sources
