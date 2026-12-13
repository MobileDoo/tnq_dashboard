import { Component, markup, t, useProps } from "@odoo/owl";
import { cookie } from "@web/core/browser/cookie";
import { getColor, getCustomColor, hexToRGBA } from "@web/core/colors/colors";
import { _t } from "@web/core/l10n/translation";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";
import { formatValue } from "../utils/format";
import { renderMarkdown } from "../utils/markdown";

const payloadProps = {
    payload: t.object(),
    config: t.object().optional({}),
};

// ---------------------------------------------------------------------------
// Number card (with previous period comparison, target and sparkline)
// ---------------------------------------------------------------------------
export class OptNumberCard extends Component {
    static template = "tnq_dashboard.NumberCard";
    props = useProps(payloadProps);

    get formatted() {
        const p = this.props.payload;
        return formatValue(p.value ?? 0, p.format, {
            currencyId: p.currency_id,
            unit: p.unit,
            compact: true,
        });
    }

    get delta() {
        const p = this.props.payload;
        if (typeof p.previous !== "number") {
            return null;
        }
        const value = p.value || 0;
        const diff = value - p.previous;
        const lowerIsBetter = p.lower_is_better || this.props.config.lower_is_better;
        const percent = p.previous ? (diff / Math.abs(p.previous)) * 100 : null;
        let tone = "muted";
        if (diff > 0) {
            tone = lowerIsBetter ? "danger" : "success";
        } else if (diff < 0) {
            tone = lowerIsBetter ? "success" : "danger";
        }
        return {
            arrow: diff > 0 ? "↑" : diff < 0 ? "↓" : "→",
            percent:
                percent === null
                    ? diff
                        ? _t("new")
                        : "0%"
                    : `${Math.abs(percent).toFixed(Math.abs(percent) < 10 ? 1 : 0)}%`,
            tone,
            previous: formatValue(p.previous, p.format, {
                currencyId: p.currency_id,
                unit: p.unit,
                compact: true,
            }),
            get title() {
                return _t("Previous period: %s", this.previous);
            },
        };
    }

    get target() {
        const p = this.props.payload;
        if (typeof p.target !== "number" || !p.target) {
            return null;
        }
        const ratio = Math.max(0, Math.min(1, (p.value || 0) / p.target));
        return {
            label: formatValue(p.target, p.format, { currencyId: p.currency_id, unit: p.unit, compact: true }),
            percent: Math.round(ratio * 100),
        };
    }

    get sparkline() {
        const trend = (this.props.payload.trend || []).filter((v) => typeof v === "number");
        if (trend.length < 2) {
            return null;
        }
        const min = Math.min(...trend);
        const max = Math.max(...trend);
        const span = max - min || 1;
        const step = 100 / (trend.length - 1);
        return trend
            .map((v, i) => `${(i * step).toFixed(1)},${(28 - ((v - min) / span) * 26).toFixed(1)}`)
            .join(" ");
    }
}

// ---------------------------------------------------------------------------
// Charts (Chart.js bundled with Odoo, lazy loaded by useChart)
// ---------------------------------------------------------------------------
export class OptChartCard extends Component {
    static template = "tnq_dashboard.ChartCard";
    props = useProps(payloadProps);
    chart = useChart(() => this.getChartConfig());

    get isEmpty() {
        const p = this.props.payload;
        return (
            !(p.labels || []).length ||
            !(p.datasets || []).some((ds) => (ds.data || []).some((v) => v))
        );
    }

    getChartConfig() {
        const p = this.props.payload;
        const kind = p.chart || "bar";
        const colorScheme = cookie.get("color_scheme");
        const gridColor = getCustomColor(colorScheme, "rgba(0,0,0,.08)", "rgba(255,255,255,.12)");
        const labelColor = getCustomColor(colorScheme, "#374151", "#E4E4E5");
        const isCircular = kind === "pie" || kind === "doughnut";
        const labels = p.labels || [];
        const datasets = (p.datasets || []).map((ds, index) => {
            const color = this.props.config.color || getColor(index, colorScheme, Math.max(p.datasets.length, 6));
            const dataset = { label: ds.label || "", data: ds.data || [] };
            if (isCircular) {
                dataset.backgroundColor = labels.map((_, i) => getColor(i, colorScheme, labels.length));
                dataset.borderColor = getCustomColor(colorScheme, "#ffffff", "#262A36");
            } else if (kind === "line" || kind === "area") {
                dataset.borderColor = color;
                dataset.backgroundColor = hexToRGBA(color.slice(0, 7), kind === "area" ? 0.25 : 0.1);
                dataset.fill = kind === "area" ? "origin" : false;
                dataset.tension = 0.3;
                dataset.pointRadius = labels.length > 24 ? 0 : 3;
            } else {
                dataset.backgroundColor = color;
                dataset.borderRadius = 3;
                dataset.maxBarThickness = 48;
            }
            return Object.assign(dataset, ds.options || {});
        });
        const format = p.format;
        const currencyId = p.currency_id;
        const fmt = (value) => formatValue(value, format, { currencyId, compact: true });
        const options = {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 250 },
            plugins: {
                legend: {
                    display: isCircular || datasets.length > 1,
                    position: isCircular ? "right" : "bottom",
                    labels: { color: labelColor, boxWidth: 12, usePointStyle: true },
                },
                tooltip: {
                    callbacks: {
                        label: (ctx) => {
                            let value = ctx.parsed;
                            if (typeof value !== "number") {
                                value = kind === "hbar" ? value.x : value.y;
                            }
                            const label = isCircular ? ctx.label : ctx.dataset.label || ctx.label || "";
                            return `${label}: ${fmt(value)}`;
                        },
                    },
                },
            },
        };
        if (!isCircular) {
            const valueAxis = {
                beginAtZero: true,
                grid: { color: gridColor },
                ticks: {
                    color: labelColor,
                    callback: (v) => fmt(v),
                    precision: ["integer", "currency"].includes(format) ? 0 : undefined,
                },
                stacked: kind === "stacked_bar",
            };
            const categoryAxis = {
                grid: { display: false },
                ticks: { color: labelColor, autoSkip: true, maxRotation: 0 },
                stacked: kind === "stacked_bar",
            };
            options.indexAxis = kind === "hbar" ? "y" : "x";
            options.scales = kind === "hbar" ? { x: valueAxis, y: categoryAxis } : { x: categoryAxis, y: valueAxis };
        } else if (kind === "doughnut") {
            options.cutout = "62%";
        }
        let type = kind;
        if (kind === "area") {
            type = "line";
        } else if (kind === "hbar" || kind === "stacked_bar") {
            type = "bar";
        }
        return { type, data: { labels, datasets }, options };
    }
}

// ---------------------------------------------------------------------------
// Table (also used by "Filter results" gadgets)
// ---------------------------------------------------------------------------
export class OptTableCard extends Component {
    static template = "tnq_dashboard.TableCard";
    props = useProps(payloadProps);

    setup() {
        this.action = useService("action");
    }

    get clickable() {
        return Boolean(this.props.payload.res_model);
    }

    cell(row, column) {
        const p = this.props.payload;
        return formatValue(row[column.key], column.format || (column.key === "label" ? "char" : p.format), {
            currencyId: row.currency_id || p.currency_id,
        });
    }

    isNumeric(column) {
        return ["integer", "float", "percent", "currency", "duration"].includes(
            column.format || (column.key !== "label" && this.props.payload.format)
        );
    }

    rowClass(row) {
        const field = this.props.payload.row_class_field;
        return {
            "o_tnq_dash_row_clickable": this.clickable && row.id,
            "text-danger": field && row[field],
        };
    }

    openRecord(row) {
        const p = this.props.payload;
        if (!p.res_model || !row.id) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: p.res_model,
            res_id: row.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAll() {
        if (this.props.payload.action) {
            this.action.doAction(this.props.payload.action);
        }
    }
}

// ---------------------------------------------------------------------------
// Gauge (SVG half circle)
// ---------------------------------------------------------------------------
const RADIUS = 80;
function polar(fraction) {
    const angle = Math.PI * (1 - fraction);
    return [100 + RADIUS * Math.cos(angle), 100 - RADIUS * Math.sin(angle)];
}

export class OptGaugeCard extends Component {
    static template = "tnq_dashboard.GaugeCard";
    props = useProps(payloadProps);

    get bounds() {
        const p = this.props.payload;
        const min = typeof p.min === "number" ? p.min : 0;
        let max = typeof p.max === "number" ? p.max : 100;
        if (max <= min) {
            max = min + 1;
        }
        return { min, max };
    }

    fraction(value) {
        const { min, max } = this.bounds;
        return Math.max(0, Math.min(1, ((value || 0) - min) / (max - min)));
    }

    get valuePath() {
        const f = this.fraction(this.props.payload.value);
        if (f <= 0) {
            return "";
        }
        const [x, y] = polar(f);
        return `M 20 100 A ${RADIUS} ${RADIUS} 0 0 1 ${x.toFixed(2)} ${y.toFixed(2)}`;
    }

    get targetMarker() {
        const target = this.props.payload.target;
        if (typeof target !== "number") {
            return null;
        }
        const f = this.fraction(target);
        const angle = Math.PI * (1 - f);
        const inner = RADIUS - 14;
        const outer = RADIUS + 14;
        return {
            x1: 100 + inner * Math.cos(angle),
            y1: 100 - inner * Math.sin(angle),
            x2: 100 + outer * Math.cos(angle),
            y2: 100 - outer * Math.sin(angle),
        };
    }

    get tone() {
        const p = this.props.payload;
        const thresholds = [...(p.thresholds || [])].sort((a, b) => a.value - b.value);
        for (const threshold of thresholds) {
            if ((p.value || 0) <= threshold.value) {
                return threshold.color || "primary";
            }
        }
        return thresholds.length ? thresholds[thresholds.length - 1].color : "primary";
    }

    fmt(value) {
        const p = this.props.payload;
        return formatValue(value, p.format, { currencyId: p.currency_id, unit: p.unit, compact: true });
    }
}

// ---------------------------------------------------------------------------
// Text / Markdown
// ---------------------------------------------------------------------------
export class OptTextCard extends Component {
    static template = "tnq_dashboard.TextCard";
    props = useProps(payloadProps);

    get html() {
        const p = this.props.payload;
        if (p.html) {
            // produced by server-side providers (trusted code)
            return markup(p.html);
        }
        return renderMarkdown(p.markdown || "");
    }
}

export const RENDERERS = {
    number: OptNumberCard,
    chart: OptChartCard,
    table: OptTableCard,
    gauge: OptGaugeCard,
    text: OptTextCard,
};
