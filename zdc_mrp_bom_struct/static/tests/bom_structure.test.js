import { beforeEach, describe, expect, test } from "@odoo/hoot";
import { click, queryAll } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { mailModels } from "@mail/../tests/mail_test_helpers";
import { defineModels, fields, models, mountView, onRpc } from "@web/../tests/web_test_helpers";

describe.current.tags("desktop");

// ---------------------------------------------------------------------------
// Data: a BoM of 4 lines, the first one with a structure
// ---------------------------------------------------------------------------

const METAL = { id: 1, name: "Metal parts", color: 4 };
const UPHOLSTERY = { id: 2, name: "Upholstery", color: 9 };

function makeIssue(line, productId, component, suggestion = false) {
    return {
        line,
        // the lines of the BoM are saved: their key is their id (here, their number)
        key: line,
        product_id: productId,
        component,
        message: `Line No. ${line}, component [${component}] has no value in the "Structure" column.`,
        suggestion,
    };
}

const ISSUES = [
    makeIssue(2, 2, "Fabric", UPHOLSTERY),
    makeIssue(3, 3, "Gas lift", METAL),
    makeIssue(4, 4, "Screw"),
];

class MrpStructureElement extends models.Model {
    _name = "mrp.structure.element";

    name = fields.Char();
    color = fields.Integer();

    _records = [
        { id: METAL.id, name: METAL.name, color: METAL.color },
        { id: UPHOLSTERY.id, name: UPHOLSTERY.name, color: UPHOLSTERY.color },
    ];
}

class ProductProduct extends models.Model {
    _name = "product.product";

    name = fields.Char();

    _records = [
        { id: 1, name: "Frame" },
        { id: 2, name: "Fabric" },
        { id: 3, name: "Gas lift" },
        { id: 4, name: "Screw" },
    ];
}

class MrpBomLine extends models.Model {
    _name = "mrp.bom.line";

    bom_id = fields.Many2one({ relation: "mrp.bom" });
    product_id = fields.Many2one({ relation: "product.product" });
    structure_id = fields.Many2one({ relation: "mrp.structure.element" });
    structure_color = fields.Integer();

    _records = [
        { id: 1, bom_id: 1, product_id: 1, structure_id: METAL.id, structure_color: METAL.color },
        { id: 2, bom_id: 1, product_id: 2 },
        { id: 3, bom_id: 1, product_id: 3 },
        { id: 4, bom_id: 1, product_id: 4 },
    ];
}

class MrpBom extends models.Model {
    _name = "mrp.bom";

    use_structure = fields.Boolean();
    structure_confirm_reset = fields.Boolean();
    structure_filled_count = fields.Integer();
    structure_issues = fields.Json();
    structure_breakdown = fields.Json();
    bom_line_ids = fields.One2many({ relation: "mrp.bom.line", relation_field: "bom_id" });

    _records = [
        {
            id: 1,
            use_structure: true,
            structure_filled_count: 1,
            structure_issues: ISSUES,
            structure_breakdown: {
                total: 4,
                segments: [{ ...METAL, count: 1, lines: [1], keys: [1] }],
                missing: { count: 3, lines: [2, 3, 4], keys: [2, 3, 4] },
            },
            bom_line_ids: [1, 2, 3, 4],
        },
    ];
}

// the services of the dependencies (mail) need their models as well
defineModels({ ...mailModels, MrpStructureElement, ProductProduct, MrpBomLine, MrpBom });

const makeArch = (listAttrs = "") => /* xml */ `
    <form>
        <sheet>
            <field name="structure_confirm_reset" invisible="1"/>
            <field name="structure_filled_count" invisible="1"/>
            <field name="use_structure" widget="zdc_structure_toggle"/>
            <field name="structure_breakdown" widget="zdc_structure_bar"/>
            <field name="structure_issues" widget="zdc_structure_issues"/>
            <field name="bom_line_ids">
                <list editable="bottom" ${listAttrs}>
                    <field name="product_id"/>
                    <field name="structure_color" column_invisible="1"/>
                    <field name="structure_id" widget="zdc_structure_line_many2one"
                           options="{'color_field': 'structure_color', 'highlight_missing': True}"/>
                </list>
            </field>
        </sheet>
    </form>`;

function mountBom({ listAttrs } = {}) {
    return mountView({ type: "form", resModel: "mrp.bom", resId: 1, arch: makeArch(listAttrs) });
}

/** Let the list load another page and render it. */
async function waitForPage() {
    for (let frame = 0; frame < 5; frame++) {
        await animationFrame();
    }
}

function setBomValues(values) {
    Object.assign(MrpBom._records[0], values);
}

const row = (index) => `.o_data_row:eq(${index})`;

// ---------------------------------------------------------------------------
// "Structure" cell of the lines
// ---------------------------------------------------------------------------

describe("structure cell", () => {
    test("shows the element as a colored tag and flags the empty lines", async () => {
        await mountBom();
        expect(`${row(0)} .o_field_widget[name=structure_id] .o_tag`).toHaveText("Metal parts");
        expect(`${row(0)} .o_field_widget[name=structure_id] .o_tag`).toHaveClass("o_tag_color_4");
        expect(".o_data_row .o_zdc_structure_missing").toHaveCount(3);
        expect(`${row(1)} .o_zdc_structure_missing`).toHaveText("Not set");
    });
});

// ---------------------------------------------------------------------------
// Banner
// ---------------------------------------------------------------------------

describe("banner", () => {
    test("lists up to two lines without accordion", async () => {
        setBomValues({ structure_issues: ISSUES.slice(0, 2) });
        await mountBom();
        expect(".o_zdc_structure_banner .fw-bold").toHaveText(
            '2 component lines have no value in the "Structure" column'
        );
        expect(".o_zdc_structure_issue").toHaveCount(2);
        expect(".o_zdc_structure_toggle").toHaveCount(0);
        expect(".o_zdc_structure_more").toHaveCount(0);
    });

    test("folds the lines after the first one in an accordion", async () => {
        await mountBom();
        expect(".o_zdc_structure_more .o_zdc_structure_issue").toHaveCount(2);
        expect(".o_zdc_structure_more").not.toHaveClass("o_expanded");
        expect(".o_zdc_structure_more").toHaveAttribute("inert");
        expect(".o_zdc_structure_toggle").toHaveText("2 more");
        expect(".o_zdc_structure_toggle").toHaveAttribute("aria-expanded", "false");

        await click(".o_zdc_structure_toggle");
        await animationFrame();
        expect(".o_zdc_structure_more").toHaveClass("o_expanded");
        expect(".o_zdc_structure_more").not.toHaveAttribute("inert");
        expect(".o_zdc_structure_toggle").toHaveText("Show less");
        expect(".o_zdc_structure_toggle").toHaveAttribute("aria-expanded", "true");
        // the entries appear one after the other
        expect(queryAll(".o_zdc_structure_more li").map((li) => li.style.cssText)).toEqual([
            "--zdc-reveal-delay: 60ms;",
            "--zdc-reveal-delay: 85ms;",
        ]);

        await click(".o_zdc_structure_toggle");
        await animationFrame();
        expect(".o_zdc_structure_more").not.toHaveClass("o_expanded");
        expect(".o_zdc_structure_toggle").toHaveText("2 more");
    });

    test("clicking an entry flashes its line", async () => {
        await mountBom();
        await click(".o_zdc_structure_issue:first");
        await animationFrame();
        expect(row(1)).toHaveClass(["o_zdc_structure_flash", "o_zdc_structure_flash_danger"]);
        expect(row(2)).not.toHaveClass("o_zdc_structure_flash");
    });

    test("fills in every suggestion with a single onchange", async () => {
        MrpBom._onChanges = {
            bom_line_ids(record) {
                record.structure_issues = [ISSUES[2]];
            },
        };
        onRpc("onchange", () => {
            expect.step("onchange");
        });
        await mountBom();
        expect(".o_zdc_structure_suggestion").toHaveCount(2);
        expect(".o_zdc_structure_autofill .o_zdc_structure_autofill_count").toHaveText("2");

        await click(".o_zdc_structure_autofill");
        await animationFrame();
        expect.verifySteps(["onchange"]);
        expect(`${row(1)} .o_tag`).toHaveText("Upholstery");
        expect(`${row(1)} .o_tag`).toHaveClass("o_tag_color_9");
        expect(`${row(2)} .o_tag`).toHaveText("Metal parts");
        expect(`${row(2)} .o_tag`).toHaveClass("o_tag_color_4");
        expect(`${row(3)} .o_zdc_structure_missing`).toHaveCount(1);
        // the filled lines flash in green
        expect(row(1)).toHaveClass("o_zdc_structure_flash_success");
        expect(row(2)).toHaveClass("o_zdc_structure_flash_success");
        // the banner follows the onchange
        expect(".o_zdc_structure_issue").toHaveCount(1);
        expect(".o_zdc_structure_autofill").toHaveCount(0);
    });

    test("applies one suggestion from its tag", async () => {
        await mountBom();
        await click(".o_zdc_structure_suggestion:first");
        await animationFrame();
        expect(`${row(1)} .o_tag`).toHaveText("Upholstery");
        expect(`${row(2)} .o_zdc_structure_missing`).toHaveCount(1);
    });

    test("an entry of a line on another page opens that page", async () => {
        await mountBom({ listAttrs: 'limit="2"' });
        expect(".o_data_row").toHaveCount(2);
        await click(".o_zdc_structure_toggle");
        await animationFrame();
        // line No. 4 (Screw), on the second page
        await click(".o_zdc_structure_issue:eq(2)");
        await waitForPage();
        expect(".o_field_widget[name=bom_line_ids] .o_pager_value").toHaveText("3-4");
        expect(`${row(1)} .o_data_cell:first`).toHaveText("Screw");
        expect(row(1)).toHaveClass("o_zdc_structure_flash_danger");
        expect(row(0)).not.toHaveClass("o_zdc_structure_flash");
    });

    test("an entry of a line on another page leaves the edited row first", async () => {
        await mountBom({ listAttrs: 'limit="2"' });
        await click(".o_zdc_structure_toggle");
        await animationFrame();
        // a new empty row on the full first page
        await click(".o_field_x2many_list_row_add a");
        await animationFrame();
        expect(".o_data_row").toHaveCount(3);
        expect(".o_selected_row").toHaveCount(1);
        await click(".o_zdc_structure_issue:eq(2)");
        await waitForPage();
        // the empty row is abandoned and the page has its usual size
        expect(".o_field_widget[name=bom_line_ids] .o_pager_value").toHaveText("3-4");
        expect(".o_field_widget[name=bom_line_ids] .o_pager_limit").toHaveText("4");
        expect(".o_selected_row").toHaveCount(0);
        expect(`${row(1)} .o_data_cell:first`).toHaveText("Screw");
        expect(row(1)).toHaveClass("o_zdc_structure_flash_danger");
        await click(".o_field_widget[name=bom_line_ids] .o_pager_previous");
        await waitForPage();
        expect(".o_data_row").toHaveCount(2);
        expect(".o_selected_row").toHaveCount(0);
    });

    test("finds its line whatever the sorting of the list", async () => {
        await mountBom();
        // the list sorted by component: Fabric, Frame, Gas lift, Screw
        await click(".o_list_table th[data-name=product_id]");
        await animationFrame();
        expect(`${row(0)} .o_data_cell:first`).toHaveText("Fabric");
        await click(".o_zdc_structure_issue:first");
        await waitForPage();
        expect(row(0)).toHaveClass("o_zdc_structure_flash_danger");
        expect(row(1)).not.toHaveClass("o_zdc_structure_flash");
    });

    test("fills in the lines of the other pages too", async () => {
        await mountBom({ listAttrs: 'limit="2"' });
        await click(".o_zdc_structure_autofill");
        await animationFrame();
        // line No. 2, displayed
        expect(`${row(1)} .o_tag`).toHaveText("Upholstery");
        expect(row(1)).toHaveClass("o_zdc_structure_flash_success");
        // line No. 3, on the second page, is updated without leaving the first one
        expect(".o_field_widget[name=bom_line_ids] .o_pager_value").toHaveText("1-2");
        await click(".o_field_widget[name=bom_line_ids] .o_pager_next");
        await waitForPage();
        expect(`${row(0)} .o_tag`).toHaveText("Metal parts");
        expect(`${row(0)} .o_tag`).toHaveClass("o_tag_color_4");
        expect(`${row(1)} .o_zdc_structure_missing`).toHaveCount(1);
    });

    test("does not apply a suggestion to a line that changed", async () => {
        // the issue was computed for another component of the line
        setBomValues({ structure_issues: [makeIssue(2, 3, "Gas lift", METAL)] });
        await mountBom();
        await click(".o_zdc_structure_suggestion");
        await animationFrame();
        expect(`${row(1)} .o_zdc_structure_missing`).toHaveCount(1);
    });
});

// ---------------------------------------------------------------------------
// Segmented bar
// ---------------------------------------------------------------------------

describe("completion bar", () => {
    test("shows one segment per element and the missing lines", async () => {
        await mountBom();
        const segments = queryAll(".o_zdc_structure_bar_segment");
        expect(segments).toHaveLength(2);
        expect(segments[0]).toHaveClass("o_zdc_structure_color_4");
        expect(segments[0]).toHaveAttribute("style", "flex-grow: 1");
        expect(segments[0]).toHaveAttribute("data-tooltip", "Metal parts — lines: 1 of 4 (No. 1)");
        expect(segments[1]).toHaveClass("o_zdc_structure_segment_missing");
        expect(segments[1]).toHaveAttribute("style", "flex-grow: 3");
        expect(segments[1]).toHaveAttribute("data-tooltip", "Not set — lines: 3 of 4 (No. 2, 3, 4)");
        expect(".o_zdc_structure_bar_value").toHaveText("25%");
        expect(".o_zdc_structure_bar").not.toHaveClass("o_zdc_structure_bar_complete");
    });

    test("flashes the lines of a segment, on their page", async () => {
        await mountBom({ listAttrs: 'limit="2"' });
        await click(".o_zdc_structure_segment_missing");
        await waitForPage();
        // the first missing line (No. 2) is on the first page
        expect(row(1)).toHaveClass("o_zdc_structure_flash_danger");
        expect(".o_field_widget[name=bom_line_ids] .o_pager_value").toHaveText("1-2");
    });

    test("flashes the lines of a segment", async () => {
        await mountBom();
        await click(".o_zdc_structure_segment_missing");
        await animationFrame();
        for (const index of [1, 2, 3]) {
            expect(row(index)).toHaveClass("o_zdc_structure_flash_danger");
        }
        await click(".o_zdc_structure_bar_segment:first");
        await animationFrame();
        expect(row(0)).toHaveClass("o_zdc_structure_flash_color_4");
    });

    test("rounds the completion down and marks a complete structure", async () => {
        setBomValues({
            structure_breakdown: {
                total: 3,
                segments: [{ ...METAL, count: 2, lines: [1, 2], keys: [1, 2] }],
                missing: { count: 1, lines: [3], keys: [3] },
            },
        });
        await mountBom();
        expect(".o_zdc_structure_bar_value").toHaveText("66%");
    });

    test("marks a complete structure", async () => {
        setBomValues({
            structure_breakdown: {
                total: 2,
                segments: [
                    { ...METAL, count: 1, lines: [1], keys: [1] },
                    { ...UPHOLSTERY, count: 1, lines: [2], keys: [2] },
                ],
                missing: { count: 0, lines: [], keys: [] },
            },
        });
        await mountBom();
        expect(".o_zdc_structure_bar").toHaveClass("o_zdc_structure_bar_complete");
        expect(".o_zdc_structure_bar_value").toHaveText("100%");
        expect(".o_zdc_structure_bar_value .fa-check-circle").toHaveCount(1);
        expect(".o_zdc_structure_segment_missing").toHaveCount(0);
    });
});

// ---------------------------------------------------------------------------
// Confirmation before clearing the structure
// ---------------------------------------------------------------------------

describe("confirmation dialog", () => {
    beforeEach(() => {
        setBomValues({ structure_confirm_reset: true });
        onRpc("onchange", () => {
            expect.step("onchange");
        });
    });

    test("cancel keeps the structure", async () => {
        await mountBom();
        await click(".o_field_widget[name=use_structure] input");
        await animationFrame();
        expect(".modal .modal-title").toHaveText("Clear the structure?");
        expect(".modal .modal-body").toHaveText(
            'This change clears the "Structure" column in 1 line(s) of the bill of materials.'
        );
        await click(".modal-footer .btn-secondary");
        await animationFrame();
        expect(".modal").toHaveCount(0);
        expect(".o_field_widget[name=use_structure] input").toBeChecked();
        expect.verifySteps([]);
    });

    test("confirm applies the change", async () => {
        await mountBom();
        await click(".o_field_widget[name=use_structure] input");
        await animationFrame();
        await click(".modal-footer .btn-primary");
        await animationFrame();
        expect(".modal").toHaveCount(0);
        expect(".o_field_widget[name=use_structure] input").not.toBeChecked();
    });

    test("no dialog when the feature is disabled", async () => {
        setBomValues({ structure_confirm_reset: false });
        await mountBom();
        await click(".o_field_widget[name=use_structure] input");
        await animationFrame();
        expect(".modal").toHaveCount(0);
        expect(".o_field_widget[name=use_structure] input").not.toBeChecked();
    });
});
