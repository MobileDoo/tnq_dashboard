import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

const TYPE_ICONS = {
    number: "tag",
    chart: "bar_chart",
    table: "table",
    gauge: "speed",
    text: "text_fields",
};

/** Sidebar listing the data sources available to the user, by category. */
export class OptWidgetLibrary extends Component {
    static template = "tnq_dashboard.WidgetLibrary";
    props = useProps({
        sources: t.array(),
        onAddSource: t.function(),
        onAddSpecial: t.function(),
        onClose: t.function(),
    });

    setup() {
        this.state = proxy({ search: "", collapsed: {} });
    }

    get groups() {
        const search = this.state.search.trim().toLowerCase();
        const groups = {};
        for (const source of this.props.sources) {
            if (
                search &&
                !`${source.name} ${source.category} ${source.description}`.toLowerCase().includes(search)
            ) {
                continue;
            }
            (groups[source.category] ||= []).push(source);
        }
        return Object.keys(groups)
            .sort((a, b) => a.localeCompare(b))
            .map((category) => ({ category, sources: groups[category] }));
    }

    get specials() {
        return [
            {
                key: "records",
                name: _t("Filter results"),
                description: _t("List records of any model matching a filter"),
                icon: "filter_alt",
            },
            {
                key: "text",
                name: _t("Text / Markdown"),
                description: _t("Notes, instructions or links"),
                icon: "text_fields",
            },
        ];
    }

    icon(source) {
        return TYPE_ICONS[source.payload_type] || "widgets";
    }

    toggle(category) {
        this.state.collapsed[category] = !this.state.collapsed[category];
    }
}
