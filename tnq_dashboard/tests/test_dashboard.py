import re
from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.tnq_dashboard.models.tnq_dashboard import resolve_date_range


@tagged('post_install', '-at_install')
class OptDashboardCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Dashboard = cls.env['tnq.dashboard']
        cls.Item = cls.env['tnq.dashboard.item']
        cls.Source = cls.env['tnq.dashboard.source']
        cls.company = cls.env.company
        cls.company2 = cls.env['res.company'].create({'name': 'Second test company'})
        cls.owner = new_test_user(cls.env, login='tnq_dash_owner', groups='base.group_user')
        cls.viewer = new_test_user(cls.env, login='tnq_dash_viewer', groups='base.group_user')
        cls.other = new_test_user(cls.env, login='tnq_dash_other', groups='base.group_user')
        cls.multi = new_test_user(cls.env, login='tnq_dash_multi', groups='base.group_user',
                                  company_ids=[(6, 0, (cls.company | cls.company2).ids)])
        cls.executive = new_test_user(cls.env, login='tnq_dash_exec',
                                      groups='base.group_user,tnq_base.group_executive')
        cls.src_partners = cls.Source.create({
            'name': 'OPTDASH partners', 'code': 'test.optdash_partners', 'category': 'Test',
            'res_model': 'res.partner', 'measure': '__count',
            'domain': "[('name', '=like', 'OPTDASH%')]",
        })
        cls.src_admin_only = cls.Source.create({
            'name': 'Admin only', 'code': 'test.optdash_admin_only', 'category': 'Test',
            'res_model': 'res.partner', 'measure': '__count',
            'group_ids': [(4, cls.env.ref('base.group_system').id)],
        })
        cls.dashboard = cls.Dashboard.with_user(cls.owner).create({
            'name': 'Owner dashboard',
            'item_ids': [
                (0, 0, {'name': 'Partners', 'source_id': cls.src_partners.id, 'x': 0, 'y': 0, 'w': 3, 'h': 2}),
                (0, 0, {'name': 'Note', 'item_type': 'text', 'config': {'text': '**hi**'},
                        'x': 3, 'y': 0, 'w': 4, 'h': 2}),
            ],
        })


class TestDashboardAccess(OptDashboardCase):

    def test_owner_and_private(self):
        self.assertEqual(self.dashboard.owner_id, self.owner)
        self.assertTrue(self.dashboard.with_user(self.owner).can_edit)
        with self.assertRaises(AccessError):
            self.dashboard.with_user(self.other).get_dashboard_data()
        self.assertFalse(self.Dashboard.with_user(self.other).search([('id', '=', self.dashboard.id)]))
        with self.assertRaises(AccessError):
            self.dashboard.item_ids.with_user(self.other).read(['name'])

    def test_share_with_user_is_read_only(self):
        self.dashboard.with_user(self.owner).share_user_ids = [(4, self.viewer.id)]
        data = self.dashboard.with_user(self.viewer).get_dashboard_data()
        self.assertFalse(data['can_edit'])
        self.assertFalse(data['is_mine'])
        self.assertEqual(len(data['items']), 2)
        with self.assertRaises(AccessError):
            self.dashboard.with_user(self.viewer).write({'name': 'Hacked'})
        with self.assertRaises(AccessError):
            self.dashboard.item_ids[0].with_user(self.viewer).write({'x': 5})
        with self.assertRaises(AccessError):
            self.Item.with_user(self.viewer).create({
                'dashboard_id': self.dashboard.id, 'item_type': 'text', 'config': {'text': 'x'},
            })
        with self.assertRaises(AccessError):
            self.dashboard.with_user(self.viewer).save_layout([{'id': self.dashboard.item_ids[0].id, 'x': 4}])
        shared = self.Dashboard.with_user(self.viewer).get_my_dashboards()['shared']
        self.assertIn(self.dashboard.id, [d['id'] for d in shared])

    def test_share_with_group(self):
        group = self.env['res.groups'].create({'name': 'OPTDASH readers', 'user_ids': [(4, self.other.id)]})
        self.dashboard.with_user(self.owner).share_group_ids = [(4, group.id)]
        self.assertEqual(self.dashboard.with_user(self.other).get_dashboard_data()['id'], self.dashboard.id)
        with self.assertRaises(AccessError):
            self.dashboard.with_user(self.viewer).get_dashboard_data()

    def test_templates(self):
        template = self.env.ref('tnq_dashboard.template_my_work')
        # every internal user reads templates, only executives edit them
        self.assertTrue(template.with_user(self.other).get_dashboard_data()['items'])
        self.assertFalse(template.with_user(self.other).can_edit)
        with self.assertRaises(AccessError):
            template.with_user(self.other).write({'name': 'Mine now'})
        template.with_user(self.executive).write({'description': 'Updated by the CTO'})
        self.assertTrue(template.with_user(self.executive).can_edit)
        # a regular user cannot publish templates
        with self.assertRaises(AccessError):
            self.Dashboard.with_user(self.owner).create({'name': 'Fake template', 'is_template': True})
        with self.assertRaises(AccessError):
            self.dashboard.with_user(self.owner).write({'is_template': True})
        new_template = self.Dashboard.with_user(self.executive).create({'name': 'Exec template', 'is_template': True})
        self.assertTrue(new_template.is_template)
        groups = self.Dashboard.with_user(self.other).get_templates()
        self.assertIn('general', [g['industry'] for g in groups])

    def test_layout_and_default(self):
        item = self.dashboard.item_ids.filtered(lambda i: i.name == 'Partners')
        self.dashboard.with_user(self.owner).save_layout([{'id': item.id, 'x': 6, 'y': 1, 'w': 4, 'h': 3}])
        self.assertEqual((item.x, item.y, item.w, item.h), (6, 1, 4, 3))
        self.dashboard.with_user(self.owner).action_set_default()
        self.assertEqual(self.owner.tnq_default_dashboard_id, self.dashboard)
        self.assertEqual(self.Dashboard.with_user(self.owner).get_landing_dashboard_id(), self.dashboard.id)
        # a viewer may also pick a shared dashboard as landing page, and favorite it
        self.dashboard.with_user(self.owner).share_user_ids = [(4, self.viewer.id)]
        self.assertTrue(self.dashboard.with_user(self.viewer).action_toggle_favorite())
        self.assertEqual(self.Dashboard.with_user(self.viewer).get_landing_dashboard_id(), self.dashboard.id)
        self.dashboard.with_user(self.viewer).action_set_default()
        self.assertEqual(self.viewer.tnq_default_dashboard_id, self.dashboard)

    def test_save_default_filters(self):
        self.dashboard.with_user(self.owner).save_default_filters({
            'date_range': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-03-31', 'company_ids': [self.company2.id],
        })
        self.assertEqual(self.dashboard.date_range, 'custom')
        self.assertEqual(self.dashboard.date_from, date(2026, 1, 1))
        self.assertFalse(self.dashboard.filter_company_ids, "companies the user is not in are ignored")


class TestDashboardCopy(OptDashboardCase):

    def test_create_from_template(self):
        template = self.env.ref('tnq_dashboard.template_my_work')
        new_id = template.with_user(self.other).action_create_from_template()
        copy = self.Dashboard.browse(new_id)
        self.assertEqual(copy.owner_id, self.other)
        self.assertFalse(copy.is_template)
        self.assertTrue(copy.with_user(self.other).can_edit)
        self.assertEqual(len(copy.item_ids), len(template.item_ids))
        self.assertEqual(
            sorted((i.x, i.y, i.w, i.h, i.item_type, i.source_id.id) for i in copy.item_ids),
            sorted((i.x, i.y, i.w, i.h, i.item_type, i.source_id.id) for i in template.item_ids),
        )
        with self.assertRaises(UserError):
            self.dashboard.with_user(self.owner).action_create_from_template()

    def test_copy_skips_sources_not_allowed(self):
        template = self.Dashboard.with_user(self.executive).create({
            'name': 'Mixed template', 'is_template': True,
            'item_ids': [
                (0, 0, {'source_id': self.src_partners.id}),
                (0, 0, {'source_id': self.src_admin_only.id}),
            ],
        })
        copy = self.Dashboard.browse(template.with_user(self.other).action_create_from_template())
        self.assertEqual(copy.item_ids.source_id, self.src_partners)

    def test_viewer_duplicates_to_edit(self):
        self.dashboard.with_user(self.owner).share_user_ids = [(4, self.viewer.id)]
        copy = self.Dashboard.browse(self.dashboard.with_user(self.viewer).action_duplicate())
        self.assertEqual(copy.owner_id, self.viewer)
        self.assertFalse(copy.share_user_ids)
        self.assertIn('(copy)', copy.name)
        copy.with_user(self.viewer).write({'name': 'My version'})
        self.assertEqual(len(copy.item_ids), 2)
        self.assertEqual(self.dashboard.name, 'Owner dashboard')

    def test_export_import_json(self):
        data = self.dashboard.with_user(self.owner).export_json()
        self.assertEqual(data['format'], 'tnq_dashboard')
        self.assertEqual({i['source_code'] for i in data['items']}, {'test.optdash_partners', False})
        data['items'].append({'name': 'Ghost', 'item_type': 'source', 'source_code': 'does.not.exist'})
        result = self.Dashboard.with_user(self.other).import_json(data)
        imported = self.Dashboard.browse(result['id'])
        self.assertEqual(imported.owner_id, self.other)
        self.assertEqual(len(imported.item_ids), 2)
        self.assertEqual(len(result['warnings']), 1)
        text = imported.item_ids.filtered(lambda i: i.item_type == 'text')
        self.assertEqual(text.config, {'text': '**hi**'})
        with self.assertRaises(UserError):
            self.Dashboard.import_json({'name': 'not an export'})


class TestDashboardData(OptDashboardCase):

    def test_viewer_gets_data_under_own_rights(self):
        Partner = self.env['res.partner']
        Partner.create([{'name': 'OPTDASH A%s' % i, 'company_id': self.company.id} for i in range(2)])
        Partner.create([{'name': 'OPTDASH B%s' % i, 'company_id': self.company2.id} for i in range(3)])
        self.dashboard.with_user(self.owner).share_user_ids = [(4, self.viewer.id), (4, self.multi.id)]
        item = self.dashboard.item_ids.filtered(lambda i: i.name == 'Partners')
        filters = {'date_range': 'all'}
        # owner and viewer only belong to the first company: company2 partners are invisible
        self.assertEqual(item.with_user(self.owner).get_item_data(filters)['value'], 2)
        self.assertEqual(item.with_user(self.viewer).get_item_data(filters)['value'], 2)
        multi_item = item.with_user(self.multi).with_context(allowed_company_ids=(self.company | self.company2).ids)
        self.assertEqual(multi_item.get_item_data(filters)['value'], 5)
        # the company filter of the header narrows the data
        self.assertEqual(multi_item.get_item_data(dict(filters, company_ids=[self.company2.id]))['value'], 3)
        # someone the dashboard is not shared with gets an error payload, not data
        self.assertEqual(item.with_user(self.other).get_item_data(filters)['type'], 'error')

    def test_activity_sources_are_personal(self):
        partner = self.env['res.partner'].create({'name': 'OPTDASH activity holder'})
        yesterday = fields.Date.today() - timedelta(days=1)
        todo = self.env.ref('mail.mail_activity_data_todo')
        model_id = self.env['ir.model']._get_id('res.partner')
        self.env['mail.activity'].create([
            {'res_model_id': model_id, 'res_id': partner.id, 'activity_type_id': todo.id,
             'user_id': user.id, 'date_deadline': yesterday, 'summary': 'OPTDASH'}
            for user in (self.owner, self.owner, self.viewer)
        ])
        template = self.env.ref('tnq_dashboard.template_my_work')
        overdue = template.item_ids.filtered(lambda i: i.source_id.code == 'general.my_overdue_activities')
        self.assertEqual(overdue.with_user(self.owner).get_item_data({})['value'], 2)
        self.assertEqual(overdue.with_user(self.viewer).get_item_data({})['value'], 1)
        table = template.item_ids.filtered(lambda i: i.source_id.code == 'general.my_activities')
        payload = table.with_user(self.owner).get_item_data({})
        self.assertEqual(payload['type'], 'table')
        self.assertEqual(len(payload['rows']), 2)

    def test_template_gadgets_render(self):
        template = self.env.ref('tnq_dashboard.template_my_work')
        for item in template.item_ids:
            for range_key in ('this_month', 'this_year', 'all'):
                payload = item.with_user(self.other).get_item_data({'date_range': range_key})
                self.assertNotEqual(payload['type'], 'error', "%s: %s" % (item.display_name, payload))

    def test_error_isolation(self):
        broken = self.Source.create({
            'name': 'Broken', 'code': 'test.optdash_broken', 'res_model': 'res.partner',
            'source_type': 'method', 'method_name': '_tnq_dash_does_not_exist',
        })
        item_broken = self.Item.create({'dashboard_id': self.dashboard.id, 'source_id': broken.id})
        payload = item_broken.with_user(self.owner).get_item_data({})
        self.assertEqual(payload['type'], 'error')
        item_admin = self.Item.create({'dashboard_id': self.dashboard.id, 'source_id': self.src_admin_only.id})
        self.assertEqual(item_admin.with_user(self.owner).get_item_data({})['type'], 'error')
        self.assertEqual(item_admin.get_item_data({})['type'], 'number')  # superuser / admin is allowed
        # a broken gadget does not prevent the others from loading
        ok = self.dashboard.item_ids.filtered(lambda i: i.name == 'Partners')
        self.assertEqual(ok.with_user(self.owner).get_item_data({})['type'], 'number')

    def test_records_gadget(self):
        country = self.env.ref('base.be')
        Partner = self.env['res.partner']
        Partner.create([{'name': 'OPTDASH R%s' % i, 'country_id': country.id, 'company_id': self.company.id}
                        for i in range(3)])
        Partner.create({'name': 'OPTDASH R hidden', 'company_id': self.company2.id})
        item = self.Item.with_user(self.owner).create({
            'dashboard_id': self.dashboard.id, 'item_type': 'records', 'name': 'Partners list',
            'config': {'res_model': 'res.partner', 'domain': "[('name', '=like', 'OPTDASH R%')]",
                       'fields': ['name', 'country_id', 'not_a_field'], 'limit': 2, 'order': 'name asc'},
        })
        payload = item.with_user(self.owner).get_item_data({})
        self.assertEqual(payload['type'], 'table')
        self.assertEqual([c['key'] for c in payload['columns']], ['name', 'country_id'])
        self.assertEqual(len(payload['rows']), 2)
        self.assertEqual(payload['count'], 3, "the company2 partner is not visible to the owner")
        self.assertEqual(payload['rows'][0]['country_id'], country.display_name)
        self.assertTrue(payload['rows'][0]['id'])
        self.assertEqual(payload['res_model'], 'res.partner')
        # x2many columns list the related names, not a count
        tags = self.env['res.partner.category'].create([{'name': 'OPTDASH T%s' % i} for i in range(4)])
        Partner.search([('name', '=', 'OPTDASH R0')]).category_id = tags
        item.config = dict(item.config, fields=['name', 'category_id'], limit=1)
        row = item.with_user(self.owner).get_item_data({})['rows'][0]
        self.assertEqual(row['category_id'], 'OPTDASH T0, OPTDASH T1, OPTDASH T2 +1')
        # bad configuration -> error payload
        item.config = {'res_model': 'no.such.model'}
        self.assertEqual(item.with_user(self.owner).get_item_data({})['type'], 'error')

    def test_display_adaptation(self):
        item = self.dashboard.item_ids.filtered(lambda i: i.name == 'Partners')
        item.write({'display': 'table', 'config': {'groupby': 'country_id'}})
        payload = item.with_user(self.owner).get_item_data({'date_range': 'all'})
        self.assertEqual(payload['type'], 'table')
        item.write({'display': 'gauge', 'config': {'target': 50}})
        payload = item.with_user(self.owner).get_item_data({'date_range': 'all'})
        self.assertEqual(payload['type'], 'gauge')
        self.assertEqual(payload['max'], 50.0)
        adapted = self.Item._adapt_payload(
            {'type': 'chart', 'labels': ['a', 'b'], 'datasets': [{'label': 'x', 'data': [2, 3]}]}, 'number', {})
        self.assertEqual(adapted['value'], 5)
        adapted = self.Item._adapt_payload(
            {'type': 'chart', 'labels': ['a'], 'datasets': [{'label': 'x', 'data': [2]}]}, 'pie', {})
        self.assertEqual(adapted['chart'], 'pie')

    def test_selection_and_date_labels(self):
        src = self.Source.create({
            'name': 'Partners by type', 'code': 'test.optdash_by_type', 'res_model': 'res.partner',
            'groupby': 'type', 'payload_type': 'chart',
        })
        item = self.Item.create({'dashboard_id': self.dashboard.id, 'source_id': src.id})
        labels = item.get_item_data({'date_range': 'all'})['labels']
        self.assertIn('Contact', labels)
        item.config = {'groupby': 'create_date:month'}
        labels = item.get_item_data({'date_range': 'all'})['labels']
        self.assertTrue(labels)
        self.assertFalse(re.match(r'^\d{4}-\d{2}-\d{2}', labels[0]), labels)

    def test_date_ranges(self):
        today = date(2026, 11, 15)
        self.assertEqual(resolve_date_range('this_month', today), (date(2026, 11, 1), date(2026, 11, 30)))
        self.assertEqual(resolve_date_range('last_month', today), (date(2026, 10, 1), date(2026, 10, 31)))
        self.assertEqual(resolve_date_range('this_quarter', today), (date(2026, 10, 1), date(2026, 12, 31)))
        self.assertEqual(resolve_date_range('this_year', today), (date(2026, 1, 1), date(2026, 12, 31)))
        self.assertEqual(resolve_date_range('last_30', today), (date(2026, 10, 17), today))
        self.assertEqual(resolve_date_range('last_90', today)[0], date(2026, 8, 18))
        self.assertEqual(resolve_date_range('custom', today, '2026-02-01', '2026-02-10'),
                         (date(2026, 2, 1), date(2026, 2, 10)))
        self.assertEqual(resolve_date_range('all', today), (None, None))
        params = self.Dashboard.with_user(self.owner)._filters_to_params(
            {'date_range': 'all', 'company_ids': [self.company2.id], 'department_id': 3})
        self.assertNotIn('date_from', params)
        self.assertEqual(params['company_ids'], self.owner.company_ids.ids, "foreign companies are dropped")
        self.assertEqual(params['department_id'], 3)
