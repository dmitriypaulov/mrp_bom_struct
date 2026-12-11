import { Component, useEffect, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import {
    buildM2OFieldDescription,
    extractM2OFieldProps,
    Many2OneField,
} from "@web/views/fields/many2one/many2one_field";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { applyStructureSuggestions, flashBomLines } from "./structure_utils";

/**
 * "Structure" cell of a BoM line.
 *
 * Read mode shows the element as a colored tag, like in the catalog, and an
 * empty structure as a red "Not set" tag: the whole row is highlighted (see
 * bom_structure.scss) until a value is selected. Edit mode keeps the standard
 * many2one input, underlined in red while empty.
 */
export class StructureLineMany2OneField extends Many2OneField {
    static template = "zdc_mrp_bom_struct.StructureLineMany2OneField";
    static props = {
        ...Many2OneField.props,
        colorField: { type: String, optional: true },
        highlightMissing: { type: Boolean, optional: true },
    };

    get value() {
        return this.props.record.data[this.props.name];
    }

    get colorIndex() {
        return (this.props.colorField && this.props.record.data[this.props.colorField]) || 0;
    }

    get isMissing() {
        return Boolean(this.props.highlightMissing && !this.value && this.props.record.data.product_id);
    }
}

const structureLineMany2OneField = buildM2OFieldDescription(StructureLineMany2OneField);
registry.category("fields").add("zdc_structure_line_many2one", {
    ...structureLineMany2OneField,
    extractProps(staticInfo, dynamicInfo) {
        return {
            ...extractM2OFieldProps(staticInfo, dynamicInfo),
            colorField: staticInfo.options.color_field,
            highlightMissing: Boolean(staticInfo.options.highlight_missing),
        };
    },
});

/**
 * Banner listing the component lines without structure, displayed
 * above the tabs of the BoM. The list is computed by the server from the
 * current (unsaved) values of the form, so it is always in sync with the
 * lines. Clicking an entry scrolls to the line and flashes it (after opening
 * its page when the list has several pages).
 *
 * With more than COLLAPSE_THRESHOLD entries, only the first one is shown by
 * default: the others are folded in an animated accordion ("N more").
 *
 * When the server knows the element usually used for a component (see
 * mrp.bom._get_structure_suggestions), the entry proposes it: the suggestion
 * can be applied line by line or for all the lines at once.
 */
const COLLAPSE_THRESHOLD = 2;
// cascade of the entries when the accordion opens (ms)
const REVEAL_DELAY = 60;
const REVEAL_STEP = 25;
const REVEAL_MAX_STEPS = 10;

export class StructureIssuesField extends Component {
    static template = "zdc_mrp_bom_struct.StructureIssuesField";
    static props = { ...standardFieldProps };

    setup() {
        this.rootRef = useRef("root");
        this.state = useState({ expanded: false });
        // once the list is short again, the next long one starts folded
        useEffect(
            (isCollapsible) => {
                if (!isCollapsible) {
                    this.state.expanded = false;
                }
            },
            () => [this.isCollapsible]
        );
    }

    get issues() {
        return this.props.record.data[this.props.name] || [];
    }

    get isCollapsible() {
        return this.issues.length > COLLAPSE_THRESHOLD;
    }

    get visibleIssues() {
        return this.isCollapsible ? this.issues.slice(0, 1) : this.issues;
    }

    get foldedIssues() {
        return this.isCollapsible ? this.issues.slice(1) : [];
    }

    get toggleLabel() {
        return this.state.expanded ? _t("Show less") : _t("%s more", this.foldedIssues.length);
    }

    get suggestedIssues() {
        return this.issues.filter((issue) => issue.suggestion);
    }

    revealStyle(index) {
        const delay = REVEAL_DELAY + Math.min(index, REVEAL_MAX_STEPS) * REVEAL_STEP;
        return `--zdc-reveal-delay: ${delay}ms`;
    }

    toggle() {
        this.state.expanded = !this.state.expanded;
    }

    get title() {
        const count = this.issues.length;
        return count === 1
            ? _t('1 component line has no value in the "Structure" column')
            : _t('%s component lines have no value in the "Structure" column', count);
    }

    onClickIssue(issue) {
        return flashBomLines(this.rootRef.el, this.props.record, [issue.key]);
    }

    /**
     * @param {Object[]} issues entries whose suggestion is applied
     */
    async applySuggestions(issues) {
        // the banner disappears when the last line is filled in: keep the form
        const formEl = this.rootRef.el?.closest(".o_form_sheet");
        const keys = await applyStructureSuggestions(this.props.record, issues);
        // the lines of the other pages are updated without leaving the current one
        return flashBomLines(formEl, this.props.record, keys, {
            variant: "success",
            showPage: false,
        });
    }
}

registry.category("fields").add("zdc_structure_issues", {
    component: StructureIssuesField,
    supportedTypes: ["json"],
});
