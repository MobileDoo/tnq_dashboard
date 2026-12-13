{
    'name': 'Dashboard Builder',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Configurable dashboards without code: drag & drop gadgets, templates, sharing, global filters',
    'description': """
Configurable dashboards for the Optimize apps.

* 12-column grid, drag to move and corner drag to resize gadgets
* Widget library built from ``tnq.dashboard.source`` (any module can add sources)
* Number / chart / table / gauge / text gadgets, "Filter results" record lists
* Global filters (relative date range, department, company) passed to every gadget
* Templates gallery grouped by industry, duplicate, share (read-only), default dashboard
* JSON export / import
* Data is always computed with the viewer's access rights
""",
    'author': 'TNQ',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['tnq_base', 'web'],
    'data': [
        'security/ir.access.csv',
        'data/tnq_dashboard_source_data.xml',
        'data/tnq_dashboard_template_data.xml',
        'views/tnq_dashboard_views.xml',
        'views/tnq_dashboard_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tnq_dashboard/static/src/**/*',
        ],
    },
    'installable': True,
    'application': True,
}
