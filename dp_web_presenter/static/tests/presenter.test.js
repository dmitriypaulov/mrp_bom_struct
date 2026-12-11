import { describe, expect, test } from "@odoo/hoot";
import { click, edit, press, queryOne } from "@odoo/hoot-dom";
import { advanceTime, animationFrame } from "@odoo/hoot-mock";
import { Component, xml } from "@odoo/owl";
import {
    contains,
    defineActions,
    defineModels,
    fields,
    getService,
    models,
    mountWebClient,
    mountWithCleanup,
    onRpc,
    patchWithCleanup,
    webModels,
} from "@web/../tests/web_test_helpers";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { session } from "@web/session";
import { buildSelector, findElement, queryElements } from "@dp_web_presenter/core/dom_utils";
import { PROMPT_DELAY } from "@dp_web_presenter/core/presenter_service";
import { ElementPicker } from "@dp_web_presenter/picker/element_picker";
import { TourPlayer } from "@dp_web_presenter/player/tour_player";
import { TourPrompt } from "@dp_web_presenter/prompt/tour_prompt";

describe.current.tags("desktop");

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeStep(values) {
    return {
        type: "info",
        title: "",
        content: "",
        selector: false,
        text: false,
        done: false,
        done_text: false,
        position: "auto",
        value: false,
        action_id: false,
        optional: false,
        ...values,
    };
}

function makeTour(steps) {
    return {
        id: 1,
        name: "Test tour",
        finish_message: false,
        steps: steps.map((values, index) => makeStep({ id: index + 1, ...values })),
    };
}

/** Let the mocked time flow, step by step, so chained timers run too. */
async function runFor(ms, tick = 100) {
    for (let elapsed = 0; elapsed < ms; elapsed += tick) {
        await advanceTime(tick);
    }
    await animationFrame();
}

/** A small page with a button and an input, played over by the presenter. */
class Page extends Component {
    static template = xml`
        <div class="o_test_page p-5">
            <button class="btn o_test_new" t-on-click="() => this.props.onNew()">New</button>
            <input class="o_test_input"/>
            <div class="o_test_list">
                <span class="o_test_item">Frame</span>
                <span class="o_test_item">Screw</span>
            </div>
        </div>
        <TourPlayer t-if="props.tour" tour="props.tour" autoplay="!!props.autoplay"
                    doAction="props.doAction" onFinish="props.onFinish" onStop="props.onStop"/>`;
    static components = { TourPlayer };
    static props = ["*"];
}

async function mountPlayer(steps, { autoplay = false, doAction } = {}) {
    // as in the web client, the main components (the cursor of the player) come first
    await mountWithCleanup(MainComponentsContainer);
    await mountWithCleanup(Page, {
        props: {
            tour: makeTour(steps),
            autoplay,
            onNew: () => expect.step("new"),
            doAction: doAction || (async (actionId) => expect.step(`action ${actionId}`)),
            onFinish: () => expect.step("finish"),
            onStop: () => expect.step("stop"),
        },
    });
    await animationFrame();
}

// ---------------------------------------------------------------------------
// DOM helpers
// ---------------------------------------------------------------------------

test("elements are found by selector and text, never inside the presenter", async () => {
    await mountWithCleanup(Page, { props: { onNew: () => {} } });

    expect(queryElements(".o_test_item")).toHaveLength(2);
    expect(queryElements(".o_test_item", "screw")).toHaveLength(1);
    expect(findElement(".o_test_item", "SCREW")).toHaveText("Screw");
    expect(queryElements("div[[invalid")).toHaveLength(0);

    // the value of an input counts as its text (a chosen value), spaces do not matter
    queryOne(".o_test_input").value = "Screw  M6×20";
    expect(queryElements(".o_test_page", "screw m6×20")).toHaveLength(1);
    expect(queryElements(".o_test_page", "screw m8")).toHaveLength(0);

    queryOne(".o_test_page").insertAdjacentHTML(
        "beforeend",
        `<div class="o_dp_presenter"><span class="o_test_item">Ghost</span></div>`
    );
    expect(queryElements(".o_test_item")).toHaveLength(2);
});

test("the selector of a picked element is stable and unique", async () => {
    await mountWithCleanup(Page, { props: { onNew: () => {} } });
    const page = queryOne(".o_test_page");
    page.insertAdjacentHTML(
        "beforeend",
        `<div class="o_form_view">
            <div class="o_field_widget o_readonly_modifier o_field_highlight" name="structure">A</div>
        </div>
        <div class="o_list_view">
            <div class="o_field_widget o_required_modifier" name="structure">B</div>
        </div>`
    );

    // state classes (modifiers, focus...) and utility classes are left out
    const selector = buildSelector(queryOne(".o_form_view .o_field_widget"));
    expect(selector).toBe('.o_form_view .o_field_widget[name="structure"]');
    expect(queryElements(selector)).toHaveLength(1);

    // buttons keep their tag, the selector is unique without ancestors
    expect(buildSelector(queryOne(".o_test_new"))).toBe("button.o_test_new");
});

// ---------------------------------------------------------------------------
// Prompt
// ---------------------------------------------------------------------------

test("the prompt shows the name of the tour in bold and returns the answer", async () => {
    await mountWithCleanup(TourPrompt, {
        props: {
            tour: { id: 3, name: "BoM basics" },
            onAnswer: (accepted, neverAsk) => expect.step(`${accepted} ${neverAsk}`),
        },
    });

    expect(".o_dp_presenter_prompt_question").toHaveText("Would you like to take the web tour BoM basics?");
    expect(".o_dp_presenter_prompt_question b").toHaveText("BoM basics");

    await click(".o_dp_presenter_prompt_yes");
    expect.verifySteps(["true false"]);

    await click(".o_dp_presenter_prompt .form-check-input");
    await animationFrame();
    await click(".o_dp_presenter_prompt_skip");
    expect.verifySteps(["false true"]);
});

// ---------------------------------------------------------------------------
// Player
// ---------------------------------------------------------------------------

test("explanation steps: counter, spotlight, keyboard and finish", async () => {
    await mountPlayer([
        { title: "Welcome", content: "<p>Hello <b>reviewer</b></p>" },
        { title: "The button", selector: ".o_test_new", position: "bottom" },
    ]);

    // a step without element: centered card, no spotlight
    expect(".o_dp_presenter_title").toHaveText("Welcome");
    expect(".o_dp_presenter_content b").toHaveText("reviewer");
    expect(".o_dp_presenter_counter").toHaveText("1 / 2");
    expect(".o_dp_presenter_card_center").toHaveCount(1);
    expect(".o_dp_presenter_hole").toHaveCount(0);
    expect(".o_dp_presenter_primary").toHaveText("Next");

    await click(".o_dp_presenter_primary");
    await runFor(200);
    expect(".o_dp_presenter_title").toHaveText("The button");
    expect(".o_dp_presenter_counter").toHaveText("2 / 2");
    expect(".o_dp_presenter_hole").toHaveCount(1);
    expect(".o_dp_presenter_card_bottom").toHaveCount(1);
    expect(".o_dp_presenter_primary").toHaveText("Finish");

    // back and forth with the keyboard
    await press("ArrowLeft");
    await runFor(200);
    expect(".o_dp_presenter_title").toHaveText("Welcome");
    await press("Enter");
    await runFor(200);
    expect(".o_dp_presenter_title").toHaveText("The button");

    await click(".o_dp_presenter_primary");
    expect.verifySteps(["finish"]);
});

test("a click step waits for the click of the user on the element", async () => {
    await mountPlayer([
        { type: "click", title: "Create", selector: ".o_test_new" },
        { type: "action", action_id: 42 },
        { title: "Created" },
    ]);

    expect(".o_dp_presenter_hint").toHaveText("Click the highlighted element to continue.");
    expect(".o_dp_presenter_hole_clickable").toHaveCount(1);
    // without autoplay only the user clicks: nothing does it for them
    expect(".o_dp_presenter_primary").toHaveCount(0);

    // clicks elsewhere do not continue the tour
    await click(".o_test_input");
    await runFor(500);
    expect(".o_dp_presenter_title").toHaveText("Create");

    await click(".o_test_new");
    expect.verifySteps(["new"]);
    await runFor(500);
    // the action step opens its action behind a waiting card, with the same number
    expect.verifySteps(["action 42"]);
    expect(".o_dp_presenter_waiting").toHaveCount(1);
    expect(".o_dp_presenter_counter").toHaveText("1 / 2");

    await runFor(500);
    expect(".o_dp_presenter_title").toHaveText("Created");
    expect(".o_dp_presenter_counter").toHaveText("2 / 2");
    expect(".o_dp_presenter_cursor").toHaveCount(0);
});

test("a fill step waits for the user to type its text", async () => {
    await mountPlayer([
        { type: "fill", title: "Search", selector: ".o_test_input", value: "Screw" },
        { title: "Found" },
    ]);

    expect(".o_dp_presenter_hint").toHaveText("Type Screw in the highlighted field to continue.");
    expect(".o_dp_presenter_hint b").toHaveText("Screw");
    expect(".o_dp_presenter_hole_clickable").toHaveCount(1);
    expect(".o_test_input").toBeFocused();
    // only the expected text continues: no "Next" around it
    expect(".o_dp_presenter_primary").toHaveCount(0);

    await edit("scr");
    await runFor(1000);
    expect(".o_dp_presenter_title").toHaveText("Search");

    // the text may be part of what the user typed, in any case
    await edit("Long SCREW");
    await runFor(1000);
    expect(".o_dp_presenter_title").toHaveText("Found");
    expect(".o_dp_presenter_cursor").toHaveCount(0);
});

test("in autoplay, the presenter types and clicks with an animated cursor", async () => {
    await mountPlayer(
        [
            { type: "fill", title: "Type", selector: ".o_test_input", value: "M6" },
            { type: "click", title: "Click", selector: ".o_test_new" },
            { type: "action", action_id: 42 },
            { title: "The end" },
        ],
        { autoplay: true }
    );
    expect(".o_dp_presenter_counter").toHaveText("1 / 3");
    expect(".o_dp_presenter_hint").toHaveCount(0);
    expect(".o_dp_presenter_hole_clickable").toHaveCount(0);

    await runFor(1600);
    expect(".o_dp_presenter_cursor").toHaveCount(1);
    // out of the overlay layer, above the autocompletes the cursor clicks
    expect(".o-main-components-container > .o_dp_presenter_cursor").toHaveCount(1);
    expect(".o_dp_presenter .o_dp_presenter_cursor").toHaveCount(0);
    await runFor(2000);
    expect(".o_test_input").toHaveValue("M6");
    expect(".o_dp_presenter_title").toHaveText("Click");

    await runFor(3000);
    // the button was clicked, then the action step opened its action
    expect.verifySteps(["new", "action 42"]);
    expect(".o_dp_presenter_title").toHaveText("The end");
    expect(".o_dp_presenter_counter").toHaveText("3 / 3");
});

test("in autoplay, a field without input yet (a cell of a list) is clicked before typing", async () => {
    await mountPlayer([{ type: "fill", title: "Type", selector: ".o_test_cell", value: "Screw" }, { title: "The end" }], {
        autoplay: true,
    });
    // a cell showing its value, editable once clicked
    queryOne(".o_test_page").insertAdjacentHTML("beforeend", `<div class="o_test_cell">Frame</div>`);
    const cell = queryOne(".o_test_cell");
    cell.addEventListener("click", () => {
        expect.step("cell clicked");
        cell.innerHTML = `<input class="o_test_cell_input" value="Frame"/>`;
    });

    await runFor(5000);
    expect.verifySteps(["cell clicked"]);
    expect(".o_test_cell_input").toHaveValue("Screw");
    expect(".o_dp_presenter_title").toHaveText("The end");
});

test("the spotlight closes when its element is gone, the card stays in place", async () => {
    await mountPlayer([{ title: "The button", selector: ".o_test_new", position: "bottom" }, { title: "After" }]);
    expect(".o_dp_presenter_hole").toHaveCount(1);
    expect(".o_dp_presenter_hole_lost").toHaveCount(0);

    // e.g. a closed dialog: no spotlight on an empty place
    queryOne(".o_test_new").style.display = "none";
    await runFor(100);
    expect(".o_dp_presenter_hole_lost").toHaveCount(1);
    expect(queryOne(".o_dp_presenter_hole").style.width).toBe("0px");
    expect(".o_dp_presenter_card_bottom").toHaveCount(1);

    // e.g. re-rendered: the spotlight opens again
    queryOne(".o_test_new").style.display = "";
    await runFor(100);
    expect(".o_dp_presenter_hole_lost").toHaveCount(0);
});

test("the spotlight closes too when its element no longer shows the text of the step", async () => {
    await mountPlayer([{ title: "The screw", selector: ".o_test_item", text: "Screw" }, { title: "After" }]);
    expect(".o_dp_presenter_hole_lost").toHaveCount(0);

    // the same element, another value in it
    queryOne(".o_test_item:last-child").textContent = "Bolt";
    await runFor(100);
    expect(".o_dp_presenter_hole_lost").toHaveCount(1);
});

test("a step is done only when its result shows the expected value", async () => {
    await mountPlayer([
        { type: "click", title: "Pick", selector: ".o_test_new", done: ".o_test_result", done_text: "Screw" },
        { type: "click", title: "Choose", selector: ".o_test_choice", done: ".o_test_result", done_text: "Screw" },
        { title: "After" },
    ]);
    expect(".o_dp_presenter_title").toHaveText("Pick");

    // another value chosen (keyboard...): not the result of the step
    queryOne(".o_test_page").insertAdjacentHTML(
        "beforeend",
        `<span class="o_test_result"><input value="Frame"/></span>`
    );
    await runFor(1000);
    expect(".o_dp_presenter_title").toHaveText("Pick");

    // the expected value: the step is done, and the next one too (its list will never open)
    queryOne(".o_test_result input").value = "Screw M6";
    await runFor(1000);
    expect(".o_dp_presenter_title").toHaveText("After");
    expect.verifySteps([]);
});

test("the element gone without the result, the tour goes back to the step bringing it", async () => {
    await mountPlayer([
        { type: "fill", title: "Search", selector: ".o_test_input", value: "Screw" },
        { type: "click", title: "Choose", selector: ".o_test_item", text: "Screw", done: ".o_test_input", done_text: "Screw M6" },
        { title: "After" },
    ]);
    await edit("Screw");
    await runFor(1000);
    expect(".o_dp_presenter_title").toHaveText("Choose");

    // the list closed (Escape, another value...): the spotlight closes at once
    queryOne(".o_test_item:last-child").style.display = "none";
    await runFor(500);
    expect(".o_dp_presenter_title").toHaveText("Choose");
    expect(".o_dp_presenter_hole_lost").toHaveCount(1);

    // then the user is taken back to the field, its text ready to be replaced
    await runFor(1500);
    expect(".o_dp_presenter_title").toHaveText("Search");
    expect(".o_dp_presenter_hole_lost").toHaveCount(0);
    expect(".o_test_input").toBeFocused();
    const input = queryOne(".o_test_input");
    expect([input.selectionStart, input.selectionEnd]).toEqual([0, 5]);
});

test("a missing element can be skipped, optional steps are skipped silently", async () => {
    await mountPlayer([
        { title: "Optional", selector: ".o_test_ghost", optional: true },
        { title: "Required", selector: ".o_test_missing" },
        { title: "After" },
    ]);
    expect(".o_dp_presenter_waiting").toHaveCount(1);

    await runFor(10500);
    // the optional step was skipped, the required one is searched for
    expect(".o_dp_presenter_waiting").toHaveCount(1);
    await runFor(10500);
    expect(".o_dp_presenter_title").toHaveText("This step cannot be shown");

    await contains(".o_dp_presenter .card-footer button:contains(Skip)").click();
    await animationFrame();
    expect(".o_dp_presenter_title").toHaveText("After");
});

test("escape stops the tour", async () => {
    await mountPlayer([{ title: "Welcome" }, { title: "Next" }]);
    await press("Escape");
    expect.verifySteps(["stop"]);
});

test("escape in a field of the page is left to the page", async () => {
    await mountPlayer([{ title: "Welcome" }, { title: "Next" }]);
    queryOne(".o_test_input").focus();
    // e.g. closes the dropdown of a many2one, the tour goes on
    await press("Escape");
    expect.verifySteps([]);
    expect(".o_dp_presenter_title").toHaveText("Welcome");

    queryOne(".o_test_input").blur();
    await press("Escape");
    expect.verifySteps(["stop"]);
});

test("an action step that fails shows the step as missing", async () => {
    expect.errors(1);
    await mountPlayer([{ title: "Welcome" }, { type: "action", title: "Open", action_id: 7 }], {
        doAction: async () => {
            throw new Error("No access to the action");
        },
    });
    await click(".o_dp_presenter_primary");
    await animationFrame();
    expect(".o_dp_presenter_title").toHaveText("This step cannot be shown");
    expect.verifyErrors(["No access to the action"]);
});

// ---------------------------------------------------------------------------
// Element picker
// ---------------------------------------------------------------------------

test("the element picker selects an element without activating it", async () => {
    class PickerPage extends Component {
        static template = xml`
            <div class="o_test_page p-5">
                <button class="btn o_test_new" t-on-click="() => this.props.onNew()">New</button>
            </div>
            <ElementPicker selector="'.o_test_missing'" onSave="props.onSave" onCancel="props.onCancel"/>`;
        static components = { ElementPicker };
        static props = ["*"];
    }
    await mountWithCleanup(PickerPage, {
        props: {
            onNew: () => expect.step("new"),
            onSave: (selector) => expect.step(`save ${selector}`),
            onCancel: () => expect.step("cancel"),
        },
    });
    await animationFrame();
    expect(".o_dp_presenter_picker .badge").toHaveText("0 elements");
    expect(".o_dp_presenter_picker .btn-primary:contains(Save)").toHaveAttribute("disabled");

    // navigate mode: the application works as usual
    await click(".o_test_new");
    expect.verifySteps(["new"]);

    // select mode: a click picks the element instead
    await click(".o_dp_presenter_picker_select");
    await click(".o_test_new");
    await animationFrame();
    expect.verifySteps([]);
    expect(".o_dp_presenter_picker_input").toHaveValue("button.o_test_new");
    expect(".o_dp_presenter_picker .badge").toHaveText("1 element");

    await contains(".o_dp_presenter_picker button:contains(Save)").click();
    expect.verifySteps(["save button.o_test_new"]);
});

// ---------------------------------------------------------------------------
// Service: suggestion of a tour at its place
// ---------------------------------------------------------------------------

class Partner extends models.Model {
    _name = "partner";

    name = fields.Char();

    _records = [
        { id: 1, name: "Azure Interior" },
        { id: 2, name: "Deco Addict" },
    ];
    _views = {
        list: `<list><field name="name"/></list>`,
        form: `<form><field name="name"/></form>`,
    };
}

class DpPresenterTour extends models.Model {
    _name = "dp.presenter.tour";

    name = fields.Char();
}

const { ResCompany, ResPartner, ResUsers } = webModels;
defineModels([Partner, DpPresenterTour, ResCompany, ResPartner, ResUsers]);
defineActions([
    {
        id: 1,
        xml_id: "action_partners",
        name: "Partners",
        res_model: "partner",
        views: [
            [false, "list"],
            [false, "form"],
        ],
    },
]);

const SUGGESTED_TOUR = {
    id: 5,
    name: "Partner tour",
    action_id: 1,
    model: "partner",
    view_type: "list",
    selector: false,
};

function suggest(...tours) {
    patchWithCleanup(session, { dp_presenter: { suggested: tours, has_tours: true } });
}

test("a tour is suggested at its place, accepted and played", async () => {
    suggest(SUGGESTED_TOUR);
    onRpc("dp.presenter.tour", "presenter_answer", ({ args }) => {
        expect.step(`answer ${JSON.stringify(args)}`);
        return true;
    });
    onRpc("dp.presenter.tour", "get_tour_data", () => ({
        id: 5,
        name: "Partner tour",
        finish_message: "<p>Bravo</p>",
        start_action_id: false,
        trigger_action_id: 1,
        steps: [makeStep({ id: 1, title: "Partners", selector: ".o_list_view" })],
    }));
    onRpc("dp.presenter.tour", "presenter_done", () => {
        expect.step("done");
        return true;
    });
    await mountWebClient();
    await getService("action").doAction(1);
    await animationFrame();
    expect(".o_dp_presenter_prompt").toHaveCount(0); // not at once

    await runFor(PROMPT_DELAY + 200);
    expect(".o_dp_presenter_prompt").toHaveCount(1);
    expect(".o_dp_presenter_prompt_question b").toHaveText("Partner tour");

    await click(".o_dp_presenter_prompt_yes");
    await runFor(500);
    expect(".o_dp_presenter_prompt").toHaveCount(0);
    expect.verifySteps(["answer [[5],true,false]"]);
    expect(".o_dp_presenter_title").toHaveText("Partners");
    expect(".o_dp_presenter_hole").toHaveCount(1);

    await click(".o_dp_presenter_primary");
    await animationFrame();
    expect(".o_dp_presenter").toHaveCount(0);
    expect.verifySteps(["done"]);
});

test("a tour is not suggested elsewhere, nor again once the user left without answering", async () => {
    suggest(SUGGESTED_TOUR, { ...SUGGESTED_TOUR, id: 6, name: "Form tour", view_type: "form", action_id: false });
    await mountWebClient();
    await getService("action").doAction(1);
    await runFor(PROMPT_DELAY + 200);
    expect(".o_dp_presenter_prompt_question b").toHaveText("Partner tour");

    // open a record: the list tour is dismissed, the form tour is suggested
    await click(".o_data_row:first-child .o_data_cell");
    await runFor(PROMPT_DELAY + 200);
    expect(".o_dp_presenter_prompt").toHaveCount(1);
    expect(".o_dp_presenter_prompt_question b").toHaveText("Form tour");

    // back to the list: no suggestion during the rest of the session
    await contains(".o_back_button").click();
    await runFor(PROMPT_DELAY * 2);
    expect(".o_list_view").toHaveCount(1);
    expect(".o_dp_presenter_prompt").toHaveCount(0);
});

test("a tour started twice in a row is played once", async () => {
    onRpc("dp.presenter.tour", "get_tour_data", () => {
        expect.step("get_tour_data");
        return {
            id: 5,
            name: "Partner tour",
            finish_message: false,
            start_action_id: false,
            trigger_action_id: false,
            steps: [makeStep({ id: 1, title: "Partners" })],
        };
    });
    await mountWebClient();
    const presenter = getService("dp_presenter");
    // e.g. a double click in the list of the tours
    await Promise.all([presenter.startTour(5), presenter.startTour(5)]);
    await animationFrame();
    expect.verifySteps(["get_tour_data"]);
    expect(".o_dp_presenter_card").toHaveCount(1);
});

test("suggestions are not shown when there is none for the user", async () => {
    patchWithCleanup(session, { dp_presenter: undefined });
    await mountWebClient();
    await getService("action").doAction(1);
    await runFor(PROMPT_DELAY * 2);
    expect(".o_dp_presenter_prompt").toHaveCount(0);
    expect(getService("dp_presenter").hasTours).toBe(false);
});
