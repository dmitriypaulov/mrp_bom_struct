from odoo import api, fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    structure_id = fields.Many2one(
        'mrp.structure.element', string='Structure',
        compute='_compute_structure_id', store=True,
        ondelete='restrict', index='btree_not_null',
        help="Structure of the BoM line this component comes from. It follows the "
             "bill of materials while the manufacturing order is a draft and is kept "
             "once the order is confirmed.")
    structure_color = fields.Integer(
        related='structure_id.color', string='Structure Color', exportable=False)

    @api.depends('bom_line_id')
    def _compute_structure_id(self):
        # Only depends on the line itself: a later change of the BoM does not
        # rewrite the history of the confirmed orders. The components of the
        # draft orders are refreshed by mrp.bom.line.write().
        for move in self:
            move.structure_id = move.bom_line_id.structure_id

    def _refresh_structure_of_draft_orders(self):
        """Copy the current structure of the BoM lines again (draft orders only)."""
        moves = self.filtered(lambda move: move.bom_line_id
                              and move.raw_material_production_id.state == 'draft')
        if moves:
            self.env.add_to_compute(self._fields['structure_id'], moves)
