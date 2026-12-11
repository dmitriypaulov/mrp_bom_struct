# MRP: BoM Structure Tour (`zdc_mrp_bom_struct_tour`)

A guided tour of the BoM structure of
[`zdc_mrp_bom_struct`](../zdc_mrp_bom_struct), played by
[`dp_web_presenter`](../dp_web_presenter).

| | |
|---|---|
| Odoo version | 19.0 |
| Depends on | `zdc_mrp_bom_struct`, `dp_web_presenter` (installed automatically with both) |
| Content | demo data: the tour and its demo chair |
| Languages | English, Ukrainian (`i18n/uk.po`) |
| License | LGPL-3 |

![The tour in autoplay](docs/images/bom_structure_tour.gif)

## What the tour shows

25 steps, about two minutes in autoplay:

1. **Bills of materials**: the "Structure" column and its completion bar.
2. **Manufacturing order**: an order of the demo chair, whose structure is
   incomplete, cannot be confirmed; the message names the BoM and the number
   of lines to complete.
3. **The bill of materials**: the product group, the completion bar, the
   lines highlighted in red, the banner that lists them.
4. **Completing the structure**: the banner is unfolded, an entry makes its
   line flash, one suggestion is applied, then "Fill in automatically"
   completes the rest; the bar reaches 100% and the banner disappears.
5. **A new line**: a screw is added and its structure element is set by
   itself, learnt from the other bills of materials.
6. **BoM Overview**: the cost of the chair by structure element.
7. **The order again**: its components are updated from the BoM, it is
   confirmed, and every component shows its element.

## Taking the tour

* Open Manufacturing > Products > Bills of Materials: the tour is suggested in
  the bottom right corner ("Would you like to take the web tour **Structure of
  Bills of Materials**?").
* Or at any time from the user menu > **Guided Tours**.
* Go step by step: **Next** (`→`) continues after an explanation; where the
  tour asks for a click or a text, you make it on the highlighted element and
  the tour continues by itself. It checks the result exactly: another
  component chosen in place of the screw does not continue the tour, which
  takes you back to the field to search the screw again. A line left without
  a structure element (another component, then Enter for a new line) stays
  highlighted until the screw takes its place or the line is deleted; the
  bill of materials is saved only once every line has its element, and the
  order is shown as confirmed only once it is.
* Or press **Autoplay** to watch the whole tour: the presenter then clicks and
  types with an animated cursor.

The tour is offered to the manufacturing administrators
(`mrp.group_mrp_manager`), who can edit bills of materials.

## The demo chair

The tour plays on records of its own, so it never changes real data: the
product "Office Chair “Tour”", its bill of materials and manufacturing orders
marked with the origin "Guided tour".

At each start, the server action "Guided Tour: Prepare the Demo Chair"
(`mrp.bom.action_structure_tour_start()`) puts them back in their initial
state:

* the BoM has four components; the frame has its element, the plastic base,
  the fabric and the gas lift have none, and each of them has a suggestion;
* an archived BoM of the same product ("Tour reference") is created again
  with the usual element of these components and of the screw added during
  the tour: the suggestions of the tour do not depend on the other bills of
  materials, which the users may change or delete;
* the orders of the previous tours are cancelled and deleted (done orders are
  kept), and a new draft order is created.

Two other server actions open the demo BoM and the demo order during the
tour. They are called by "Open an Action" steps, because the ids of these
records differ from one database to another.

The tour and the demo chair are demo data: they need the demo data of
`zdc_mrp_bom_struct` (the structure catalog and the components of the
chairs). Like all demo data, they are created at the installation and are
not updated afterwards.

## Tests

| File | Tests | Covers |
|---|---|---|
| `tests/test_structure_tour.py` | 6 | reset of the demo chair after a complete tour, every feature present on the demo chair, suggestions independent of the other BoMs, actions of the tour, suggestion to the managers only, steps (the text to type offers the screw only, its steps are done with this screw saved and no line left without structure, the end shows the order confirmed only) |
| `tests/test_structure_tour.py` | 1 | the whole tour in autoplay in a headless Chrome, then the state of the user and of the order (skipped without Chrome and `websocket-client`) |

```bash
docker compose run --rm odoo odoo -d bom_demo -u zdc_mrp_bom_struct_tour \
    --test-tags /zdc_mrp_bom_struct_tour --stop-after-init
```

The tests use the demo data and are skipped on a database without it.

## Module layout

```
zdc_mrp_bom_struct_tour/
├── __manifest__.py
├── models/mrp_bom.py                # demo chair: reset, actions of the tour
├── data/presenter_tour_actions.xml  # server actions run by the tour
├── demo/presenter_tour_demo.xml     # demo chair, tour and its steps
├── tests/
├── i18n/                            # .pot template, Ukrainian translation
└── docs/images/                     # animation of the tour
```
