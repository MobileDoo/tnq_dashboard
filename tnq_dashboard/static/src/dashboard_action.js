import { Component, onWillStart, proxy, signal, useEffect, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { OptDashboardGrid } from "./components/grid";
import { OptWidgetLibrary } from "./components/widget_library";
import { OptGadgetConfigDialog } from "./dialogs/gadget_config_dialog";
import { OptTemplateGalleryDialog } from "./dialogs/template_gallery_dialog";
import { compact, defaultSize, findFreeSpot, layoutOf } from "./utils/layout";

const { DateTime } = luxon;

/**
 * Client action "tnq_dashboard.dashboard": shows one dashboard at a time,
 * with a switcher, global filters, view / edit modes and the widget library.
 */
export class OptDashboardAction extends Component {
    static template = "tnq_dashboard.DashboardAction";
    static components = {
        ControlPanel,
        Dropdown,
        DropdownItem,
        OptDashboardGrid,
        OptWidgetLibrary,
    };
    static displayName = _t("Dashboards");
    props = useProps(standardActionServiceProps);

    fileInputRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.ui = useService("ui");
        this.state = proxy({
            loading: true,
            list: { mine: [], shared: [], default_id: false, can_manage_templates: false },
            dashboard: null,
            filters: {},
            editMode: false,
            showLibrary: true,
            refreshTick: 0,
            sources: [],
            options: { date_ranges: [], departments: [], companies: [] },
        });

        onWillStart(async () => {
            const [sources, options, list] = await Promise.all([
                this.orm.call("tnq.dashboard.source", "get_library_sources", []),
                this.orm.call("tnq.dashboard", "get_filter_options", []),
                this.orm.call("tnq.dashboard", "get_my_dashboards", []),
            ]);
            this.state.sources = sources;
            this.state.options = options;
            this.state.list = list;
            const requested =
                this.props.action.params?.dashboard_id || this.props.state?.dashboard_id || false;
            const dashboardId =
                requested || (await this.orm.call("tnq.dashboard", "get_landing_dashboard_id", []));
            if (dashboardId) {
                await this.loadDashboard(dashboardId, { silentError: !requested });
            }
            this.state.loading = false;
        });

        // dashboard-level auto refresh
        useEffect(() => {
            const minutes = this.state.dashboard?.refresh_interval;
            const editing = this.state.editMode;
            if (minutes > 0 && !editing) {
                const timer = setInterval(() => this.state.refreshTick++, minutes * 60000);
                return () => clearInterval(timer);
            }
        });
    }

    // ------------------------------------------------------------------
    // Getters
    // ------------------------------------------------------------------
    get dashboard() {
        return this.state.dashboard;
    }

    get canEdit() {
        return Boolean(this.dashboard?.can_edit);
    }

    get isCustomRange() {
        return this.state.filters.date_range === "custom";
    }

    get hasDashboards() {
        return this.state.list.mine.length + this.state.list.shared.length > 0;
    }

    get badge() {
        const d = this.dashboard;
        if (!d) {
            return "";
        }
        if (d.is_template) {
            return _t("Template");
        }
        if (!d.is_mine) {
            return _t("Shared by %s", d.owner);
        }
        return "";
    }

    // ------------------------------------------------------------------
    // Loading
    // ------------------------------------------------------------------
    async refreshList() {
        this.state.list = await this.orm.call("tnq.dashboard", "get_my_dashboards", []);
    }

    async loadDashboard(dashboardId, { silentError = false } = {}) {
        let data;
        try {
            data = await this.orm.call("tnq.dashboard", "get_dashboard_data", [[dashboardId]]);
        } catch (error) {
            if (!silentError) {
                this.notification.add(_t("This dashboard does not exist or is not shared with you."), {
                    type: "warning",
                });
            }
            this.state.dashboard = null;
            return;
        }
        for (const item of data.items) {
            item.rev = 0;
        }
        this.state.dashboard = data;
        this.state.filters = { ...data.filters };
        this.state.editMode = false;
        this.props.updateActionState?.({ dashboard_id: dashboardId });
    }

    async openDashboard(dashboardId) {
        await this.loadDashboard(dashboardId);
    }

    reloadGadgets() {
        this.state.refreshTick++;
    }

    // ------------------------------------------------------------------
    // Filters
    // ------------------------------------------------------------------
    setFilter(key, value) {
        this.state.filters = { ...this.state.filters, [key]: value };
    }

    onDateRangeChange(ev) {
        const value = ev.target.value;
        const filters = { ...this.state.filters, date_range: value };
        if (value === "custom" && !filters.date_from) {
            const today = DateTime.local();
            filters.date_from = today.startOf("month").toISODate();
            filters.date_to = today.endOf("month").toISODate();
        }
        this.state.filters = filters;
    }

    onDepartmentChange(ev) {
        this.setFilter("department_id", Number(ev.target.value) || false);
    }

    onCompanyChange(ev) {
        const value = Number(ev.target.value);
        this.setFilter("company_ids", value ? [value] : []);
    }

    async saveFiltersAsDefault() {
        await this.orm.call("tnq.dashboard", "save_default_filters", [[this.dashboard.id], this.state.filters]);
        this.dashboard.filters = { ...this.state.filters };
        this.notification.add(_t("Filters saved as the dashboard defaults."), { type: "success" });
    }

    // ------------------------------------------------------------------
    // Dashboard actions
    // ------------------------------------------------------------------
    async createDashboard() {
        const [id] = await this.orm.create("tnq.dashboard", [{ name: _t("New dashboard") }]);
        await this.refreshList();
        await this.loadDashboard(id);
        this.state.editMode = true;
        this.state.showLibrary = true;
    }

    openTemplateGallery() {
        this.dialog.add(OptTemplateGalleryDialog, {
            onUse: async (templateId) => {
                const id = await this.orm.call("tnq.dashboard", "action_create_from_template", [[templateId]]);
                await this.refreshList();
                await this.loadDashboard(id);
                this.notification.add(_t("Dashboard created from the template. It is yours to customize."), {
                    type: "success",
                });
            },
        });
    }

    async duplicateDashboard() {
        const id = await this.orm.call("tnq.dashboard", "action_duplicate", [[this.dashboard.id]]);
        await this.refreshList();
        await this.loadDashboard(id);
        this.notification.add(_t("Dashboard duplicated: you can now edit your copy."), { type: "success" });
    }

    async setAsDefault() {
        await this.orm.call("tnq.dashboard", "action_set_default", [[this.dashboard.id]]);
        this.dashboard.is_default = true;
        await this.refreshList();
        this.notification.add(_t("This dashboard now opens by default."), { type: "success" });
    }

    async toggleFavorite() {
        this.dashboard.is_favorite = await this.orm.call("tnq.dashboard", "action_toggle_favorite", [
            [this.dashboard.id],
        ]);
        await this.refreshList();
    }

    openFormDialog(viewRef, name) {
        const dashboardId = this.dashboard.id;
        this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name,
                res_model: "tnq.dashboard",
                res_id: dashboardId,
                views: [[false, "form"]],
                target: "new",
                context: { form_view_ref: viewRef },
            },
            {
                onClose: async () => {
                    await this.refreshList();
                    await this.loadDashboard(dashboardId);
                },
            }
        );
    }

    openSettings() {
        this.openFormDialog("tnq_dashboard.tnq_dashboard_view_form_settings", _t("Dashboard settings"));
    }

    openShare() {
        this.openFormDialog("tnq_dashboard.tnq_dashboard_view_form_share", _t("Share dashboard"));
    }

    deleteDashboard() {
        const dashboard = this.dashboard;
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete dashboard"),
            body: _t('Delete "%s"? This cannot be undone.', dashboard.name),
            confirmLabel: _t("Delete"),
            confirmClass: "btn-danger",
            confirm: async () => {
                await this.orm.unlink("tnq.dashboard", [dashboard.id]);
                this.state.dashboard = null;
                await this.refreshList();
                const next = await this.orm.call("tnq.dashboard", "get_landing_dashboard_id", []);
                if (next) {
                    await this.loadDashboard(next);
                }
            },
            cancel: () => {},
        });
    }

    async exportJson() {
        const data = await this.orm.call("tnq.dashboard", "export_json", [[this.dashboard.id]]);
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = `${(data.name || "dashboard").replace(/[^\w\- ]+/g, "_")}.json`;
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    importJson() {
        this.fileInputRef()?.click();
    }

    async onImportFile(ev) {
        const file = ev.target.files?.[0];
        ev.target.value = "";
        if (!file) {
            return;
        }
        let data;
        try {
            data = JSON.parse(await file.text());
        } catch {
            this.notification.add(_t("The file is not valid JSON."), { type: "danger" });
            return;
        }
        const result = await this.orm.call("tnq.dashboard", "import_json", [data]);
        await this.refreshList();
        await this.loadDashboard(result.id);
        if (result.warnings?.length) {
            this.notification.add(result.warnings.join("\n"), {
                type: "warning",
                title: _t("Dashboard imported with warnings"),
                sticky: true,
            });
        } else {
            this.notification.add(_t("Dashboard imported."), { type: "success" });
        }
    }

    // ------------------------------------------------------------------
    // Edit mode: gadgets
    // ------------------------------------------------------------------
    toggleEdit() {
        this.state.editMode = !this.state.editMode;
        if (this.state.editMode) {
            this.state.showLibrary = true;
        }
    }

    async onLayoutChange(layout) {
        try {
            await this.orm.call("tnq.dashboard", "save_layout", [[this.dashboard.id], layout]);
        } catch (error) {
            this.notification.add(_t("The layout could not be saved."), { type: "danger" });
            throw error;
        }
    }

    async createItem(vals) {
        const dashboard = this.dashboard;
        let kind = vals.item_type;
        if (vals.item_type === "source") {
            kind = this.state.sources.find((s) => s.id === vals.source_id)?.payload_type || "chart";
        }
        if (vals.display && vals.display !== "auto") {
            kind = ["number", "gauge", "table"].includes(vals.display) ? vals.display : "chart";
        }
        const size = defaultSize(kind);
        const spot = findFreeSpot(layoutOf(dashboard.items), size.w, size.h, dashboard.columns);
        const [id] = await this.orm.create("tnq.dashboard.item", [{ ...vals, ...spot, dashboard_id: dashboard.id }]);
        const [info] = await this.orm.call("tnq.dashboard.item", "read_item_info", [[id]]);
        info.rev = 0;
        dashboard.items.push(info);
        return info;
    }

    async addSource(source) {
        await this.createItem({ item_type: "source", source_id: source.id, display: "auto", config: {} });
        this.notification.add(_t("“%s” added to the dashboard.", source.name), { type: "success" });
    }

    addSpecial(itemType) {
        this.dialog.add(OptGadgetConfigDialog, {
            itemType,
            sources: this.state.sources,
            onSave: (vals) => this.createItem(vals),
        });
    }

    configureItem(item) {
        this.dialog.add(OptGadgetConfigDialog, {
            item: JSON.parse(JSON.stringify(item)),
            sources: this.state.sources,
            onSave: async (vals) => {
                await this.orm.write("tnq.dashboard.item", [item.id], vals);
                const [info] = await this.orm.call("tnq.dashboard.item", "read_item_info", [[item.id]]);
                Object.assign(item, info, { rev: (item.rev || 0) + 1 });
            },
        });
    }

    removeItem(item) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Remove gadget"),
            body: _t('Remove "%s" from this dashboard?', item.name || item.title),
            confirmLabel: _t("Remove"),
            confirmClass: "btn-danger",
            confirm: async () => {
                await this.orm.unlink("tnq.dashboard.item", [item.id]);
                const items = this.dashboard.items;
                items.splice(items.indexOf(item), 1);
                const layout = compact(layoutOf(items));
                for (const entry of layout) {
                    Object.assign(items.find((i) => i.id === entry.id), entry);
                }
                await this.onLayoutChange(layout);
            },
            cancel: () => {},
        });
    }
}

registry.category("actions").add("tnq_dashboard.dashboard", OptDashboardAction);
