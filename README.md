# Dashboard Builder

![Odoo 20.0](https://img.shields.io/badge/Odoo-20.0-714B67) ![License LGPL-3](https://img.shields.io/badge/license-LGPL--3-blue) ![Version 20.0.1.0.0](https://img.shields.io/badge/version-20.0.1.0.0-informational)

> Configurable dashboards without code: drag & drop gadgets, templates, sharing, global filters

Odoo 20.0 Community addon (`tnq_dashboard`), free under LGPL-3.

![Cover](tnq_dashboard/static/description/banner.png)

## Overview

Build dashboards in Odoo without code: pick gadgets from a library, arrange them by drag and drop, and give every role the screen it needs.

## Features

- **Gadget library**: Numbers, gauges, line, area, bar, stacked bar, pie and doughnut charts, tables, record and activity lists, and text notes. Each gadget is configured in a dialog: data source, filters, period, size.
- **Templates**: Start from ready-made dashboards and copy them into your own. Companion modules add templates for manufacturing, warehouse, sales and purchasing, and for IT outsourcing.
- **Global filters**: One period and department filter at the top drives every gadget; each gadget shows the change against the previous period.
- **Sharing**: Keep a dashboard private, share it with users or groups, set it as your landing page, mark favourites, and export or import dashboards as JSON.
- **Access rights respected**: Gadgets read data with the rights of the viewer, so a shared dashboard never shows records a user is not allowed to see.
- **Open data contract**: Other modules plug their own figures into the library through a small Python method contract, documented in the code.

## Screenshots

A company-wide dashboard: revenue per head, utilization, revenue by month, cost structure, margin by project.

![A company-wide dashboard: revenue per head, utilization, revenue by month, cost structure, margin by project.](tnq_dashboard/static/description/dashboard_1_cto_screenshot.png)

Edit mode: resize and move gadgets, add new ones from the widget library.

![Edit mode: resize and move gadgets, add new ones from the widget library.](tnq_dashboard/static/description/dashboard_2_edit.png)

The same template seen by a business-unit manager, limited to the departments they manage.

![The same template seen by a business-unit manager, limited to the departments they manage.](tnq_dashboard/static/description/dashboard_3_bu_manager.png)

## Getting started

1. Install Dashboard Builder. A Dashboards menu appears under the Optimize app.
2. Open Dashboards > Templates, copy a template, then click Edit to adapt it.
3. With Manufacturing, Inventory, Sales and Purchase installed, the manufacturing templates install automatically. With all four apps of the suite, the IT-outsourcing templates do too.

## Requirements

Odoo 20 Community: web, mail (with the free Optimize Base module). Optional: Manufacturing, Inventory, Sales and Purchase for the manufacturing templates.

Depends on: `tnq_base`, `web`.

## Installation

Clone this repository (branch `20.0`) and every repository of the modules it depends on into a folder of your `addons_path`, restart Odoo, update the apps list and install **Dashboard Builder**. Modules of the suite are also available on the Odoo Apps store.

## The Optimize apps

- **Dashboard Builder** ([`tnq_dashboard`](https://github.com/MobileDoo/tnq_dashboard)): Configurable dashboards with templates for each role.
- **Skills and Shareable CV** ([`tnq_skills_cv`](https://github.com/MobileDoo/tnq_skills_cv)): Project history on resumes and secure CV links.
- **Role-based KPI** ([`tnq_kpi`](https://github.com/MobileDoo/tnq_kpi)): Monthly KPI for members, leaders, managers and CTO.
- **Management P&L** ([`tnq_finance`](https://github.com/MobileDoo/tnq_finance)): Department P&L for managed and autonomous units.

## License

LGPL-3. See [LICENSE](LICENSE).
