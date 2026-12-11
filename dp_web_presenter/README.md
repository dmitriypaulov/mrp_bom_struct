# Web: Presenter (`dp_web_presenter`)

Guided tours for the Odoo web client, configured from the user interface.

A tour highlights the elements of a page one after the other: the page is
dimmed around the element, a card next to it explains what it is for. The
user makes the clicks and types the texts of the tour; in autoplay the
presenter does it with an animated cursor, so a tour can also run by itself
from start to end. Tours are suggested to the users when they reach the right
page, in a small card that never blocks the work.

| | |
|---|---|
| Odoo version | 19.0 (Community and Enterprise) |
| Depends on | `web`, `base_setup` |
| Core changes | none: own models, an `ir.http` extension, web client service and components |
| Languages | English, Ukrainian (`i18n/uk.po`) |
| License | LGPL-3 |

![Suggestion of a tour](docs/images/tour_prompt.jpg)

The module knows nothing about the applications it presents. Tours are data:
they are created in the user interface or shipped by other modules, see
[`zdc_mrp_bom_struct_tour`](../zdc_mrp_bom_struct_tour) for an example (and
its animated demo).

## Contents

1. [For the users](#for-the-users)
2. [When a tour is suggested](#when-a-tour-is-suggested)
3. [Creating a tour](#creating-a-tour)
4. [Shipping a tour in a module](#shipping-a-tour-in-a-module)
5. [Security](#security)
6. [Technical overview](#technical-overview)
7. [Tests](#tests)
8. [Module layout](#module-layout)

## For the users

**Suggestion.** On the page of a tour, a card in the bottom right corner asks
"Would you like to take the web tour **Name**?":

* **Yes** starts the tour.
* **Skip** postpones it: it is suggested again after the interval of the tour
  (30 days by default).
* **Don't ask again** (with Yes or Skip) stops the suggestions of this tour for
  this user. The tour stays available from the user menu.
* Without an answer the card closes when the user leaves the page, and the
  tour is not suggested again during the browser session.

**The tour.** A progress bar and a counter show where the user is.

* **Next** (or `→` / `Enter`) continues, `←` goes back to the previous
  explanation, `Esc` or the cross stops the tour. In a field of the page,
  `Esc` is left to the page (it closes a dropdown, discards the edited
  line...). Stopping half way counts as "Skip": the tour comes back after the
  interval.
* A step that waits for a click lets the click through the spotlight only,
  which glows softly; the tour continues once the user clicked the element.
* A step that waits for a text shows it in bold; the tour continues once the
  user typed it in the field. These steps have no **Next**: only the expected
  click or text continues.
* A step whose result is already on the page is done, however the user got
  there (a value chosen with the keyboard, a form saved with a shortcut, a
  dialog closed with `Esc`): the tour goes on. The result is checked exactly,
  so another value chosen by the user is never taken for it.
* When the highlighted element disappears or changes (a closed dialog,
  another value in a field), the spotlight closes at once: it never points at
  an empty place. If the user went another way (closed the list, chose
  another value), the tour goes back after a moment to the step bringing the
  element back, for example the field where to type the text again.
* **Autoplay** plays the tour by itself. Explanations stay on screen for a
  reading time computed from their length (a thin bar shows it), the
  presenter clicks and types with an animated cursor. Without autoplay the
  presenter never acts on the page: only the user does.
* If the element of a step is not on the page (the page differs from what the
  tour expects), or the action of an "Open an Action" step fails (for example
  without access to it), the card says so and offers **Try Again** and **Skip**.
* Clicks on the card or on the dimmed area never reach the page: dropdowns and
  autocompletes stay open, an edited list row is not discarded.
* A rainbow and the final message of the tour celebrate the end.

**Guided Tours.** The user menu lists the tours available to the user, with
their status ("Completed on ...", "Not taken yet") and a button to start or
take them again. "Suggest it again" undoes "Don't ask again".

![Guided Tours dialog](docs/images/tours_dialog.jpg)

## When a tour is suggested

Every condition must hold:

* the user is an internal user, and the tour is active and has steps;
* the tour is available to the user (no groups, or one of the groups of the
  user);
* **Hide Recommended Tours** is off (Settings > General Settings > Guided
  Tours);
* the user did not tick "Don't ask again" for this tour;
* the tour was never completed, or completed more than *interval* days ago;
* the tour was not declined or abandoned less than *interval* days ago;
* the current page matches the place of the tour: the action, the model and
  the view type set on the tour (each one optional), and the "Required
  Element" when one is set;
* no other tour or suggestion is on screen, no dialog is open, and the screen
  is not a phone-sized one.

The suggestion appears 1.2 seconds after the page is displayed, so the user
sees the page first.

## Creating a tour

Settings > General Settings > Guided Tours > **Manage Tours** (also in
Settings > Technical > User Interface > Guided Tours, in debug mode).

![Configuration of a tour](docs/images/tour_form.jpg)

* **Suggest the Tour**: the place of the tour (action, model, view type,
  required element) and the number of days before it is suggested again.
* **Start**: an optional action run when the tour starts (for example a
  server action that prepares training data and opens it), and the groups of
  users who can take the tour.
* **Steps**, in order:

| Type | What happens |
|---|---|
| Explain | the card explains the element (or the page when no element is set); the user continues with Next |
| Click the Element | the user clicks the element to continue; in autoplay, the presenter moves the cursor to it and clicks there |
| Type a Text | the user types the text in the input to continue; in autoplay, the presenter types it, one character after the other (an element without input yet, such as the line of a list, is clicked first to edit it) |
| Open an Action | a window, client or server action is opened; not counted as a step for the user |

  A step can be limited to the elements **containing a text** (the text of
  the element or the value of its inputs), given a preferred **card
  position**, and marked **optional** (skipped silently when its element is
  not displayed).

  **Done When Displayed** and **Done When Containing** describe the result of
  a Click or Type step (the other steps ignore them): an element, and the
  exact value it must show. For
  example `.o_field_widget[name="product_id"]:has(.o_external_button)`
  containing `М6×20`: the field shows a chosen product (the button opening
  it is there once a value is chosen, not while a text is typed), and it is
  this one. In the lines of a list, the cell also keeps the saved value in
  its tooltip: the BoM tour waits for
  `td[name="product_id"][data-tooltip$="Гвинт М6×20"]`, whether the line is
  edited or not (`$=`, "ends with": the tooltip may start with the internal
  reference of the product, while a longer name such as "Гвинт М6×200" does
  not match).
  When the result is displayed, the step is done, whether the user did it
  with the keyboard, before the step, or as asked.

  ![A step with its expected result](docs/images/step_form.jpg)
* **Final Message**: shown with the rainbow at the end.

**Preview** plays the tour without recording anything for the current user.
**Suggest Again to Everyone** forgets the answers of all the users. The
"Completed By" button lists who took the tour and when.

### Picking the elements

The crosshair button of a step opens its page with the **element picker**.
In *Navigate* mode the application works as usual, so the right page, tab or
dropdown can be reached. In *Select* mode the element under the pointer is
highlighted with its selector, and a click picks it instead of activating it.
Every element matching the selector is outlined, and a badge tells how many
match. **Save** stores the selector and comes back to the tour.

![Element picker](docs/images/element_picker.jpg)

The generated selectors use the classes of Odoo (`o_*`), the tags of
interactive elements and stable attributes (`name`, `data-name`,
`data-menu-xmlid`, `data-hotkey`...), never generated ids, state classes
(`o_readonly_modifier`, focus, selection...) or texts. They work in every
language. Ancestors are added until the selector matches a single element.

## Shipping a tour in a module

A tour is a `dp.presenter.tour` record with its `dp.presenter.step` records,
usually in the demo data of the module that needs it:

```xml
<record id="tour_contacts" model="dp.presenter.tour">
    <field name="name">Contacts</field>
    <field name="trigger_action_id" ref="contacts.action_contacts"/>
    <field name="trigger_view_type">kanban</field>
    <field name="finish_message" type="html"><p><b>Well done!</b></p></field>
</record>
<record id="tour_contacts_step_new" model="dp.presenter.step">
    <field name="tour_id" ref="tour_contacts"/>
    <field name="sequence">10</field>
    <field name="step_type">click</field>
    <field name="name">Create a contact</field>
    <field name="selector">.o_control_panel_main_buttons .o-kanban-button-new</field>
    <field name="content" type="html"><p>Let's create a contact.</p></field>
</record>
```

* The name, the description, the titles, the contents and the final message
  are translatable: their translations go in the `.po` files of the module.
* Prefer language-independent selectors (classes and `name` attributes), and
  "Containing Text" only for data that is the same in every language.
* A server action as **Start Action** can reset training data at each start,
  so the tour always plays on the same records and never on real ones. The
  changes left unsaved on the page are saved before it runs, as when the user
  leaves the page, so a form still open on those records does not get in the
  way.
* Like all demo data, the records are created at the installation and not
  updated afterwards.

## Security

| | Internal users | Administrators (Settings) |
|---|---|---|
| Tours and steps | read the tours of their groups (or without groups) | full access |
| Answers (`dp.presenter.tour.user`) | read their own; written through the methods of the tour only | full access |
| Settings, configuration menus | no | yes |

The answers of the users are written by the methods called by the web client
(`presenter_answer`, `presenter_done`, `presenter_abandon`,
`presenter_suggest_again`), which check that the user can read the tour.

## Technical overview

**Models**

* `dp.presenter.tour`: the tour, its place (`trigger_*`), `suggest_interval`,
  `start_action_id`, `group_ids`, `finish_message`.
* `dp.presenter.step`: `step_type`, `selector`, `text_filter`,
  `done_selector`, `done_text`, `position`, `value`, `action_id`, `optional`,
  translatable `name` and `content`.
  Constraints check that each type has what it needs.
* `dp.presenter.tour.user`: one record per user and tour: `done_date`,
  `done_count`, `postponed_until`, `never_ask`.
* `res.config.settings.dp_presenter_hide_suggestions`: system parameter
  `dp_web_presenter.hide_suggestions`.

**Server to client.** `ir.http.session_info()` adds
`session.dp_presenter = {suggested, has_tours}`: the tours due for the user
with their place, computed once per page load. No request is made while the
user navigates.

**Web client** (`static/src`)

* `core/presenter_service.js`, service `dp_presenter`: listens to
  `ACTION_MANAGER:UI-UPDATED`, compares the current controller (action id,
  model, view type) with the places of the suggested tours, shows the
  suggestion, starts tours (`startTour`), the element picker (`startPicker`)
  and the Guided Tours dialog. Client actions `dp_presenter.play` (Preview)
  and `dp_presenter.pick` (crosshair), user menu item `dp_presenter_tours`.
* `player/tour_player.js`, `TourPlayer`: on every animation frame the
  spotlight follows its element (scrolling, resizing, re-rendering), checks
  that it still matches the selector and the text, finds it again when the
  web client replaces it and closes when it is gone; the same loop notices
  the result of the step (`done_selector`) and, when the element stays gone,
  goes back to the last step of the user whose element is displayed. The card
  picks the side where it fits; clicks outside the spotlight are blocked with
  an even-odd `clip-path`. The autoplay cursor is rendered out of the overlay
  layer (a portal into the main components container), so it stays visible
  above the autocompletes and popovers it clicks.
* `prompt/`, `tours_dialog/`, `picker/`: the suggestion card, the dialog and
  the element picker.
* `core/dom_utils.js`: finding and waiting for elements, simulating clicks
  (pointer, mouse and click events, sent to the innermost element at the
  point of the cursor, as a real click) and typing (native value setter and
  `input` events, so the Owl components and autocompletes react), and the
  selector builder of the picker.

## Tests

### Server tests

| File | Tests | Covers |
|---|---|---|
| `tests/test_presenter_rules.py` | 18 | suggestion rules: first time, interval after completion and per tour, Skip, abandon, Don't ask again, per user and per tour answers, counters, hidden suggestions, tours without place or steps, place values, tour data, "done" condition of the Click and Type steps only, step constraints, Preview and picker actions, Suggest Again to Everyone, step count |
| `tests/test_presenter_security.py` | 3 | read-only tours for users, own answers only, tours of other groups |

```bash
docker compose run --rm odoo odoo -d presenter_test -i dp_web_presenter \
    --test-tags /dp_web_presenter --stop-after-init
```

In Git Bash on Windows, prefix the command with `MSYS_NO_PATHCONV=1`.

### Web client tests

[static/tests/presenter.test.js](static/tests/presenter.test.js) contains 21
Hoot tests: element search (texts and input values) and selector builder,
suggestion card, player (explanations, keyboard, clicks and texts of the user,
autoplay with the animated cursor, a list cell clicked before typing in it,
action steps and a failing one, spotlight of a vanished or changed element,
results checked with their exact value, going back when the user went
another way, missing and optional elements, Esc, Esc in a field of the page),
element picker, and the service in a mocked web client (suggestion at the
right place only, accepted tour played to the end, no repetition after
leaving the page, a tour started twice in a row played once).

* In the browser, while the server is running:
  <http://localhost:8069/web/tests?id=c096694a&preset=desktop>
  (`c096694a` is the id of the `@dp_web_presenter` suite).
* `tests/test_js.py` runs the same suite in a headless Chrome. It needs
  Chrome and the `websocket-client` Python package, which the official
  `odoo:19.0` image does not include: there the test is reported as skipped.

## Module layout

```
dp_web_presenter/
├── __manifest__.py
├── models/
│   ├── presenter_tour.py            # tours, suggestion rules, RPC of the web client
│   ├── presenter_step.py            # steps, constraints, element picker action
│   ├── presenter_tour_user.py       # answers of the users
│   ├── ir_http.py                   # session_info: tours to suggest
│   └── res_config_settings.py       # "Hide Recommended Tours"
├── security/                        # access rights and record rules
├── views/                           # tours, steps, answers, settings
├── static/
│   ├── src/
│   │   ├── core/                    # service, client actions, DOM helpers
│   │   ├── player/                  # spotlight and step card
│   │   ├── prompt/                  # suggestion card
│   │   ├── tours_dialog/            # "Guided Tours" dialog
│   │   ├── picker/                  # element picker
│   │   └── scss/
│   └── tests/                       # Hoot tests
├── tests/                           # Python tests, Hoot runner (test_js.py)
├── i18n/                            # .pot template, Ukrainian translation
└── docs/images/
```
