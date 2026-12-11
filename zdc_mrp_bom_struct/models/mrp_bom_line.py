from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class MrpBomLine(models.Model):
    _inherit = 'mrp.bom.line'

    structure_id = fields.Many2one(
        'mrp.structure.element', string='Structure',
        ondelete='restrict', index='btree_not_null', check_company=True,
        help="Element of the product structure this component belongs to.")
    structure_color = fields.Integer(
        related='structure_id.color', string='Structure Color', exportable=False)

    @api.onchange('product_id')
    def _onchange_product_id_structure(self):
        """Propose the element usually used for this component in the other
        bills of materials. Without history, the current value is kept."""
        bom = self.bom_id
        if not self.product_id or not bom.use_structure:
            return
        element = bom._get_structure_suggestions(self.product_id).get(self.product_id.id)
        if element:
            self.structure_id = element

    def write(self, vals):
        result = super().write(vals)
        if 'structure_id' in vals:
            # the components of the draft orders follow the BoM until confirmation
            self.env['stock.move'].sudo().search([
                ('bom_line_id', 'in', self.ids),
                ('raw_material_production_id.state', '=', 'draft'),
            ])._refresh_structure_of_draft_orders()
        return result

    @api.constrains('structure_id', 'bom_id')
    def _check_structure_id(self):
        """The element of a line must belong to the product group of its BoM.

        Only wrong values are blocked: an empty structure is allowed (the line
        is highlighted instead). Archived elements stay valid on existing lines.
        """
        lines_by_product = defaultdict(lambda: self.env['mrp.bom.line'])
        for line in self.filtered('structure_id'):
            lines_by_product[line.bom_id.structure_product_id] |= line
        for product, lines in lines_by_product.items():
            if not product:
                line = lines[0]
                raise ValidationError(_(
                    'The component "%(component)s" of the bill of materials "%(bom)s" has the '
                    'structure "%(element)s" but the bill of materials has no product group.',
                    component=line.product_id.display_name,
                    bom=line.bom_id.display_name,
                    element=line.structure_id.display_name,
                ))
            allowed = product.with_context(active_test=False)._get_structure_elements()
            wrong = lines.filtered(lambda line: line.structure_id not in allowed)
            if wrong:
                line = wrong[0]
                raise ValidationError(_(
                    'The structure "%(element)s" of the component "%(component)s" does not belong '
                    'to the product group "%(product)s" of the bill of materials "%(bom)s".',
                    element=line.structure_id.display_name,
                    component=line.product_id.display_name,
                    product=product.display_name,
                    bom=line.bom_id.display_name,
                ))
