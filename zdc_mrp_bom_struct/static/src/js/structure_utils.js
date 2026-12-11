import { x2ManyCommands } from "@web/core/orm_service";

const FLASH_CLASS = "o_zdc_structure_flash";

/**
 * Rows of the component lines in the BoM form containing `el`, in the order
 * of the lines (the server numbers the lines in the same order).
 *
 * @param {HTMLElement} [el]
 * @returns {HTMLElement[]}
 */
export function getBomLineRows(el) {
    const form = el?.closest(".o_form_sheet");
    if (!form) {
        return [];
    }
    return [...form.querySelectorAll('.o_field_widget[name="bom_line_ids"] .o_data_row')];
}

/**
 * Scroll to the given lines and make them flash.
 *
 * @param {HTMLElement} el element of the form
 * @param {number[]} lineNumbers numbers of the lines, starting at 1
 * @param {string} [variant] "danger", "success" or "color_<index>"
 */
export function flashBomLines(el, lineNumbers, variant = "danger") {
    const rows = getBomLineRows(el);
    const targets = lineNumbers.map((number) => rows[number - 1]).filter(Boolean);
    if (!targets.length) {
        return;
    }
    targets[0].scrollIntoView({ behavior: "smooth", block: "center" });
    for (const row of targets) {
        row.classList.remove(...[...row.classList].filter((cls) => cls.startsWith(FLASH_CLASS)));
        // restart the animation when the same line flashes twice
        void row.offsetWidth;
        row.classList.add(FLASH_CLASS, `${FLASH_CLASS}_${variant}`);
    }
}

/**
 * Set the suggested structure element on the lines of the given issues, in
 * one update of the record (a single onchange). Nothing is saved.
 *
 * @param {import("@web/model/relational_model/record").Record} record the BoM
 * @param {Object[]} issues entries of `structure_issues` with a suggestion
 * @returns {Promise<number[]>} numbers of the updated lines
 */
export async function applyStructureSuggestions(record, issues) {
    const list = record.data.bom_line_ids;
    if (!list) {
        return [];
    }
    const commands = [];
    const lineNumbers = [];
    for (const issue of issues) {
        const line = list.records[issue.line - 1];
        // the lines may have changed since the issues were computed
        if (
            !issue.suggestion ||
            !line ||
            line.data.structure_id ||
            line.data.product_id?.id !== issue.product_id
        ) {
            continue;
        }
        // same key as the list uses for its own commands
        const id = line.isNew ? line._virtualId : line.resId;
        const { id: elementId, name, color } = issue.suggestion;
        const values = { structure_id: { id: elementId, display_name: name } };
        if ("structure_color" in line.data) {
            // related field: not recomputed by the onchange of the BoM
            values.structure_color = color || 0;
        }
        commands.push([x2ManyCommands.UPDATE, id, values]);
        lineNumbers.push(issue.line);
    }
    if (commands.length) {
        await list.applyCommands(commands);
    }
    return lineNumbers;
}
