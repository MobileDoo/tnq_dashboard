import { _t } from "@web/core/l10n/translation";
import { formatCurrency, getCurrency } from "@web/core/currency";
import { user } from "@web/core/user";
import { deserializeDate, deserializeDateTime, formatDate, formatDateTime } from "@web/core/l10n/dates";
import { formatFloat, formatInteger } from "@web/views/fields/formatters";

/**
 * Short form of a large number in the user's language (vi: 2,9 T / 285,3 Tr, en: 2.9B / 285.3M), instead of
 * Odoo's one-letter k/M/G units which read oddly for currencies such as VND.
 */
export function compactNumber(value) {
    try {
        return new Intl.NumberFormat(user.lang || undefined, {
            notation: "compact",
            maximumFractionDigits: 1,
        }).format(value);
    } catch {
        return formatFloat(value, { humanReadable: true, decimals: 1 });
    }
}

function compactCurrency(value, currencyId) {
    const currency = getCurrency(currencyId);
    const amount = compactNumber(value);
    if (!currency) {
        return amount;
    }
    return currency.position === "after" ? `${amount}\u00a0${currency.symbol}` : `${currency.symbol}\u00a0${amount}`;
}

/**
 * Format a payload value according to the payload "format" key
 * (integer | float | percent | currency | duration, plus date | datetime |
 * boolean | char for table cells).
 */
export function formatValue(value, format, { currencyId, unit, compact = false } = {}) {
    if (value === null || value === undefined || value === "") {
        return "";
    }
    if (typeof value !== "number") {
        if (format === "date" && value) {
            return formatDate(deserializeDate(value));
        }
        if (format === "datetime" && value) {
            return formatDateTime(deserializeDateTime(value));
        }
        if (format === "boolean" || typeof value === "boolean") {
            return value ? "✓" : "";
        }
        return String(value);
    }
    const humanReadable = compact && Math.abs(value) >= 1e6;
    let result;
    switch (format) {
        case "integer":
            result = humanReadable ? compactNumber(value) : formatInteger(Math.round(value));
            break;
        case "percent":
            return `${formatFloat(value, { digits: [16, 1], trailingZeros: false })}%`;
        case "currency":
            return humanReadable
                ? compactCurrency(value, currencyId)
                : formatCurrency(value, currencyId, { digits: [16, 0] });
        case "duration":
            return `${formatFloat(value, { digits: [16, 1], trailingZeros: false })} ${_t("h")}`;
        case "boolean":
            return value ? "✓" : "";
        default:
            result = humanReadable
                ? compactNumber(value)
                : formatFloat(value, { digits: [16, 2], trailingZeros: false });
    }
    return unit ? `${result} ${unit}` : result;
}
