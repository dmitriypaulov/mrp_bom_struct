# MRP: BoM Structure (`zdc_mrp_bom_struct`)

Splits the components of a bill of materials by the structure of the product.

The structure is a separate catalog, independent of product categories. A
**product group** describes a type of product (for example "Office chair") and
lists the **structure elements** its components belong to ("Metal parts",
"Upholstery", ...). One element can belong to several product groups. Every
component line of a BoM is then assigned to one element of the product group of
the BoM.

| | |
|---|---|
| Odoo version | 19.0 (Community and Enterprise) |
| Depends on | `mrp` only |
| Core changes | none, everything is done by inheritance (`_inherit`, `inherit_id` + `xpath`) |
| Languages | English, Ukrainian (`i18n/uk.po`) |
| License | LGPL-3 |

Developer documentation: [docs/TECHNICAL.md](docs/TECHNICAL.md).

A guided tour of the features, played in the web client, is available with
[`zdc_mrp_bom_struct_tour`](../zdc_mrp_bom_struct_tour) and
[`dp_web_presenter`](../dp_web_presenter).

![Bill of materials with a structure](docs/images/bom_form.jpg)

<details>
<summary>More screenshots</summary>

Product groups catalog:

![Product groups](docs/images/catalog.png)

BoM Overview with the "Structure" column and the cost by structure:

![BoM Overview](docs/images/bom_overview.jpg)

</details>

## Contents

1. [Installation](#installation)
2. [Usage](#usage)
3. [Configuration](#configuration)
4. [Importing BoMs with their structure](#importing-boms-with-their-structure)
5. [Design notes](#design-notes)
6. [Deeper structure levels](#deeper-structure-levels)
7. [Tests](#tests)
8. [Module layout](#module-layout)

## Installation

### Docker

The repository root contains a `docker-compose.yml` based on the official
`odoo:19.0` and `postgres:16` images. The module folder is mounted into the
extra addons path of the container.

```bash
# create a database with demo data and install the module
docker compose run --rm odoo odoo -d bom_demo -i zdc_mrp_bom_struct --with-demo --stop-after-init

# start Odoo
docker compose up -d
```

Open <http://localhost:8069>, database `bom_demo`, login `admin` / `admin`.

To update the module after a code change:

```bash
docker compose run --rm odoo odoo -d bom_demo -u zdc_mrp_bom_struct --stop-after-init
docker compose restart odoo
```

> Odoo 19 does not load demo data by default. Create the database with the
> "Demo data" option (or `--with-demo` on the command line) to get the sample
> catalog described below.

### Existing Odoo 19 instance

1. Copy the `zdc_mrp_bom_struct` folder into a directory of your `addons_path`.
2. Restart Odoo, enable the developer mode, then **Apps > Update Apps List**.
3. Search for "MRP: BoM Structure" and click **Activate**.

For the Ukrainian interface add the language in **Settings > Languages**; the
translation of the module is loaded automatically.

### Demo data

[demo/mrp_structure_demo.xml](demo/mrp_structure_demo.xml) creates the following catalog:

| Product group | Structure elements |
|---|---|
| Стілець офісний (office chair) | Металеві вироби, Пластикові вироби, Оббивка, Розхідні матеріали |
| Стіл письмовий (desk) | Металеві вироби, Дерев'яні вироби, Розхідні матеріали |

"Металеві вироби" (metal parts) and "Розхідні матеріали" (consumables) are a
single record shared by both groups. The demo also contains two chairs:

* "Стілець офісний «Комфорт»": five components, four of them with a
  structure, so the highlighting, the banner and the completion bar are
  visible right away;
* "Стілець офісний «Оператор»": a complete BoM sharing most components with
  the first one. Because of it, the banner of «Комфорт» proposes
  "Металеві вироби" for the gas lift.

## Usage

### Catalog

**Manufacturing > Configuration > BoM Structure**:

* **Product Groups**: name, active flag, color, company, the structure elements
  (pick an existing one or create a new one) and a description. The list can
  be reordered by drag and drop; the "BoMs" button opens the bills of
  materials using the group.
* **Structure Elements**: name, active flag, parent element, color, company and
  the product groups the element belongs to. Filters: *Top Level*,
  *Used in BoMs*, *Not Used*, *Archived*.

A value used by at least one BoM line (archived BoMs included) cannot be
deleted: Odoo answers *"The value is used in bills of materials. It cannot be
deleted, archive it instead."* Archiving is always possible. An archived value
stays visible on the BoMs where it is already set, but it is not offered for
new lines anymore. Unused values are deleted normally.

### Bill of materials

For BoMs of type *Manufacture this product* the header gets two fields:

* **Structure**: enables the structure for this BoM. The "Structure" column
  appears in the components tab.
* **Product Group**: required when "Structure" is enabled. Picking a group
  enables "Structure" automatically.

Both fields are hidden for the other BoM types (Kit, Subcontracting).

The **Structure** column only offers the elements of the selected product group
(and their sub-elements). Without a product group the list is empty, and new
elements cannot be created from the line. A value that does not belong to the
product group (for example coming from an import) is refused when saving.

Some changes in the header clear the column:

| Change | Result |
|---|---|
| Another product group | the "Structure" of every line is cleared |
| "Structure" unchecked | the product group and the "Structure" of the lines are cleared, the column is hidden |
| Type changed to Kit or Subcontracting | same as unchecking "Structure", the fields are hidden |

Nothing is written before **Save**, and when at least one value was cleared a
notification says *Values in the "Structure" column have been cleared. To
restore them, click "Discard".* Optionally, a confirmation dialog can be used
instead (see [Configuration](#configuration)).

A BoM can always be saved, even when some lines have no structure. Those lines
are highlighted in red directly in the form, before saving, and a banner above
the tabs lists them: *Line No. 3, component [name] has no value in the "Structure"
column.* Clicking an entry scrolls to the line and makes it blink, after
opening its page when the components tab has several pages. The lines are
numbered in the order of the tab. With more than two entries the banner shows
the first one and folds the others behind an "N more" button that expands it
with an animation.

### Suggested values

A component usually belongs to the same element in every product: a steel
frame is always a metal part. The module learns this from the other bills of
materials:

* when a component is picked on a line, its "Structure" is set to the
  element most often used for that component in the other BoMs (on a tie,
  the most recently set one). Only the elements of the product group of the
  BoM are considered, so a value is never proposed where it is not allowed.
  Like the unit of measure, the structure follows the component: picking
  another component proposes its own element, and when nothing is known
  about it the current value is kept;
* components added with the **Catalog** button get the same value;
* in the banner, an entry with a known value shows it as a colored chip:
  clicking the chip applies it to this line, and **Fill in automatically (N)**
  applies all the proposals at once, on every page of the components tab. The
  filled lines blink green.

Nothing is saved until **Save**, and a proposed value can be changed like any
other. The banner and the catalog only fill lines without structure.

### Completion bar

The header shows the completion of the structure as a bar split by element,
in the colors of the elements, with a striped red part for the lines without
structure and the percentage next to it (green with a check mark at 100%).
Hovering a part shows the element, the number of lines and their numbers;
clicking it makes these lines blink in the components tab. The same bar is
displayed in the list of BoMs.

In the list of BoMs the *Incomplete Structure* filter shows the BoMs with
missing values; the product group and the completion are displayed as
columns, and the BoMs can be grouped by product group or searched by
structure element.

### Manufacturing orders and reports

* The structure of a BoM line is copied to the corresponding component of the
  manufacturing order and displayed as a column of the components tab. While
  the order is a draft, its components follow the changes of the BoM; once
  the order is confirmed, they keep their structure.
* A manufacturing order whose BoM has lines without structure cannot be
  confirmed. The error message names the BoM and the number of incomplete
  lines. Only the lines used by the produced variant count.
* Orders confirmed automatically (make to order, reordering rules) are not
  blocked either: an order with an incomplete structure stays in draft, the
  procurement goes on, and an *Incomplete BoM Structure* activity is
  scheduled for the responsible of the order (or of the product). It is
  removed once the order is confirmed.
* The **BoM Overview** report shows a "Structure" column, sub-assemblies
  included. When a component appears on several lines, the report shows it on
  a single row: the row then shows the element of each of its lines.
* For a BoM with a structure, the BoM Overview also shows a **Cost by
  Structure** card: the cost of the product split by element, with the
  operations and the components without structure ("Not set") on their own
  rows. The amounts follow the quantity and the variant selected in the
  report, and add up to the cost of the product.

### Export

No specific code is needed: **Action > Export** on the list of BoMs offers
*BoM Lines > Structure*, exported with the name of the element of
every component.

## Configuration

**Manufacturing > Configuration > Settings**, section **BoM Structure**:

| Setting | Default | Effect |
|---|---|---|
| Structure Catalog | | Shortcuts to the product groups and the structure elements |
| Managers Edit the Structure Catalog | on | Manufacturing managers can create and edit the catalog. When disabled, only Settings administrators can; the other users only select the values in the BoMs. |
| Structure for Selected Products Only | off | Adds "Use Structure in BoM" to the Inventory tab of the products. Only the BoMs of the flagged products can start using the structure, which is also checked on save (imports, RPC). A BoM that already used it keeps it and can turn it off; its duplicates do not get it. |
| Confirm Before Clearing the Structure | off | Shows a dialog ("Confirm change" / "Cancel") instead of the notification when a change would clear the structure of at least one line. "Cancel" restores the previous value of the field. |

Access rights: manufacturing and inventory users can read the catalog, the
"BoM Structure Catalog Editor" group can edit it. Both catalog models have a
`company_id`: an empty company shares the value between all companies, and a
record rule limits the other values to the current companies.

## Importing BoMs with their structure

The standard import (**Action > Import records** on the list of BoMs) accepts
the product group and the structure by name.
[docs/import/bom_structure_import.csv](docs/import/bom_structure_import.csv)
works on a database with the demo data:

```csv
code,product_tmpl_id,product_qty,structure_product_id,bom_line_ids/product_id,bom_line_ids/product_qty,bom_line_ids/structure_id
COMFORT-IMPORT,Стілець офісний «Комфорт»,1,Стілець офісний,Каркас стільця сталевий,1,Металеві вироби
,,,,Хрестовина пластикова,1,Пластикові вироби
,,,,Тканина оббивна,1.5,Оббивка
,,,,Гвинт М6×20,12,Розхідні матеріали
,,,,Газліфт,1,
```

* The columns are mapped automatically from their technical names.
* A product group in the file enables "Structure" on the imported BoM.
* An empty structure is accepted (the line is then highlighted in the form).
* An element that does not belong to the product group stops the import.
  [docs/import/bom_structure_import_invalid.csv](docs/import/bom_structure_import_invalid.csv)
  uses a desk element for the chair and is refused with *The structure
  "Дерев'яні вироби" of the component "Каркас стільця сталевий" does not belong
  to the product group "Стілець офісний" ...*

Sub-elements can be referenced by their full name, e.g. `Металеві вироби / Кріплення`.

## Design notes

* **Allowed elements.** The domain of the "Structure" column is a computed
  field of the BoM (`structure_allowed_element_ids`) built with `child_of` from
  the elements of the product group, rather than a domain on `product_ids`.
  This way sub-elements are available wherever their parent is. With a single
  level both approaches give the same result.
* **Archived values** are filtered out of the selection, but the consistency
  check runs with `active_test=False`: archiving an element or a product group
  never prevents existing BoMs from being saved.
* **Deletion** is blocked twice: by the database (`ondelete='restrict'`) and,
  earlier and with a readable message, by `@api.ondelete`. The check looks at
  BoMs in any state (`sudo`, archived ones included) and at manufacturing order
  components that received the value.
* **Catalog consistency.** An element cannot be removed from a product group,
  or moved under another parent, while BoMs of that group use it.
* **Clearing in the form** relies on standard onchanges returning
  `{'warning': {..., 'type': 'notification'}}`, so the default behaviour needs
  no JavaScript. Odoo 19 prints the title of such a warning in front of the
  message ("BoM Structure. Values in the ...").
* **Confirmation dialog.** When enabled, the dialog already got the user's
  confirmation, so the server clears the lines without sending the notification.
  The product field has no dialog: a change of product that drops the
  structure (products restriction) always sends the notification.
* **Products restriction.** It applies when a BoM starts using the structure
  (created with it, enabled, moved to another product). The BoMs already
  using it when the setting is enabled keep it, so they can still be edited
  and re-imported; a duplicate is a new BoM and does not get it.
* **Catalog rights.** By default the catalog is edited by manufacturing
  managers and Settings administrators; one setting restricts it to
  administrators.
* **Manufacturing orders** only count the BoM lines used by the produced
  variant (`_skip_bom_line`), while the banner of the BoM lists all of them.
* **Automatic confirmations** go through the standard hook
  `stock.rule._should_auto_confirm_procurement_mo` (procurements) and a
  context key set around `stock.warehouse.orderpoint._post_process_scheduler`
  (reordering rules). A manual confirmation still raises the error.
* **History.** The structure of a component is copied from its BoM line. A
  change of the BoM line refreshes the components of the draft orders only
  (`mrp.bom.line.write`), so the confirmed orders keep their history.
  The column `stock_move.structure_id` is created by a `pre_init_hook`, so
  installing the module does not recompute existing stock moves.
* **Lines in the web client.** The banner and the completion bar send, for
  each line, its number (position in the tab, by sequence) and a key: the id
  of a saved line, or the virtual id of a new one during an onchange. The
  widgets find the line with the key, so the page and the sorting of the list
  do not matter.
* **Names** are unique, case-insensitively, per level and per company, to avoid
  duplicates of shared elements.
* **Suggestions** are computed from the saved BoM lines with one grouped
  query, never from the BoM being edited. Only a change of component, made
  by the user, can replace an existing value; the banner and the catalog
  only fill empty ones.
* **Cost by structure** reuses the amounts already computed by the BoM
  Overview (cost of every component, operations, share of the by-products), so
  no cost is computed twice and the card always matches the table. Each row
  of the report keeps the cost of each of its elements
  (`structure_parts`), merged with the row when the report merges the lines
  of a component (`_merge_components`). The amounts are rounded with the
  currency of the report (the company of the BoM).

## Deeper structure levels

The elements already form a tree (`parent_id` with `_parent_store`), and the
BoM lines accept elements of any depth. Starting from a flat catalog, adding a
level does not require rebuilding the existing data:

1. `mrp.structure.element` gets `_parent_store = True`, `parent_id` (Many2one to
   itself, `ondelete='restrict'`), `parent_path` and `child_ids`. Existing
   elements get an empty parent (top level), and Odoo fills `parent_path`
   during the module update, no migration script is needed.
2. Elements are displayed by `complete_name` ("Metal parts / Fasteners") so the
   level is visible in the selection.
3. The elements available for a product group are computed with `child_of` in
   `mrp.structure.product._get_structure_elements()`, so sub-elements of any
   depth are available in the BoMs of the groups of their parent.
4. All checks (membership, deletion, parent change) use the same method, so
   the number of levels is not limited.

If sub-elements ever need their own product groups, only
`_get_structure_elements()` has to change.

## Tests

### Server tests

The Python tests (`TransactionCase`, tagged `post_install`, `-at_install`)
create their own data, so they also run on databases without demo data:

| File | Tests | Covers |
|---|---|---|
| `tests/test_structure_catalog.py` | 12 | shared elements, unique names, hierarchy, deletion and archiving rules, catalog consistency, counters |
| `tests/test_bom_structure.py` | 24 | element/product group consistency, header rules, form onchanges and notifications, dialog mode, products restriction (form, structure turned off, save, BoMs already using the structure and their copies), banner numbers and line keys, filter, export and import |
| `tests/test_structure_suggestions.py` | 8 | ranking of the suggestions, shared and archived elements, line onchange, banner proposals, completion by element, catalog |
| `tests/test_production.py` | 10 | manufacturing order confirmation, variants, automatic confirmations (procurement, reordering rule) and their activity, structure of the components (draft and confirmed orders), BoM Overview column, merged components, cost by structure and its currency |
| `tests/test_security.py` | 4 | catalog editing rights, multi-company rules |

```bash
docker compose run --rm odoo odoo -d bom_test -i zdc_mrp_bom_struct \
    --test-tags /zdc_mrp_bom_struct --stop-after-init
```

In Git Bash on Windows, prefix the command with `MSYS_NO_PATHCONV=1`,
otherwise `/zdc_mrp_bom_struct` is converted to a Windows path.

### Web client tests

[static/tests/bom_structure.test.js](static/tests/bom_structure.test.js)
contains 19 Hoot tests (the test framework of the Odoo web client) for the
widgets, run against a mocked server: the "Structure" cell, the
banner (folding, reveal animation, line blinking on any page, the edited row
being left first, and whatever the sorting, chips and "Fill in automatically"
in a single onchange, lines of the other pages included), the completion bar
(segments, tooltips, rounding, click) and the confirmation dialog.

* In the browser, while the server is running:
  <http://localhost:8069/web/tests?id=a39ba74e&preset=desktop>
  (`a39ba74e` is the id of the `@zdc_mrp_bom_struct` suite).
* From the command line, `tests/test_js.py` runs the same suite in a
  headless Chrome together with the Python tests. It needs Chrome and the
  `websocket-client` Python package, which the official `odoo:19.0` image
  does not include: there the test is reported as skipped.

## Module layout

```
zdc_mrp_bom_struct/
├── __manifest__.py
├── hooks.py                         # pre_init_hook: stock_move.structure_id column
├── models/
│   ├── mrp_structure_product.py     # product groups
│   ├── mrp_structure_element.py     # structure elements (tree)
│   ├── mrp_bom.py                   # BoM header: fields, onchanges, checks, banner, suggestions
│   ├── mrp_bom_line.py              # "Structure" column, its check and suggestion
│   ├── mrp_production.py            # confirmation check, orders left in draft
│   ├── stock_rule.py                # procurements: no automatic confirmation when incomplete
│   ├── stock_orderpoint.py          # reordering rules: same
│   ├── stock_move.py                # structure of the MO components
│   ├── product_template.py          # "Use Structure in BoM"
│   └── res_config_settings.py       # settings
├── report/
│   └── mrp_report_bom_structure.py  # BoM Overview column and cost by structure
├── data/                            # activity type for the orders left in draft
├── security/                        # groups, access rights, record rules
├── views/                           # forms, lists, search views, menus, settings
├── static/
│   ├── src/js/
│   │   ├── structure_confirm_fields.js  # fields with the confirmation dialog
│   │   ├── structure_line_fields.js     # "Structure" cell and banner
│   │   ├── structure_bar_field.js       # completion bar
│   │   └── structure_utils.js           # line blinking, applying suggestions
│   ├── src/xml/                     # OWL templates, BoM Overview extension
│   ├── src/scss/                    # styles and animations
│   └── tests/                       # Hoot tests
├── demo/                            # demo catalog and BoMs
├── i18n/                            # .pot template and Ukrainian translation
├── tests/                           # Python tests, Hoot runner (test_js.py)
└── docs/                            # technical documentation, import examples, screenshots
```
