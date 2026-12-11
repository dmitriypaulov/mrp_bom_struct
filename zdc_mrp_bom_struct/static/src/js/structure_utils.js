import { x2ManyCommands } from "@web/core/orm_service";

const FLASH_CLASS = "o_zdc_structure_flash";
// frames to wait for the rows of another page of the list to be rendered
const MAX_RENDER_FRAMES = 20;

/**
 * Key of a component line, as sent by the server (see mrp.bom._get_line_key):
 * the id of a saved line, the virtual id of a new one. Unlike the position of
 * the row, it does not depend on the page or the sorting of the list.
 *
 * @param {import("@web/model/relational_model/record").Record} line
 * @returns {number|string}
 */
export function getLineKey(line) {
    return line.isNew ? line._virtualId : line.resId;
}

/**
 * @param {import("@web/model/relational_model/static_list").StaticList} list
 * @param {number|string} key
 * @returns {import("@web/model/relational_model/record").Record|undefined}
 *      the line, when it is on the displayed page
 */
function findDisplayedLine(list, key) {
    return list.records.find((line) => getLineKey(line) === key);
}

/**
 * Display the page of the list containing the given line. As with the pager of
 * the list, the edited row is left first: validated, or abandoned when it is
 * a new empty row (which also gives back the page size temporarily increased
 * for it). The page is computed once this is done.
 */
async function showPageOf(list, key) {
    if (!list.limit || !list.currentIds.includes(key)) {
        return;
    }
    if (!(await list.leaveEditMode())) {
        return;
    }
    const index = list.currentIds.indexOf(key);
    if (index < 0) {
        return;
    }
    const limit = list.limit;
    await list.load({ offset: Math.floor(index / limit) * limit, limit });
}

/**
 * Rows of the given lines, once they are rendered.
 *
 * @param {HTMLElement} sheet
 * @param {import("@web/model/relational_model/record").Record[]} lines
 * @returns {Promise<HTMLElement[]>}
 */
async function waitForRows(sheet, lines) {
    const query = () =>
        lines
            .map((line) =>
                sheet.querySelector(
                    `.o_field_widget[name="bom_line_ids"] .o_data_row[data-id="${line.id}"]`
                )
            )
            .filter(Boolean);
    let rows = query();
    for (let frame = 0; rows.length < lines.length && frame < MAX_RENDER_FRAMES; frame++) {
        await new Promise((resolve) => requestAnimationFrame(resolve));
        rows = query();
    }
    return rows;
}

/**
 * Scroll to the given lines and make them flash. When the first line is on
 * another page of the list, that page is displayed first.
 *
 * @param {HTMLElement} el element of the form
 * @param {import("@web/model/relational_model/record").Record} record the BoM
 * @param {Array<number|string>} keys keys of the lines
 * @param {Object} [options]
 * @param {string} [options.variant] "danger", "success" or "color_<index>"
 * @param {boolean} [options.showPage] change the page of the list if needed
 */
export async function flashBomLines(el, record, keys, { variant = "danger", showPage = true } = {}) {
    // the form stays, even when the element (e.g. the banner) disappears
    const sheet = el?.closest(".o_form_sheet");
    const list = record.data.bom_line_ids;
    if (!sheet || !list || !keys.length) {
        return;
    }
    if (showPage && !findDisplayedLine(list, keys[0])) {
        await showPageOf(list, keys[0]);
    }
    const lines = keys.map((key) => findDisplayedLine(list, key)).filter(Boolean);
    const rows = await waitForRows(sheet, lines);
    if (!rows.length) {
        return;
    }
    rows[0].scrollIntoView({ behavior: "smooth", block: "center" });
    for (const row of rows) {
        row.classList.remove(...[...row.classList].filter((cls) => cls.startsWith(FLASH_CLASS)));
        // restart the animation when the same line flashes twice
        void row.offsetWidth;
        row.classList.add(FLASH_CLASS, `${FLASH_CLASS}_${variant}`);
    }
}

/**
 * Set the suggested structure element on the lines of the given issues, in
 * one update of the record (a single onchange). Nothing is saved. The lines
 * of the other pages of the list are updated too.
 *
 * @param {import("@web/model/relational_model/record").Record} record the BoM
 * @param {Object[]} issues entries of `structure_issues` with a suggestion
 * @returns {Promise<Array<number|string>>} keys of the updated lines
 */
export async function applyStructureSuggestions(record, issues) {
    const list = record.data.bom_line_ids;
    if (!list) {
        return [];
    }
    const commands = [];
    const keys = [];
    for (const issue of issues) {
        if (!issue.suggestion || !list.currentIds.includes(issue.key)) {
            continue;
        }
        // the displayed lines may have changed since the issues were computed
        const line = findDisplayedLine(list, issue.key);
        if (line && (line.data.structure_id || line.data.product_id?.id !== issue.product_id)) {
            continue;
        }
        const { id: elementId, name, color } = issue.suggestion;
        const values = { structure_id: { id: elementId, display_name: name } };
        if ("structure_color" in list.activeFields) {
            // related field: not recomputed by the onchange of the BoM
            values.structure_color = color || 0;
        }
        commands.push([x2ManyCommands.UPDATE, issue.key, values]);
        keys.push(issue.key);
    }
    if (commands.length) {
        await list.applyCommands(commands);
    }
    return keys;
}
