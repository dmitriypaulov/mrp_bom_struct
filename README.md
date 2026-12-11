# BoM Structure for Odoo 19.0

| Module | |
|---|---|
| [`zdc_mrp_bom_struct`](zdc_mrp_bom_struct) | splits the components of manufacturing bills of materials by the structure of the product |
| [`dp_web_presenter`](dp_web_presenter) | guided tours of the web client, configured from the user interface |
| [`zdc_mrp_bom_struct_tour`](zdc_mrp_bom_struct_tour) | the guided tour of the BoM structure (demo data, installed automatically with the two modules above) |

* BoM structure: features, installation and design notes in
  [zdc_mrp_bom_struct/README.md](zdc_mrp_bom_struct/README.md), technical
  documentation in [zdc_mrp_bom_struct/docs/TECHNICAL.md](zdc_mrp_bom_struct/docs/TECHNICAL.md)
* Guided tours: [dp_web_presenter/README.md](dp_web_presenter/README.md)
* The tour of the BoM structure: [zdc_mrp_bom_struct_tour/README.md](zdc_mrp_bom_struct_tour/README.md)

![The tour of the BoM structure in autoplay](zdc_mrp_bom_struct_tour/docs/images/bom_structure_tour.gif)

## Quick start (Docker)

```bash
docker compose run --rm odoo odoo -d bom_demo -i zdc_mrp_bom_struct,dp_web_presenter --with-demo --stop-after-init
docker compose up -d
```

Odoo: <http://localhost:8069>, database `bom_demo`, `admin` / `admin`.

Open Manufacturing > Products > Bills of Materials: the guided tour of the BoM
structure is suggested in the bottom right corner. It can also be started at
any time from the user menu > Guided Tours.

`zdc_mrp_bom_struct` works on its own: install it alone to leave the tours
out.
