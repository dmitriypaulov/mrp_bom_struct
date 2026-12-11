from odoo import Command, _, api, models
from odoo.exceptions import UserError

TOUR_ORIGIN = 'Guided tour'
SANDBOX_BOM = 'zdc_mrp_bom_struct_tour.bom_tour_chair'
# components of the demo chair: (product, quantity, structure element)
SANDBOX_LINES = [
    ('zdc_mrp_bom_struct.product_chair_frame', 1.0, 'zdc_mrp_bom_struct.structure_element_metal'),
    ('zdc_mrp_bom_struct.product_chair_base', 1.0, False),
    ('zdc_mrp_bom_struct.product_chair_fabric', 1.5, False),
    ('zdc_mrp_bom_struct.product_chair_gas_lift', 1.0, False),
]
# Archived BoM with the usual structure of the components completed during the
# tour (the screw included): the tour always has its suggestions, whatever
# happens to the other bills of materials of the database.
REFERENCE_BOM = 'zdc_mrp_bom_struct_tour.bom_tour_reference'
REFERENCE_LINES = [
    ('zdc_mrp_bom_struct.product_chair_base', 'zdc_mrp_bom_struct.structure_element_plastic'),
    ('zdc_mrp_bom_struct.product_chair_fabric', 'zdc_mrp_bom_struct.structure_element_upholstery'),
    ('zdc_mrp_bom_struct.product_chair_gas_lift', 'zdc_mrp_bom_struct.structure_element_metal'),
    ('zdc_mrp_bom_struct.product_chair_screw', 'zdc_mrp_bom_struct.structure_element_consumables'),
]


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    # ------------------------------------------------------------------
    # Sandbox of the guided tour
    # ------------------------------------------------------------------

    @api.model
    def _structure_tour_get_bom(self):
        bom = self.env.ref(SANDBOX_BOM, raise_if_not_found=False)
        if not bom:
            raise UserError(_(
                "The guided tour plays on its demo chair, which is installed with the demo data."))
        return bom

    @api.model
    def _structure_tour_get_production(self):
        return self.env['mrp.production'].search([
            ('bom_id', '=', self._structure_tour_get_bom().id),
            ('origin', '=', TOUR_ORIGIN),
            ('state', '!=', 'cancel'),
        ], order='id desc', limit=1)

    @api.model
    def _structure_tour_reset(self):
        """Put the demo chair back in its initial state: four components, three
        of them without structure, and a single draft manufacturing order."""
        bom = self._structure_tour_get_bom()
        group = self.env.ref('zdc_mrp_bom_struct.structure_product_office_chair')
        lines = []
        for product, quantity, element in SANDBOX_LINES:
            lines.append(Command.create({
                'product_id': self.env.ref(product).id,
                'product_qty': quantity,
                'structure_id': element and self.env.ref(element).id,
            }))
        bom.write({
            'active': True,
            'type': 'normal',
            'product_qty': 1.0,
            'use_structure': True,
            'structure_product_id': group.id,
            'bom_line_ids': [Command.clear(), *lines],
        })
        self._structure_tour_reset_reference(bom)

        productions = self.env['mrp.production'].search([
            ('bom_id', '=', bom.id),
            ('origin', '=', TOUR_ORIGIN),
            ('state', '!=', 'done'),
        ])
        productions.filtered(lambda production: production.state != 'cancel').action_cancel()
        productions.unlink()
        product = bom.product_tmpl_id.product_variant_id
        return self.env['mrp.production'].create({
            'product_id': product.id,
            'product_uom_id': bom.product_uom_id.id,
            'product_qty': 1.0,
            'bom_id': bom.id,
            'origin': TOUR_ORIGIN,
        })

    @api.model
    def _structure_tour_reset_reference(self, bom):
        """Create or restore the archived BoM the suggestions of the tour come from."""
        reference = self.env.ref(REFERENCE_BOM, raise_if_not_found=False)
        if not reference:
            reference = self.create({
                'product_tmpl_id': bom.product_tmpl_id.id,
                'code': _("Tour reference"),
                'active': False,
            })
            self.env['ir.model.data']._update_xmlids([
                {'xml_id': REFERENCE_BOM, 'record': reference, 'noupdate': True}])
        reference.write({
            'active': False,
            'type': 'normal',
            'use_structure': True,
            'structure_product_id': bom.structure_product_id.id,
            'bom_line_ids': [Command.clear(), *(
                Command.create({
                    'product_id': self.env.ref(product).id,
                    'product_qty': 1.0,
                    'structure_id': self.env.ref(element).id,
                })
                for product, element in REFERENCE_LINES
            )],
        })
        return reference

    # ------------------------------------------------------------------
    # Actions of the tour (server actions)
    # ------------------------------------------------------------------

    @api.model
    def action_structure_tour_start(self):
        """First action of the tour: reset the sandbox, open the BoM list."""
        self._structure_tour_reset()
        return self.env['ir.actions.act_window']._for_xml_id('mrp.mrp_bom_form_action')

    @api.model
    def action_structure_tour_open_bom(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.bom',
            'res_id': self._structure_tour_get_bom().id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    @api.model
    def action_structure_tour_open_production(self):
        production = self._structure_tour_get_production() or self._structure_tour_reset()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.production',
            'res_id': production.id,
            'views': [(False, 'form')],
            'target': 'current',
        }
