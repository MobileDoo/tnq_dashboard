import { Component, onWillUnmount, proxy, signal, t, useProps } from "@odoo/owl";
import { compact, layoutOf, resolveLayout } from "../utils/layout";
import { OptDashboardGadget } from "./gadget";

export const ROW_HEIGHT = 72;
export const GAP = 12;

/**
 * CSS grid of gadgets with drag-to-move (header) and corner drag-to-resize,
 * implemented with pointer events (no external library).
 */
export class OptDashboardGrid extends Component {
    static template = "tnq_dashboard.Grid";
    static components = { OptDashboardGadget };
    props = useProps({
        items: t.array(),
        columns: t.number(),
        filters: t.object(),
        refreshTick: t.number(),
        editMode: t.boolean(),
        onConfigure: t.function(),
        onRemove: t.function(),
        onLayoutChange: t.function(),
    });

    gridRef = signal.ref();

    setup() {
        this.drag = proxy({ id: null });
        this.dragInfo = null;
        this.onPointerMove = this.onPointerMove.bind(this);
        this.onPointerUp = this.onPointerUp.bind(this);
        onWillUnmount(() => this.stopListening());
    }

    get rows() {
        const bottom = Math.max(0, ...this.props.items.map((i) => i.y + i.h));
        return this.props.editMode ? bottom + 3 : bottom;
    }

    get gridStyle() {
        return `--tnq-columns: ${this.props.columns}; --tnq-row: ${ROW_HEIGHT}px; --tnq-gap: ${GAP}px; min-height: ${
            this.rows * (ROW_HEIGHT + GAP)
        }px;`;
    }

    onGadgetPointerDown(ev, item, mode) {
        if (!this.props.editMode || ev.button !== 0) {
            return;
        }
        const grid = this.gridRef();
        if (!grid) {
            return;
        }
        ev.preventDefault();
        const rect = grid.getBoundingClientRect();
        const columns = this.props.columns;
        const colWidth = (rect.width - GAP * (columns - 1)) / columns;
        this.dragInfo = {
            mode,
            item,
            startX: ev.clientX,
            startY: ev.clientY,
            origin: { x: item.x, y: item.y, w: item.w, h: item.h },
            snapshot: layoutOf(this.props.items),
            cellW: colWidth + GAP,
            cellH: ROW_HEIGHT + GAP,
            last: null,
            element: ev.currentTarget.closest(".o_tnq_dash_gadget"),
        };
        this.drag.id = item.id;
        window.addEventListener("pointermove", this.onPointerMove);
        window.addEventListener("pointerup", this.onPointerUp);
        window.addEventListener("pointercancel", this.onPointerUp);
        document.body.classList.add("o_tnq_dash_noselect");
    }

    onPointerMove(ev) {
        const info = this.dragInfo;
        if (!info) {
            return;
        }
        const offsetX = ev.clientX - info.startX;
        const offsetY = ev.clientY - info.startY;
        const dx = Math.round(offsetX / info.cellW);
        const dy = Math.round(offsetY / info.cellH);
        const target = { ...info.origin };
        if (info.mode === "move") {
            target.x = info.origin.x + dx;
            target.y = info.origin.y + dy;
        } else {
            target.w = info.origin.w + dx;
            target.h = info.origin.h + dy;
        }
        const key = `${target.x}:${target.y}:${target.w}:${target.h}`;
        if (key !== info.last) {
            info.last = key;
            const layout = info.snapshot.map((l) => ({ ...l }));
            Object.assign(
                layout.find((l) => l.id === info.item.id),
                target
            );
            resolveLayout(layout, info.item.id, this.props.columns);
            this.applyLayout(layout);
        }
        // let the dragged card follow the pointer between two grid snaps
        if (info.element && info.mode === "move") {
            const residualX = offsetX - (info.item.x - info.origin.x) * info.cellW;
            const residualY = offsetY - (info.item.y - info.origin.y) * info.cellH;
            info.element.style.transform = `translate(${residualX}px, ${residualY}px)`;
        }
    }

    onPointerUp() {
        const info = this.dragInfo;
        this.stopListening();
        if (!info) {
            return;
        }
        if (info.element) {
            info.element.style.transform = "";
        }
        const layout = layoutOf(this.props.items);
        compact(layout);
        this.applyLayout(layout);
        this.dragInfo = null;
        this.drag.id = null;
        const changed = layout.some((l) => {
            const before = info.snapshot.find((s) => s.id === l.id);
            return !before || before.x !== l.x || before.y !== l.y || before.w !== l.w || before.h !== l.h;
        });
        if (changed) {
            this.props.onLayoutChange(layout);
        }
    }

    stopListening() {
        window.removeEventListener("pointermove", this.onPointerMove);
        window.removeEventListener("pointerup", this.onPointerUp);
        window.removeEventListener("pointercancel", this.onPointerUp);
        document.body.classList.remove("o_tnq_dash_noselect");
    }

    applyLayout(layout) {
        for (const entry of layout) {
            const item = this.props.items.find((i) => i.id === entry.id);
            if (item && (item.x !== entry.x || item.y !== entry.y || item.w !== entry.w || item.h !== entry.h)) {
                Object.assign(item, { x: entry.x, y: entry.y, w: entry.w, h: entry.h });
            }
        }
    }
}
