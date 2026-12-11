from random import randint

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MrpStructureProduct(models.Model):
    """Catalog node describing a type of finished product, e.g. "Office chair".

    It is not linked to ``product.product``: several products (or versions of a
    product) may share the same structure. A product group lists the structure
    elements its BoM components are split into.
    """
    _name = 'mrp.structure.product'
    _description = 'BoM Structure Product Group'
    _order = 'sequence, name, id'
    _check_company_auto = True

    name = fields.Char(string='Name', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)
    color = fields.Integer(string='Color', default=lambda self: randint(1, 11))
    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        default=lambda self: self.env.company,
        help="Leave empty to share the product group between all companies.")
    note = fields.Text(string='Description')
    element_ids = fields.Many2many(
        'mrp.structure.element',
        relation='mrp_structure_product_element_rel',
        column1='product_id', column2='element_id',
        string='Structure Elements', check_company=True,
        help="Groups of components this product is made of. "
             "Sub-elements of the listed elements are available as well.")
    element_count = fields.Integer(string='Elements', compute='_compute_element_count')
    bom_ids = fields.One2many('mrp.bom', 'structure_product_id', string='Bills of Materials')
    bom_count = fields.Integer(string='BoM Count', compute='_compute_bom_count')

    _name_company_uniq = models.UniqueIndex(
        '(lower(name), COALESCE(company_id, 0))',
        "A product group with this name already exists. "
        "Reuse it (it may be archived) instead of creating a duplicate.",
    )

    @api.depends('element_ids')
    def _compute_element_count(self):
        for product in self:
            product.element_count = len(product._get_structure_elements())

    def _compute_bom_count(self):
        counts = dict(self.env['mrp.bom'].sudo().with_context(active_test=False)._read_group(
            [('structure_product_id', 'in', self.ids)], ['structure_product_id'], ['__count']))
        for product in self:
            product.bom_count = counts.get(product, 0)

    def _get_structure_elements(self):
        """Elements usable in the BoM lines of these product groups: the linked
        elements and all their sub-elements.

        Archived elements are only included with ``active_test=False`` in the
        context: they stay valid on existing lines but are not offered anymore.
        """
        Element = self.env['mrp.structure.element']
        roots = self.element_ids
        if not roots:
            return Element
        return Element.search([('id', 'child_of', roots.ids)])

    @api.constrains('element_ids')
    def _check_used_elements_membership(self):
        """An element may not leave a product group whose BoMs still use it."""
        self.env['mrp.bom.line'].sudo().with_context(active_test=False).search([
            ('bom_id.structure_product_id', 'in', self.ids),
            ('structure_id', '!=', False),
        ])._check_structure_id()

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        if self.env['mrp.bom'].sudo().with_context(active_test=False).search_count(
                [('structure_product_id', 'in', self.ids)], limit=1):
            raise UserError(_(
                "The value is used in bills of materials. "
                "It cannot be deleted, archive it instead."))

    def action_open_boms(self):
        self.ensure_one()
        boms = self.env['mrp.bom'].sudo().with_context(active_test=False).search(
            [('structure_product_id', '=', self.id)])
        return self.env['mrp.bom']._action_open_structure_boms(set(boms.ids), self.display_name)
