from random import randint

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class MrpStructureElement(models.Model):
    """A group of components inside a product structure, e.g. "Metal parts".

    Elements form a tree (``parent_id`` + ``_parent_store``). An element is
    available for a product group when it, or one of its ancestors, is linked
    to that product group: linking "Metal parts" to "Office chair" makes
    "Metal parts / Frame" available for the chair as well.
    """
    _name = 'mrp.structure.element'
    _description = 'BoM Structure Element'
    _parent_name = 'parent_id'
    _parent_store = True
    _rec_name = 'complete_name'
    _rec_names_search = ['complete_name', 'name']
    _order = 'complete_name, id'
    _check_company_auto = True

    name = fields.Char(string='Name', required=True)
    complete_name = fields.Char(
        string='Full Name', compute='_compute_complete_name', recursive=True, store=True)
    active = fields.Boolean(string='Active', default=True)
    color = fields.Integer(string='Color', default=lambda self: randint(1, 11))
    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        default=lambda self: self.env.company,
        help="Leave empty to share the element between all companies.")
    parent_id = fields.Many2one(
        'mrp.structure.element', string='Parent Element',
        index=True, ondelete='restrict', check_company=True,
        help="Optional upper level of the structure. A sub-element is available for every "
             "product group its parent is available for.")
    parent_path = fields.Char(index=True)
    child_ids = fields.One2many('mrp.structure.element', 'parent_id', string='Sub-elements')
    product_ids = fields.Many2many(
        'mrp.structure.product',
        relation='mrp_structure_product_element_rel',
        column1='element_id', column2='product_id',
        string='Product Groups', check_company=True,
        help="Product groups this element belongs to.")
    bom_line_ids = fields.One2many('mrp.bom.line', 'structure_id', string='BoM Lines')
    bom_count = fields.Integer(string='BoM Count', compute='_compute_bom_count')

    _name_level_company_uniq = models.UniqueIndex(
        '(lower(name), COALESCE(parent_id, 0), COALESCE(company_id, 0))',
        "A structure element with this name already exists at this level. "
        "Reuse it (it may be archived) instead of creating a duplicate.",
    )

    @api.depends('name', 'parent_id.complete_name')
    def _compute_complete_name(self):
        for element in self:
            if element.parent_id:
                element.complete_name = f'{element.parent_id.complete_name} / {element.name}'
            else:
                element.complete_name = element.name

    def _compute_bom_count(self):
        bom_ids_by_element = self._get_used_bom_ids()
        for element in self:
            element.bom_count = len(bom_ids_by_element.get(element.id, ()))

    def _get_used_bom_ids(self):
        """Return ``{element_id: {bom_id, ...}}`` of the BoMs, archived ones included,
        having at least one line that uses the element."""
        if not self.ids:
            return {}
        groups = self.env['mrp.bom.line'].sudo()._read_group(
            [('structure_id', 'in', self.ids)], ['structure_id'], ['bom_id:array_agg'])
        return {element.id: set(bom_ids) for element, bom_ids in groups}

    @api.constrains('parent_id')
    def _check_parent_id(self):
        if self._has_cycle():
            raise ValidationError(_("You cannot create a recursive structure of elements."))

    @api.constrains('product_ids', 'parent_id')
    def _check_used_elements_membership(self):
        """An element (or its sub-elements) may not leave a product group whose BoMs use it."""
        # active_test=False: lines using archived sub-elements must be checked too
        self.env['mrp.bom.line'].sudo().with_context(active_test=False).search([
            ('structure_id', 'child_of', self.ids),
        ])._check_structure_id()

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        elements = self.sudo().with_context(active_test=False)
        if elements.child_ids:
            raise UserError(_(
                "The element has sub-elements. Delete or move them first, "
                "or archive the element instead."))
        if self.env['mrp.bom.line'].sudo().search_count([('structure_id', 'in', self.ids)], limit=1) \
                or self.env['stock.move'].sudo().search_count([('structure_id', 'in', self.ids)], limit=1):
            raise UserError(_(
                "The value is used in bills of materials. "
                "It cannot be deleted, archive it instead."))

    def action_open_boms(self):
        self.ensure_one()
        bom_ids = self._get_used_bom_ids().get(self.id, set())
        return self.env['mrp.bom']._action_open_structure_boms(bom_ids, self.display_name)
