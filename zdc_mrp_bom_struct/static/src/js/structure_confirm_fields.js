import { useState } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import {
    BooleanToggleField,
    booleanToggleField,
} from "@web/views/fields/boolean_toggle/boolean_toggle_field";
import {
    buildM2OFieldDescription,
    Many2OneField,
} from "@web/views/fields/many2one/many2one_field";
import { RadioField, radioField } from "@web/views/fields/radio/radio_field";

/**
 * Confirmation before the "Structure" column of the BoM lines is cleared.
 *
 * The three header fields that clear the column (BoM type, "Structure"
 * checkbox and product group) use the widgets below. Before the new value
 * reaches the record, they ask for a confirmation when the feature is enabled
 * in the settings and at least one line has a structure. "Cancel" keeps the
 * record untouched and re-mounts the input, so it shows the previous value
 * again. The server then clears the lines in its onchange, without the
 * notification used when the feature is disabled.
 */

/**
 * @param {import("@web/model/relational_model/record").Record} record
 * @param {string} fieldName
 * @param {any} value new value of the field
 * @returns {boolean} whether the change clears the structure of the lines
 */
export function changeClearsStructure(record, fieldName, value) {
    const data = record.data;
    switch (fieldName) {
        case "use_structure":
            return Boolean(data.use_structure) && !value;
        case "structure_product_id":
            return (data.structure_product_id?.id || false) !== (value?.id || false);
        case "type":
            return data.type === "normal" && value !== "normal";
    }
    return false;
}

function countStructuredLines(record) {
    const loadedLines = record.data.bom_line_ids?.records || [];
    const loadedCount = loadedLines.filter((line) => line.data.structure_id).length;
    // the server count also covers the lines of the pages not loaded yet
    return Math.max(record.data.structure_filled_count || 0, loadedCount);
}

/**
 * @returns {(record, fieldName: string, value: any) => Promise<boolean>}
 *      resolves to true when the change can be applied
 */
export function useStructureResetConfirmation() {
    const dialog = useService("dialog");
    return (record, fieldName, value) => {
        if (!record.data.structure_confirm_reset || !changeClearsStructure(record, fieldName, value)) {
            return Promise.resolve(true);
        }
        const count = countStructuredLines(record);
        if (!count) {
            return Promise.resolve(true);
        }
        return new Promise((resolve) => {
            dialog.add(
                ConfirmationDialog,
                {
                    title: _t("Clear the structure?"),
                    body: _t(
                        'This change clears the "Structure" column in %s line(s) of the bill of materials.',
                        count
                    ),
                    confirmLabel: _t("Confirm change"),
                    cancelLabel: _t("Cancel"),
                    confirm: () => resolve(true),
                    cancel: () => resolve(false),
                },
                // closing the dialog with the "x" or Escape cancels the change too
                { onClose: () => resolve(false) }
            );
        });
    };
}

export class StructureToggleField extends BooleanToggleField {
    static template = "zdc_mrp_bom_struct.StructureToggleField";

    setup() {
        super.setup();
        this.confirmReset = useStructureResetConfirmation();
        this.resetState = useState({ revision: 0 });
    }

    async onChange(newValue) {
        if (await this.confirmReset(this.props.record, this.props.name, newValue)) {
            return super.onChange(newValue);
        }
        this.resetState.revision++;
    }
}

export class StructureRadioField extends RadioField {
    static template = "zdc_mrp_bom_struct.StructureRadioField";

    setup() {
        super.setup();
        this.confirmReset = useStructureResetConfirmation();
        this.resetState = useState({ revision: 0 });
    }

    async onChange(item) {
        const value = this.type === "selection" ? item[0] : item && { id: item[0] };
        if (await this.confirmReset(this.props.record, this.props.name, value)) {
            return super.onChange(item);
        }
        this.resetState.revision++;
    }
}

export class StructureMany2OneField extends Many2OneField {
    static template = "zdc_mrp_bom_struct.StructureMany2OneField";

    setup() {
        super.setup();
        this.confirmReset = useStructureResetConfirmation();
        this.resetState = useState({ revision: 0 });
    }

    get m2oProps() {
        const props = super.m2oProps;
        const update = props.update;
        return {
            ...props,
            update: async (value, options) => {
                if (await this.confirmReset(this.props.record, this.props.name, value)) {
                    return update(value, options);
                }
                this.resetState.revision++;
            },
        };
    }
}

const fieldsRegistry = registry.category("fields");
fieldsRegistry.add("zdc_structure_toggle", {
    ...booleanToggleField,
    component: StructureToggleField,
});
fieldsRegistry.add("zdc_structure_radio", {
    ...radioField,
    component: StructureRadioField,
});
fieldsRegistry.add("zdc_structure_many2one", buildM2OFieldDescription(StructureMany2OneField));
