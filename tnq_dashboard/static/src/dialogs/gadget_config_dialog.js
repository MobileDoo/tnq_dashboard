import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { DomainSelector } from "@web/core/domain_selector/domain_selector";
import { _t } from "@web/core/l10n/translation";
import { ModelSelector } from "@web/core/model_selector/model_selector";
import { useService } from "@web/core/utils/hooks";
import { renderMarkdown } from "../utils/markdown";

const CHARTS = ["bar", "hbar", "stacked_bar", "line", "area", "pie", "doughnut"];
const DISPLAY_LABELS = {
    auto: _t("Default"),
    number: _t("Number"),
    gauge: _t("Gauge"),
    table: _t("Table"),
    bar: _t("Bar chart"),
    hbar: _t("Horizontal bar chart"),
    stacked_bar: _t("Stacked bar chart"),
    line: _t("Line chart"),
    area: _t("Area chart"),
    pie: _t("Pie chart"),
    doughnut: _t("Doughnut chart"),
};
const GRANULARITIES = [
    ["day", _t("Day")],
    ["week", _t("Week")],
    ["month", _t("Month")],
    ["quarter", _t("Quarter")],
    ["year", _t("Year")],
];
const GROUPABLE_TYPES = ["many2one", "selection", "char", "boolean", "date", "datetime", "integer"];
const NUMERIC_TYPES = ["integer", "float", "monetary"];

/** Dialog to create or edit a gadget. */
export class OptGadgetConfigDialog extends Component {
    static template = "tnq_dashboard.GadgetConfigDialog";
    static components = { Dialog, DomainSelector, ModelSelector };
    props = useProps({
        close: t.function(),
        item: t.object().optional(),
        itemType: t.string().optional("source"),
        sources: t.array(),
        onSave: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.granularities = GRANULARITIES;
        const item = this.props.item || {};
        const config = item.config || {};
        const [groupbyField, granularity] = (config.groupby || "").split(":");
        const [measureField, measureAgg] = (config.measure || "").split(":");
        const [orderField, orderDir] = (config.order || "").split(" ");
        this.state = proxy({
            name: item.name || "",
            item_type: item.item_type || this.props.itemType,
            source_id: item.source?.id || false,
            display: item.display || "auto",
            groupby: groupbyField || "",
            granularity: granularity || "month",
            measure: measureField || "",
            aggregate: measureAgg || "sum",
            limit: config.limit || "",
            target: config.target ?? "",
            max: config.max ?? "",
            lower_is_better: Boolean(config.lower_is_better),
            refresh_interval: item.refresh_interval || 0,
            res_model: config.res_model || "",
            res_model_label: config.res_model || "",
            domain: config.domain || "[]",
            fields: [...(config.fields || [])],
            rec_limit: config.limit || 10,
            order_field: orderField || "",
            order_dir: orderDir || "asc",
            date_field: config.date_field || "",
            text: config.text || "",
            modelFields: {},
            saving: false,
        });
        this.originalConfig = config;
        onWillStart(async () => {
            if (this.state.item_type === "records" && this.state.res_model) {
                await this.loadModelFields(this.state.res_model);
                const [info] = await this.orm.call("ir.model", "display_name_for", [[this.state.res_model]]);
                if (info) {
                    this.state.res_model_label = info.display_name;
                }
            } else if (this.source && this.source.source_type === "read_group") {
                await this.loadModelFields(this.sourceModel);
            }
        });
    }

    get title() {
        return this.props.item ? _t("Configure gadget") : _t("Add gadget");
    }

    get source() {
        return this.props.sources.find((s) => s.id === Number(this.state.source_id));
    }

    get sourceModel() {
        return this.source?.res_model;
    }

    get sourceGroups() {
        const groups = {};
        for (const source of this.props.sources) {
            (groups[source.category] ||= []).push(source);
        }
        return Object.keys(groups)
            .sort()
            .map((category) => ({ category, sources: groups[category] }));
    }

    get isReadGroup() {
        return this.source?.source_type === "read_group";
    }

    get displayOptions() {
        const source = this.source;
        let keys = ["auto"];
        if (source) {
            if (this.isReadGroup) {
                keys = ["auto", "number", "gauge", ...CHARTS, "table"];
            } else if (source.payload_type === "chart") {
                keys = ["auto", ...CHARTS, "table", "number"];
            } else if (source.payload_type === "number" || source.payload_type === "gauge") {
                keys = ["auto", "number", "gauge"];
            }
        }
        return keys.map((key) => [key, DISPLAY_LABELS[key]]);
    }

    get sortedFields() {
        return Object.entries(this.state.modelFields)
            .map(([name, f]) => ({ name, ...f }))
            .sort((a, b) => (a.string || a.name).localeCompare(b.string || b.name));
    }

    get groupbyOptions() {
        return this.sortedFields.filter((f) => f.groupable && GROUPABLE_TYPES.includes(f.type));
    }

    get measureOptions() {
        return this.sortedFields.filter(
            (f) => NUMERIC_TYPES.includes(f.type) && f.store && f.name !== "id"
        );
    }

    get listableFields() {
        return this.sortedFields.filter((f) => !["binary", "html", "properties", "json"].includes(f.type));
    }

    get dateFields() {
        return this.sortedFields.filter((f) => ["date", "datetime"].includes(f.type) && f.store);
    }

    get isDateGroupby() {
        const field = this.state.modelFields[this.state.groupby];
        return field && ["date", "datetime"].includes(field.type);
    }

    get showTarget() {
        const display = this.state.display;
        const type = this.source?.payload_type;
        return (
            ["number", "gauge"].includes(display) ||
            (display === "auto" && ["number", "gauge"].includes(type) && !this.state.groupby)
        );
    }

    get textPreview() {
        return renderMarkdown(this.state.text);
    }

    fieldLabel(name) {
        return this.state.modelFields[name]?.string || name;
    }

    async loadModelFields(model) {
        if (!model) {
            this.state.modelFields = {};
            return;
        }
        try {
            this.state.modelFields = await this.orm.call(model, "fields_get", [], {
                attributes: ["string", "type", "store", "groupable", "sortable"],
            });
        } catch {
            this.state.modelFields = {};
        }
    }

    async onSourceChange(ev) {
        this.state.source_id = Number(ev.target.value) || false;
        this.state.groupby = "";
        this.state.measure = "";
        this.state.display = "auto";
        if (this.isReadGroup) {
            await this.loadModelFields(this.source.res_model);
        }
    }

    async onModelSelected({ technical, label }) {
        this.state.res_model = technical;
        this.state.res_model_label = label;
        this.state.domain = "[]";
        this.state.fields = [];
        this.state.order_field = "";
        this.state.date_field = "";
        await this.loadModelFields(technical);
        if ("display_name" in this.state.modelFields) {
            this.state.fields = ["display_name"];
        }
    }

    addField(ev) {
        const name = ev.target.value;
        if (name && !this.state.fields.includes(name)) {
            this.state.fields.push(name);
        }
        ev.target.value = "";
    }

    removeField(name) {
        this.state.fields = this.state.fields.filter((f) => f !== name);
    }

    moveField(index, delta) {
        const fields = [...this.state.fields];
        const target = index + delta;
        if (target < 0 || target >= fields.length) {
            return;
        }
        [fields[index], fields[target]] = [fields[target], fields[index]];
        this.state.fields = fields;
    }

    buildValues() {
        const s = this.state;
        const config = {};
        if (s.item_type === "source") {
            if (!s.source_id) {
                return { error: _t("Choose a data source.") };
            }
            // keep unknown keys set by templates / other modules (params, thresholds, ...)
            Object.assign(config, this.originalConfig);
            for (const key of ["groupby", "measure", "limit", "target", "max", "lower_is_better"]) {
                delete config[key];
            }
            if (this.isReadGroup) {
                if (s.groupby) {
                    config.groupby = this.isDateGroupby ? `${s.groupby}:${s.granularity}` : s.groupby;
                }
                if (s.measure) {
                    config.measure = s.measure === "__count" ? "__count" : `${s.measure}:${s.aggregate}`;
                }
            }
            if (s.limit) {
                config.limit = Number(s.limit);
            }
            if (s.target !== "" && s.target !== null) {
                config.target = Number(s.target);
            }
            if (s.max !== "" && s.max !== null) {
                config.max = Number(s.max);
            }
            if (s.lower_is_better) {
                config.lower_is_better = true;
            }
        } else if (s.item_type === "records") {
            if (!s.res_model) {
                return { error: _t("Choose a model.") };
            }
            Object.assign(config, {
                res_model: s.res_model,
                domain: s.domain || "[]",
                fields: s.fields.length ? s.fields : ["display_name"],
                limit: Number(s.rec_limit) || 10,
            });
            if (s.order_field) {
                config.order = `${s.order_field} ${s.order_dir}`;
            }
            if (s.date_field) {
                config.date_field = s.date_field;
            }
        } else {
            config.text = s.text;
        }
        return {
            vals: {
                name: s.name,
                item_type: s.item_type,
                source_id: s.item_type === "source" ? Number(s.source_id) : false,
                display: s.item_type === "source" ? s.display : "auto",
                config,
                refresh_interval: Number(s.refresh_interval) || 0,
            },
        };
    }

    async save() {
        const { vals, error } = this.buildValues();
        if (error) {
            this.notification.add(error, { type: "danger" });
            return;
        }
        this.state.saving = true;
        try {
            await this.props.onSave(vals);
            this.props.close();
        } finally {
            this.state.saving = false;
        }
    }
}
