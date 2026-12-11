import { Component, useRef } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { formatPercentage } from "@web/views/fields/formatters";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { flashBomLines } from "./structure_utils";

/**
 * Completion of the structure as a bar split by structure element.
 *
 * Each segment has the color of its element (the color of its tags) and a
 * width proportional to its number of lines; the lines without structure are
 * a striped red segment. In the BoM form, clicking a segment flashes its
 * lines. The data comes from `mrp.bom.structure_breakdown`.
 */
export class StructureBarField extends Component {
    static template = "zdc_mrp_bom_struct.StructureBarField";
    static props = { ...standardFieldProps };

    setup() {
        this.rootRef = useRef("root");
    }

    get breakdown() {
        const value = this.props.record.data[this.props.name];
        return {
            total: value?.total || 0,
            segments: value?.segments || [],
            missing: value?.missing || { count: 0, lines: [], keys: [] },
        };
    }

    get segments() {
        const { segments, missing } = this.breakdown;
        const result = segments.map((segment) => ({
            key: `element_${segment.id}`,
            count: segment.count,
            lines: segment.lines,
            keys: segment.keys || [],
            className: `o_zdc_structure_color_${segment.color || 0}`,
            flash: `color_${segment.color || 0}`,
            tooltip: this.getTooltip(segment.name, segment.lines),
        }));
        if (missing.count) {
            result.push({
                key: "missing",
                count: missing.count,
                lines: missing.lines,
                keys: missing.keys || [],
                className: "o_zdc_structure_segment_missing",
                flash: "danger",
                tooltip: this.getTooltip(_t("Not set"), missing.lines),
            });
        }
        return result;
    }

    get filledCount() {
        const { total, missing } = this.breakdown;
        return total - missing.count;
    }

    get isComplete() {
        return this.breakdown.total > 0 && !this.breakdown.missing.count;
    }

    get percentLabel() {
        const { total } = this.breakdown;
        // rounded down: 99.6% of the lines is not "100%"
        const ratio = total ? Math.floor((100 * this.filledCount) / total) / 100 : 0;
        return formatPercentage(ratio, { digits: [false, 0] });
    }

    get ariaLabel() {
        return _t("Structure set on %(count)s of %(total)s component lines", {
            count: this.filledCount,
            total: this.breakdown.total,
        });
    }

    getTooltip(name, lines) {
        return _t("%(name)s — lines: %(count)s of %(total)s (No. %(numbers)s)", {
            name,
            count: lines.length,
            total: this.breakdown.total,
            numbers: lines.join(", "),
        });
    }

    onClickSegment(segment) {
        return flashBomLines(this.rootRef.el, this.props.record, segment.keys, {
            variant: segment.flash,
        });
    }
}

registry.category("fields").add("zdc_structure_bar", {
    component: StructureBarField,
    supportedTypes: ["json"],
});
