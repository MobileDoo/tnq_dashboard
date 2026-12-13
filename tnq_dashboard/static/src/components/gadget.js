import { Component, onWillUnmount, proxy, t, useEffect, useOnChange, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { RENDERERS } from "./renderers";

/**
 * One gadget of the dashboard. Loads its own data (independently from the
 * other gadgets), shows a skeleton while loading and isolates its errors.
 */
export class OptDashboardGadget extends Component {
    static template = "tnq_dashboard.Gadget";
    props = useProps({
        item: t.object(),
        filters: t.object(),
        refreshTick: t.number(),
        editMode: t.boolean(),
        onConfigure: t.function(),
        onRemove: t.function(),
        onPointerDown: t.function(),
        dragging: t.boolean().optional(false),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ loading: true, payload: null, error: null, detail: "" });
        this.sequence = 0;
        useOnChange(
            () => [
                this.props.item.id,
                this.props.item.rev,
                JSON.stringify(this.props.filters),
                this.props.refreshTick,
            ],
            () => this.load()
        );
        // per-gadget auto refresh
        useEffect(() => {
            const minutes = this.props.item.refresh_interval;
            if (minutes > 0) {
                const timer = setInterval(() => this.load(true), minutes * 60000);
                return () => clearInterval(timer);
            }
        });
        onWillUnmount(() => {
            this.sequence++;
        });
    }

    get title() {
        const item = this.props.item;
        return item.name || item.title || item.source?.name || _t("Untitled gadget");
    }

    get renderer() {
        const payload = this.state.payload;
        return payload && RENDERERS[payload.type];
    }

    get gridStyle() {
        const { x, y, w, h } = this.props.item;
        return `--tnq-x: ${x}; --tnq-y: ${y}; --tnq-w: ${w}; --tnq-h: ${h};`;
    }

    async load(silent = false) {
        const item = this.props.item;
        const sequence = ++this.sequence;
        if (item.item_type === "text") {
            this.state.payload = { type: "text", markdown: (item.config || {}).text || "" };
            this.state.error = null;
            this.state.loading = false;
            return;
        }
        if (!silent) {
            this.state.loading = true;
        }
        try {
            const payload = await this.orm.call("tnq.dashboard.item", "get_item_data", [[item.id]], {
                filters: JSON.parse(JSON.stringify(this.props.filters)),
            });
            if (sequence !== this.sequence) {
                return;
            }
            if (!payload || payload.type === "error") {
                this.state.error = payload?.message || _t("This gadget could not be loaded.");
                this.state.detail = payload?.detail || "";
                this.state.payload = null;
            } else {
                this.state.payload = payload;
                this.state.error = null;
            }
        } catch (error) {
            if (sequence !== this.sequence) {
                return;
            }
            this.state.error = error?.data?.message || error?.message || _t("This gadget could not be loaded.");
            this.state.payload = null;
        } finally {
            if (sequence === this.sequence) {
                this.state.loading = false;
            }
        }
    }

    onHeaderPointerDown(ev) {
        if (!this.props.editMode || ev.target.closest("button, a, input, select")) {
            return;
        }
        this.props.onPointerDown(ev, this.props.item, "move");
    }

    onResizePointerDown(ev) {
        this.props.onPointerDown(ev, this.props.item, "resize");
    }
}
