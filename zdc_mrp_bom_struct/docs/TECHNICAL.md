# Technical documentation

For developers maintaining or extending `zdc_mrp_bom_struct`. The functional
description is in the [README](../README.md).

## 1. Overview

```
mrp.structure.product  ──(M2M mrp_structure_product_element_rel)──  mrp.structure.element
        ▲                                                             ▲   │ parent_id / child_ids
        │ structure_product_id                           structure_id │   └──(tree, _parent_store)
        │                                                             │
     mrp.bom  ──── bom_line_ids ────────────────────────────────▶ mrp.bom.line
        │                                                             │ bom_line_id
        │ bom_id                                                      ▼
  mrp.production ──── move_raw_ids ─────────────────────────────▶ stock.move.structure_id
```

Each rule lives at the level where it has to apply:

| Level | Responsibility |
|---|---|
| Views (XML) | visibility of the fields and of the column, `required`, domain of the selection |
| `@api.onchange` | clearing dependent values in the form, notification |
| `create` / `write` | enabling "Structure" when a product group is set (imports, RPC) |
| `@api.constrains` | data consistency whatever the source (form, import, RPC) |
| `@api.ondelete` | readable error when a used value is deleted |
| Database | `ondelete='restrict'`, unique indexes |
| OWL | confirmation dialog, highlighting, banner, suggestions, completion bar |

## 2. Models and fields

### 2.1. `mrp.structure.product` (Product Group)

File: `models/mrp_structure_product.py`. Order: `sequence, name, id`.

| Field | Type | Description |
|---|---|---|
| `name` | Char, required | Name |
| `sequence` | Integer | Order in the list (drag and drop) |
| `active` | Boolean | Archiving |
| `color` | Integer | Tag color |
| `company_id` | Many2one `res.company` | Company; empty means shared by all companies |
| `note` | Text | Description |
| `element_ids` | Many2many `mrp.structure.element` | Structure elements; table `mrp_structure_product_element_rel` (`product_id`, `element_id`) |
| `element_count` | Integer, computed | Number of elements |
| `bom_ids` / `bom_count` | One2many / Integer | BoMs using the group |

Unique index `_name_company_uniq`: `(lower(name), COALESCE(company_id, 0))`.

Methods:

* `_get_structure_elements()`: **single source of truth** for the elements that
  can be selected in the BoMs of the group: `element_ids` and all their
  descendants (`child_of`). It follows the `active_test` of the context: by
  default archived elements are excluded (selection in the form); with
  `active_test=False` they are included (check of existing lines).
* `_check_used_elements_membership()` (`@api.constrains('element_ids')`):
  re-checks the lines of the BoMs of the group, so an element cannot be
  removed while it is used.
* `_unlink_except_used()` (`@api.ondelete`): refuses the deletion when a BoM,
  archived or not, uses the group.
* `action_open_boms()`: "BoMs" smart button.

### 2.2. `mrp.structure.element` (Structure Element)

File: `models/mrp_structure_element.py`. `_parent_store = True`,
`_rec_name = 'complete_name'`, order `complete_name, id`.

| Field | Type | Description |
|---|---|---|
| `name` | Char, required | Name |
| `complete_name` | Char, computed, stored, recursive | "Parent / Child", used as display name |
| `active`, `color`, `company_id` | | same as on the product group |
| `parent_id` | Many2one (self), `restrict` | Parent element |
| `parent_path` | Char, indexed | Technical field of `_parent_store` |
| `child_ids` | One2many | Sub-elements |
| `product_ids` | Many2many `mrp.structure.product` | Same relation table as `element_ids` |
| `bom_line_ids` / `bom_count` | One2many / Integer | Usage in BoMs |

Unique index `_name_level_company_uniq`:
`(lower(name), COALESCE(parent_id, 0), COALESCE(company_id, 0))`; the same name
is only allowed on different levels or in different companies.

Methods:

* `_get_used_bom_ids()`: `{element_id: {bom_id, ...}}` from a single
  `_read_group` (`array_agg`), archived BoMs included; used by the counter and
  the smart button.
* `_check_parent_id()`: no cycles (`_has_cycle`).
* `_check_used_elements_membership()` (`@api.constrains('product_ids', 'parent_id')`):
  checks every line using the element or one of its descendants (`child_of`,
  archived ones included).
* `_unlink_except_used()` (`@api.ondelete`): refuses to delete an element with
  sub-elements, or one used by a BoM line or a manufacturing order component.

### 2.3. `mrp.bom` (inherited)

File: `models/mrp_bom.py`.

| Field | Type | Description |
|---|---|---|
| `use_structure` | Boolean, tracked | "Structure" |
| `structure_product_id` | Many2one, `restrict`, tracked | "Product Group" |
| `structure_available` | Boolean, computed | Whether the structure can be used for the product of the BoM ("Structure for Selected Products Only" setting); depends on the user's groups |
| `structure_confirm_reset` | Boolean, computed | Whether the confirmation dialog is enabled (read by the web client) |
| `structure_allowed_element_ids` | Many2many, computed | Domain of the "Structure" column, from `_get_structure_elements()` |
| `structure_filled_count` | Integer, computed | Lines with a structure (count shown in the dialog) |
| `structure_missing_count` | Integer, computed | Lines with a component and no structure |
| `structure_progress` | Float, computed | Completion in % |
| `structure_issues` | Json, computed | Banner data: `[{line, key, product_id, component, message, suggestion}]`; `suggestion` is `{id, name, color}` or `false` |
| `structure_breakdown` | Json, computed | Completion bar data: `{total, segments: [{id, name, color, count, lines, keys}], missing: {count, lines, keys}}`, segments in the order of the catalog; `false` without structure |

The technical fields are not exportable. The statistics are computed from the
current, unsaved, values of the form, so the banner and the completion bar
update immediately, and the line numbers follow the order of the components
tab (`_get_numbered_component_lines()`: lines sorted by `sequence`, empty
lines count, lines without a component are skipped). Each line also gets a
key (`_get_line_key()`): the id of a saved line or, during an onchange, the
id of its origin or the virtual id the web client gave to a new line
(`NewId.ref`). The widgets find the line with this key, not with its
position, so the page and the sorting of the list do not matter.

Onchanges:

| Method | Trigger | Action |
|---|---|---|
| `_onchange_structure_product_id` | `structure_product_id` | enables `use_structure`, clears the lines |
| `_onchange_use_structure` | `use_structure` | when unchecked, clears the product group and the lines |
| `_onchange_type_structure` | `type` | other than "Manufacture this product": same as unchecking |
| `_onchange_product_tmpl_id_structure` | `product_tmpl_id` | product without "Use Structure in BoM" (when the setting is on): same as unchecking |

All of them go through `_clear_line_structures(confirmed=None)`, which returns
the standard warning with `type: 'notification'` only when at least one value
was actually cleared, and nothing at all when the web client already asked for
a confirmation: by default in dialog mode
(`_is_structure_reset_confirmed_by_dialog()`). The product field has no
dialog, so its onchange passes `confirmed=False` and always notifies.

Suggestions:

* `_get_structure_suggestions(products)` returns
  `{product id: mrp.structure.element}`. Candidates are the BoM lines of the
  given components, in other BoMs (`bom_id != self._origin.id`), whose element
  is in `structure_product_id._get_structure_elements()`, so archived
  elements and elements of other groups are never proposed. One
  `_read_group` by `product_id, structure_id` with `__count` and
  `write_date:max`; the rank is `(count, last write, -element id)`.
* It is used by `_compute_structure_issues()` (banner), by the line onchange
  (2.4) and by `_update_order_line_info()`, the hook of the product catalog:
  for `child_field == 'bom_line_ids'`, the lines created by the catalog and
  still without structure get the suggestion. Changing the quantity of an
  existing line does not touch its structure.

Constraints and CRUD:

* `_check_structure()` (`@api.constrains('use_structure', 'structure_product_id', 'type')`):
  no product group without "Structure", "Structure" only on BoMs of type
  `normal`, product group required; then the lines are re-checked, since the
  product group may have changed.
* `_check_structure_restriction()`: the products restriction
  (`structure_available`, `_is_structure_available_for(product_tmpl)`) is
  checked when a BoM starts using the structure: `create()`, and `write()` for
  the BoMs whose "Structure" is enabled or whose product changes, so imports
  and RPC calls are checked too. A BoM already using the structure when the
  restriction was enabled (or when the option was removed from its product)
  keeps it: it can be edited and re-imported. `copy_data()` treats a copy as
  a new BoM: when its product cannot use the structure, the copy has neither
  "Structure", product group nor line elements.
* In the form, the "Structure" switch stays editable on a BoM that uses the
  structure while it is not available, so it can be turned off. Both header
  fields have `force_save="1"`: the values cleared by the onchanges (switch
  turned off, product changed) are saved although the fields are then
  read-only, which the web client would otherwise not send.
* `create()` / `write()` call `_autoset_use_structure()`: a product group set
  without an explicit `use_structure` enables "Structure" (imports, API).
* `_action_open_structure_boms()`: action shared by the smart buttons of the catalog.

### 2.4. `mrp.bom.line` (inherited)

| Field | Type | Description |
|---|---|---|
| `structure_id` | Many2one `mrp.structure.element`, `restrict`, `check_company` | "Structure" |
| `structure_color` | related | Tag color in the list |

`_check_structure_id()` (`@api.constrains('structure_id', 'bom_id')`) groups the
lines by product group of their BoM and checks that the element is in
`product.with_context(active_test=False)._get_structure_elements()`. Empty
values are allowed, archived ones are allowed on existing lines.

`_onchange_product_id_structure()` (`@api.onchange('product_id')`) sets
`structure_id` to the suggestion for the new component
(`bom_id._get_structure_suggestions()`) when there is one, and keeps the
current value otherwise, so a value proposed for a component picked by
mistake is replaced when the component is corrected. In Odoo 19 the onchange
of a One2many line receives the values of the parent form, so `self.bom_id`
holds the current, unsaved, product group.

`write()`: when `structure_id` changes, the components of the draft
manufacturing orders made from the line get it too
(`stock.move._refresh_structure_of_draft_orders()`, see 2.5).

### 2.5. Manufacturing

* `stock.move.structure_id`: stored compute depending on `bom_line_id` only,
  so later changes of the BoM do not rewrite the history of the confirmed
  orders. The components of the draft orders are recomputed
  (`env.add_to_compute()`) when the structure of their BoM line changes. The
  column is created by `hooks.pre_init_hook` to avoid recomputing every stock
  move at installation.
* `mrp.production.structure_enabled`: related to `bom_id.use_structure`
  (visibility of the column in the components).
* `mrp.production._get_structure_missing_lines()`: lines of the BoM without
  structure, except the ones skipped for the produced variant
  (`mrp.bom.line._skip_bom_line(product, never_attribute_values)`).
* `mrp.production.action_confirm()` calls `_check_bom_structure_complete()`,
  which raises a `UserError` listing the BoMs and their number of lines
  without structure, then removes the activities of 2.5.1 from the confirmed
  orders (`activity_unlink()`).

#### 2.5.1. Automatic confirmations

An error would stop a whole procurement or the scheduler, so the automatic
confirmations keep the incomplete orders in draft instead
(`mrp.production._defer_incomplete_structure()`, which returns the orders
that can be confirmed):

* procurements (make to order, ...): `stock.rule._should_auto_confirm_procurement_mo()`,
  the standard hook of `_run_manufacture()`, returns `False` for them;
* reordering rules: `stock.warehouse.orderpoint._post_process_scheduler()`
  confirms their draft orders; the override sets the context key
  `zdc_structure_defer_incomplete`, read by `action_confirm()`.

Each order left in draft gets one activity of type *Incomplete BoM Structure*
(`data/mail_activity_type_data.xml`, `mail_activity_type_structure_incomplete`)
for its responsible, or the responsible of the product; a later run of the
scheduler does not add another one (`activity_search()`).

### 2.6. BoM Overview report

`report/mrp_report_bom_structure.py` inherits `report.mrp.report_bom_structure`:

* `_get_component_data()` and `_get_bom_data()` add `structure_parts`
  (`[{key, id, name, color, missing, cost}]`) and `structure_missing` to every
  line (`_get_structure_values()`). The report merges the lines of the same
  component and unit into one row (`_merge_components()`): the override adds
  up the parts by element, so the row shows one tag per element and keeps
  the cost of each;
* for the top-level BoM, `_set_structure_column()` recursively flags every row
  (components, operations, by-products) with `show_structure`, so the columns
  of the table stay aligned;
* for a top-level BoM with structure, `_get_structure_costs(data)` adds
  `data['structure_costs'] = {total, rows: [{key, kind, name, color, cost, share, percent}]}`:
  one row per element (`kind = 'element'`, sorted by decreasing cost), then
  `operations` (`operations_cost`) and `missing` (components without
  structure). Costs come from the parts of the top-level components (a
  sub-assembly counts as a whole, under the structure of its own line) and
  are multiplied by `cost_share` like the cost of the product. They are
  rounded with the currency of the report (`data['currency']`, the company
  of the BoM). `False` when the total is zero;
* the template `static/src/xml/bom_overview.xml` extends the OWL components
  `mrp.BomOverviewTable` (column header, "Cost by Structure" card next to
  the title), `mrp.BomOverviewLine` and `mrp.BomOverviewSpecialLine`.

### 2.7. Product and settings

* `product.template.use_bom_structure`: "Use Structure in BoM".
* `res.config.settings`:
  * `group_bom_structure_editor`: `implied_group` with `group='mrp.group_mrp_manager'`,
    adds or removes the editor group from the manufacturing managers;
  * `group_bom_structure_by_product`: feature group of "Structure for Selected Products Only";
  * `bom_structure_confirm_reset`: system parameter
    `zdc_mrp_bom_struct.confirm_structure_reset` (confirmation dialog).

## 3. Security

| Object | Purpose |
|---|---|
| `group_bom_structure_editor` | Full access to the catalog. Always implied by `base.group_system`, and by `mrp.group_mrp_manager` by default (`noupdate` block; the setting can remove it) |
| `group_bom_structure_by_product` | Feature flag of "Structure for Selected Products Only" |
| `ir.model.access.csv` | read for `mrp.group_mrp_user` and `stock.group_stock_user` (components of manufacturing orders), full access for the editor group |
| `ir.rule` (both models) | `[('company_id', 'in', company_ids + [False])]` |

Usage counters and deletion checks run with `sudo()`: a user may not see the
BoMs of another company, but must not be able to delete a value used there.

## 4. Web client

All files are in `static/src` and loaded in `web.assets_backend`.

| Widget | File | Purpose |
|---|---|---|
| `zdc_structure_toggle` | `js/structure_confirm_fields.js` | "Structure" switch with the optional dialog |
| `zdc_structure_radio` | same | BoM type with the optional dialog |
| `zdc_structure_many2one` | same | "Product Group" with the optional dialog |
| `zdc_structure_line_many2one` | `js/structure_line_fields.js` | "Structure" column: colored tag, "Not set" badge, highlighting |
| `zdc_structure_issues` | same | Banner (Json field): collapsible above two entries, entries blink their line, suggestion chips, "Fill in automatically" |
| `zdc_structure_bar` | `js/structure_bar_field.js` | Completion bar (Json field `structure_breakdown`), form and list |

`js/structure_utils.js` holds the helpers shared by the widgets:
`flashBomLines(el, record, keys, {variant, showPage})` finds the lines by key
(`getLineKey()`: `resId` or `_virtualId`, the ids of `StaticList.currentIds`),
opens the page of the first one when needed (as the pager of the list:
`StaticList.leaveEditMode()`, which validates the edited row or abandons a
new empty one, then `StaticList.load({offset, limit})`),
waits for its rows (`.o_data_row[data-id]`, the datapoint id) and restarts a
CSS animation on them; `applyStructureSuggestions(record, issues)` applies
the suggestions to the lines.

Confirmation dialog:

* the hook `useStructureResetConfirmation()` opens a `ConfirmationDialog` only
  when the change of the field clears the structure (`changeClearsStructure()`)
  and at least one line has a structure (`countStructuredLines()`; the server
  counter `structure_filled_count` also covers lines not loaded yet);
* "Cancel" does not touch the record: it increments `resetState.revision`.
  The templates of the widgets use it as `t-key`, so the input is re-mounted
  with the previous value (switch, radio button or autocomplete text);
* in dialog mode the server does not send the notification (see 2.3).

The highlighting is pure CSS (`scss/bom_structure.scss`): a row containing
`.o_zdc_structure_missing` gets a red background on all its cells and red
icons through `:has()`, while the row is displayed and while it is edited.
List `decoration-*` attributes only color the text, hence the custom class.
Note that Odoo 19 compiles Bootstrap without the `bs-` prefix: use `--danger` /
`--danger-rgb`, not `--bs-danger`.

Banner: with more than two entries (`COLLAPSE_THRESHOLD`) only the first one is
rendered in the header row, next to an "N more" / "Show less" button; the other
entries sit in a container whose height is animated with
`grid-template-rows: 0fr → 1fr`, and each entry fades in after a delay given by
the component (`--zdc-reveal-delay`). The folded part is `inert` while closed,
so its links are not reachable with the keyboard. The open state is reset when
the list gets short again. Animations are disabled with
`prefers-reduced-motion`.

Applying suggestions: all lines are updated with one
`StaticList.applyCommands([[UPDATE, key, values], ...])`, so the form sends a
single onchange whatever the number of lines. The lines of the pages not
loaded yet are updated too: the list keeps their commands until the page is
loaded. A suggestion is skipped if the line was removed or, when it is
displayed, got a structure or another component in the meantime. The filled
lines of the displayed page blink; the page does not change. The related `structure_color` is not
recomputed by the onchange of the parent, so it is sent in the same command,
otherwise the new tag would stay grey until the record is saved.

Completion bar: each segment is a flex item with `flex-grow` equal to its
number of lines, so the widths animate with a CSS transition when a value
changes. The colors reuse the tag palette of Odoo (`$o-colors`, same
lightening as `.o_tag_color_N`); the percentage is rounded down, so 100% is
only displayed when the structure is complete. In the form, clicking a
segment makes its lines blink; in the list the click opens the BoM as usual.

## 5. Translations

* Source strings are in English; the Ukrainian translation is `i18n/uk.po`.
* Regenerate the template after changing strings:

  ```bash
  odoo i18n export -d <db> -o zdc_mrp_bom_struct/i18n/zdc_mrp_bom_struct.pot zdc_mrp_bom_struct
  ```

  then merge the new strings into `uk.po` (`msgmerge`, Poedit, ...).
* The names in the demo data are already Ukrainian and are not translated.

## 6. Extending the module

**Other rules for the available elements.** Override
`mrp.structure.product._get_structure_elements()`; it is used by the domain of
the form, the line check, the import and the catalog checks.

**Other suggestion rules** (for example per product category, or ignoring
old BoMs): override `mrp.bom._get_structure_suggestions()`; the banner, the
line onchange and the catalog use it.

**More levels.** Nothing to change, the tree depth is not limited. See
"Deeper structure levels" in the README.

**Structure on another document** (a report, stock moves, ...): add a related
or computed field on `structure_id` like `stock.move` does, and use the
`zdc_structure_line_many2one` widget in the view with the `color_field` and
`highlight_missing` options.

**Additional BoM checks.** Extend `mrp.bom._check_structure()` or
`mrp.bom.line._check_structure_id()` with `super()`.

**Another BoM type allowed to use the structure.** The `type != 'normal'`
condition appears in the view (`invisible`), in `_onchange_type_structure()`
and `_check_structure()`, and in `changeClearsStructure()` on the JS side.

**Another change that clears the lines.** Add an `@api.onchange` returning
`self._clear_line_structures()`: notification and dialog mode are handled
automatically. For the dialog, the field needs a widget calling
`useStructureResetConfirmation()`.

## 7. Tests

`tests/common.py` (`BomStructureCommon`) creates two product groups sharing
elements ("Office chair" / "Desk"), a finished product and five components;
the helper `_create_bom(product_group, structures)` builds a BoM with the
given structure on each line. Onchange tests use `odoo.tests.Form` and check
the notification through the `odoo.tests.form.onchange` logger.

Web client tests are in `static/tests/bom_structure.test.js`, loaded by the
`web.assets_unit_tests` bundle (Hoot). They mount the BoM form on mocked
models (`defineModels`, records in `_records`, server onchanges in
`_onChanges`) and check the DOM, the steps of the RPCs (`onRpc`, e.g. a single
`onchange` call for "Fill in automatically") and the staggered delays of the
banner animation (`--zdc-reveal-delay`). The mail models are declared as well (`mailModels`), because
`mrp` depends on `mail` and its services start with the web client.

`tests/test_js.py` runs the suite with `browser_js` on
`/web/tests?headless&id=<suite id>`, where the id is the hash of
`@zdc_mrp_bom_struct` computed like Odoo's test runner (`_hoot_id()`). It is
skipped when `websocket-client` or Chrome is missing.
