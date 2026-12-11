from odoo import api, fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    structure_id = fields.Many2one(
        'mrp.structure.element', string='Structure',
        compute='_compute_structure_id', store=True,
        ondelete='restrict', index='btree_not_null',
        help="Structure of the BoM line this component comes from, "
             "copied when the manufacturing order is created.")
    structure_color = fields.Integer(
        related='structure_id.color', string='Structure Color', exportable=False)

    @api.depends('bom_line_id')
    def _compute_structure_id(self):
        # Only depends on the line itself: a later change of the BoM does not
        # rewrite the history of existing manufacturing orders.
        for move in self:
            move.structure_id = move.bom_line_id.structure_id
