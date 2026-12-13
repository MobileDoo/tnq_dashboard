import { markup } from "@odoo/owl";

/**
 * Minimal, safe Markdown renderer for text gadgets: the source is HTML-escaped
 * first, then a small subset is converted (headings, bold, italic, inline code,
 * links, bullet / numbered lists, paragraphs, horizontal rules).
 */
function escapeHtml(text) {
    return text
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#x27;");
}

function inline(text) {
    return text
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
        .replace(/\[([^\]]+)\]\(((?:https?:\/\/|mailto:|\/)[^)\s]*)\)/g, (match, label, url) => {
            const external = /^https?:/.test(url);
            return `<a href="${url}"${external ? ' target="_blank" rel="noopener noreferrer"' : ""}>${label}</a>`;
        });
}

export function renderMarkdown(source) {
    const lines = escapeHtml(source || "").split(/\r?\n/);
    const html = [];
    let list = null;
    let paragraph = [];
    const flushParagraph = () => {
        if (paragraph.length) {
            html.push(`<p>${inline(paragraph.join(" "))}</p>`);
            paragraph = [];
        }
    };
    const closeList = () => {
        if (list) {
            html.push(`</${list}>`);
            list = null;
        }
    };
    for (const raw of lines) {
        const line = raw.trimEnd();
        let match;
        if (!line.trim()) {
            flushParagraph();
            closeList();
        } else if ((match = line.match(/^(#{1,4})\s+(.*)$/))) {
            flushParagraph();
            closeList();
            const level = match[1].length + 2; // h3..h6 inside a gadget
            html.push(`<h${level}>${inline(match[2])}</h${level}>`);
        } else if (/^(-{3,}|\*{3,})$/.test(line.trim())) {
            flushParagraph();
            closeList();
            html.push("<hr/>");
        } else if ((match = line.match(/^\s*[-*]\s+(.*)$/))) {
            flushParagraph();
            if (list !== "ul") {
                closeList();
                html.push("<ul>");
                list = "ul";
            }
            html.push(`<li>${inline(match[1])}</li>`);
        } else if ((match = line.match(/^\s*\d+[.)]\s+(.*)$/))) {
            flushParagraph();
            if (list !== "ol") {
                closeList();
                html.push("<ol>");
                list = "ol";
            }
            html.push(`<li>${inline(match[1])}</li>`);
        } else {
            closeList();
            paragraph.push(line.trim());
        }
    }
    flushParagraph();
    closeList();
    return markup(html.join(""));
}
