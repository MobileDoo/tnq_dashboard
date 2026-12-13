import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

const INDUSTRY_ICONS = {
    general: "grid_view",
    manufacturing: "factory",
    it_outsourcing: "code",
    services: "business",
    trading: "local_shipping",
};

/** "Create from template" gallery, grouped by industry. */
export class OptTemplateGalleryDialog extends Component {
    static template = "tnq_dashboard.TemplateGalleryDialog";
    static components = { Dialog };
    props = useProps({
        close: t.function(),
        onUse: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ groups: [], industry: "", busy: false });
        onWillStart(async () => {
            this.state.groups = await this.orm.call("tnq.dashboard", "get_templates", []);
        });
    }

    get title() {
        return _t("Create from template");
    }

    get visibleGroups() {
        return this.state.industry
            ? this.state.groups.filter((g) => g.industry === this.state.industry)
            : this.state.groups;
    }

    icon(industry) {
        return INDUSTRY_ICONS[industry] || "grid_view";
    }

    previewUrl(template) {
        return `/web/image/tnq.dashboard/${template.id}/preview_image`;
    }

    async use(template) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            await this.props.onUse(template.id);
            this.props.close();
        } finally {
            this.state.busy = false;
        }
    }
}
