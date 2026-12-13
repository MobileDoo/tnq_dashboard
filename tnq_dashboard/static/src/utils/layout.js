/**
 * Pure helpers for the dashboard grid layout.
 * A layout is an array of {id, x, y, w, h} in grid cells (x/y are 0-based).
 */

export function overlaps(a, b) {
    return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

export function clampItem(item, columns) {
    item.w = Math.max(1, Math.min(Math.round(item.w) || 1, columns));
    item.h = Math.max(1, Math.round(item.h) || 1);
    item.x = Math.max(0, Math.min(Math.round(item.x) || 0, columns - item.w));
    item.y = Math.max(0, Math.round(item.y) || 0);
    return item;
}

/**
 * Move every item up as long as it does not collide. When `pinned` is given
 * (the item being dragged), it keeps its position and other items take the
 * first free slot from the top, which lets them "swap" with the dragged one.
 */
export function compact(layout, pinned = null) {
    const sorted = layout.filter((l) => l !== pinned).sort((a, b) => a.y - b.y || a.x - b.x);
    const done = pinned ? [pinned] : [];
    for (const item of sorted) {
        if (pinned) {
            for (let y = 0; y <= item.y; y++) {
                if (!done.some((d) => overlaps(d, { ...item, y }))) {
                    item.y = y;
                    break;
                }
            }
        } else {
            while (item.y > 0 && !done.some((d) => overlaps(d, { ...item, y: item.y - 1 }))) {
                item.y--;
            }
        }
        done.push(item);
    }
    return layout;
}

/**
 * Resolve collisions after `movedId` changed position or size: items that
 * overlap are pushed down, then the layout is compacted.
 */
export function resolveLayout(layout, movedId, columns, { pin = true } = {}) {
    for (const item of layout) {
        clampItem(item, columns);
    }
    const moved = layout.find((l) => l.id === movedId) || null;
    const placed = moved ? [moved] : [];
    const others = layout.filter((l) => l !== moved).sort((a, b) => a.y - b.y || a.x - b.x);
    for (const item of others) {
        let collision = placed.find((p) => overlaps(p, item));
        while (collision) {
            item.y = collision.y + collision.h;
            collision = placed.find((p) => overlaps(p, item));
        }
        placed.push(item);
    }
    return compact(layout, pin ? moved : null);
}

/** First free slot (top to bottom, left to right) for a w x h gadget. */
export function findFreeSpot(layout, w, h, columns) {
    w = Math.min(w, columns);
    for (let y = 0; y < 1000; y++) {
        for (let x = 0; x <= columns - w; x++) {
            const candidate = { x, y, w, h };
            if (!layout.some((l) => overlaps(l, candidate))) {
                return candidate;
            }
        }
    }
    return { x: 0, y: Math.max(0, ...layout.map((l) => l.y + l.h)), w, h };
}

export function layoutOf(items) {
    return items.map(({ id, x, y, w, h }) => ({ id, x, y, w, h }));
}

/** Default size of a new gadget, by payload type. */
export function defaultSize(type) {
    switch (type) {
        case "number":
            return { w: 3, h: 2 };
        case "gauge":
            return { w: 3, h: 4 };
        case "table":
        case "records":
            return { w: 6, h: 4 };
        case "text":
            return { w: 4, h: 2 };
        default:
            return { w: 4, h: 4 };
    }
}
