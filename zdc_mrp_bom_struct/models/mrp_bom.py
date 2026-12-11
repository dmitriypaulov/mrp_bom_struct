from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import str2bool

CONFIRM_RESET_PARAM = 'zdc_mrp_bom_struct.confirm_structure_reset'


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    use_structure = fields.Boolean(
        string='Structure', tracking=True,
        help="Split the components of this bill of materials by the structure "
             "elements of a product group.")
    structure_product_id = fields.Many2one(
        'mrp.structure.product', string='Product Group',
        ondelete='restrict', index='btree_not_null', check_company=True, tracking=True,
        help="Type of product this bill of materials belongs to. It defines the "
             "structure elements available in the component lines.")
    structure_available = fields.Boolean(
        string='Structure Available', compute='_compute_structure_available', exportable=False,
        help="Technical field: the structure can be used for the product of this BoM.")
    structure_confirm_reset = fields.Boolean(
        string='Confirm Structure Reset', compute='_compute_structure_confirm_reset', exportable=False,
        help="Technical field: ask for a confirmation before clearing the structure of the lines.")
    structure_allowed_element_ids = fields.Many2many(
        'mrp.structure.element', string='Allowed Structure Elements',
        compute='_compute_structure_allowed_element_ids', exportable=False,
        help="Technical field: elements that can be selected in the component lines.")
    structure_filled_count = fields.Integer(
        string='Structured Lines', compute='_compute_structure_stats')
    structure_missing_count = fields.Integer(
        string='Lines Without Structure', compute='_compute_structure_stats')
    structure_progress = fields.Float(
        string='Structure Completion', compute='_compute_structure_stats')
    # component lines without structure, displayed in the banner of the form
    structure_issues = fields.Json(
        string='Structure Issues', compute='_compute_structure_issues', exportable=False)
    # distribution of the component lines by element, displayed as a segmented bar
    structure_breakdown = fields.Json(
        string='Structure Breakdown', compute='_compute_structure_stats', exportable=False)

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends('product_tmpl_id.use_bom_structure')
    @api.depends_context('uid')
    def _compute_structure_available(self):
        restricted = self.env.user.has_group('zdc_mrp_bom_struct.group_bom_structure_by_product')
        for bom in self:
            bom.structure_available = not restricted or bom.product_tmpl_id.use_bom_structure

    def _compute_structure_confirm_reset(self):
        self.structure_confirm_reset = self._is_structure_reset_confirmed_by_dialog()

    @api.depends('structure_product_id.element_ids')
    def _compute_structure_allowed_element_ids(self):
        for bom in self:
            bom.structure_allowed_element_ids = bom.structure_product_id._get_structure_elements()

    @api.depends('use_structure', 'bom_line_ids.product_id', 'bom_line_ids.structure_id',
                 'bom_line_ids.structure_id.color')
    def _compute_structure_stats(self):
        for bom in self:
            numbered = bom._get_numbered_component_lines()
            missing = [number for number, line in numbered if not line.structure_id]
            if not bom.use_structure:
                missing = []
            bom.structure_filled_count = len(bom.bom_line_ids.filtered('structure_id'))
            bom.structure_missing_count = len(missing)
            bom.structure_progress = (
                100.0 * (len(numbered) - len(missing)) / len(numbered)
                if bom.use_structure and numbered else 0.0
            )
            bom.structure_breakdown = bom._get_structure_breakdown(numbered, missing)

    @api.depends('use_structure', 'structure_product_id',
                 'bom_line_ids.product_id', 'bom_line_ids.structure_id')
    def _compute_structure_issues(self):
        for bom in self:
            if not bom.use_structure:
                bom.structure_issues = []
                continue
            missing = [(number, line) for number, line in bom._get_numbered_component_lines()
                       if not line.structure_id]
            suggestions = bom._get_structure_suggestions(
                self.env['product.product'].union(*(line.product_id for _number, line in missing)))
            bom.structure_issues = [
                {
                    'line': number,
                    'product_id': line.product_id.id,
                    'component': line.product_id.display_name,
                    'message': _(
                        'Line No. %(line)s, component [%(component)s] has no value '
                        'in the "Structure" column.',
                        line=number, component=line.product_id.display_name),
                    'suggestion': self._get_structure_element_values(
                        suggestions.get(line.product_id.id)),
                }
                for number, line in missing
            ]

    def _get_numbered_component_lines(self):
        """Component lines with their number in the form (the order of the
        lines, empty lines included), so the client can find the matching row.

        :return: list of ``(number, line)`` for the lines with a component
        """
        self.ensure_one()
        return [(number, line) for number, line in enumerate(self.bom_line_ids, start=1)
                if line.product_id]

    def _get_structure_breakdown(self, numbered, missing):
        """Lines of each structure element, in the order of the catalog."""
        self.ensure_one()
        if not self.use_structure:
            return False
        lines_by_element = defaultdict(list)
        for number, line in numbered:
            if line.structure_id:
                lines_by_element[line.structure_id].append(number)
        elements = self.env['mrp.structure.element'].union(*lines_by_element).sorted()
        return {
            'total': len(numbered),
            'segments': [
                {**self._get_structure_element_values(element),
                 'count': len(lines_by_element[element]),
                 'lines': lines_by_element[element]}
                for element in elements
            ],
            'missing': {'count': len(missing), 'lines': missing},
        }

    @api.model
    def _get_structure_element_values(self, element):
        if not element:
            return False
        return {'id': element.id, 'name': element.display_name, 'color': element.color}

    def _get_structure_suggestions(self, products):
        """Structure element to propose for each component, learnt from the
        other bills of materials.

        The candidates are the elements already used for the component and
        still available in the product group of this BoM (an element can be
        shared by several product groups). The most used one wins, then the
        most recently set one.

        :param products: ``product.product`` records
        :return: dict ``{product id: mrp.structure.element}``
        """
        self.ensure_one()
        if not (products and self.use_structure and self.structure_product_id):
            return {}
        allowed = self.structure_product_id._get_structure_elements()
        domain = [
            ('product_id', 'in', products.ids),
            ('structure_id', 'in', allowed.ids),
        ]
        if self._origin.id:
            domain.append(('bom_id', '!=', self._origin.id))
        groups = self.env['mrp.bom.line']._read_group(
            domain, groupby=['product_id', 'structure_id'],
            aggregates=['__count', 'write_date:max'])
        best = {}
        for product, element, count, last_write in groups:
            rank = (count, last_write, -element.id)
            if product.id not in best or rank > best[product.id][0]:
                best[product.id] = (rank, element)
        return {product_id: element for product_id, (_rank, element) in best.items()}

    # ------------------------------------------------------------------
    # Onchanges: keep the header and the lines consistent
    # ------------------------------------------------------------------

    @api.onchange('structure_product_id')
    def _onchange_structure_product_id(self):
        if self.structure_product_id and not self.use_structure:
            self.use_structure = True
        return self._clear_line_structures()

    @api.onchange('use_structure')
    def _onchange_use_structure(self):
        if not self.use_structure:
            self.structure_product_id = False
            return self._clear_line_structures()

    @api.onchange('type')
    def _onchange_type_structure(self):
        if self.type != 'normal' and (self.use_structure or self.structure_product_id):
            self.use_structure = False
            self.structure_product_id = False
            return self._clear_line_structures()

    @api.onchange('product_tmpl_id')
    def _onchange_product_tmpl_id_structure(self):
        if self.use_structure and not self.structure_available:
            self.use_structure = False
            self.structure_product_id = False
            return self._clear_line_structures()

    def _clear_line_structures(self):
        """Clear the structure of every component line (onchange helper).

        :return: the standard onchange warning when at least one value was
            cleared, so the user knows "Discard" brings the values back.
        """
        lines = self.bom_line_ids.filtered('structure_id')
        if not lines:
            return None
        lines.structure_id = False
        if self._is_structure_reset_confirmed_by_dialog():
            # the web client already asked for a confirmation (see structure_confirm_fields.js)
            return None
        return {'warning': {
            'title': _("BoM Structure"),
            'message': _('Values in the "Structure" column have been cleared. '
                         'To restore them, click "Discard".'),
            'type': 'notification',
        }}

    @api.model
    def _is_structure_reset_confirmed_by_dialog(self):
        return str2bool(
            self.env['ir.config_parameter'].sudo().get_param(CONFIRM_RESET_PARAM) or 'False')

    # ------------------------------------------------------------------
    # Constraints and CRUD
    # ------------------------------------------------------------------

    @api.constrains('use_structure', 'structure_product_id', 'type')
    def _check_structure(self):
        for bom in self:
            if not bom.use_structure:
                if bom.structure_product_id:
                    raise ValidationError(_(
                        'The product group of the bill of materials "%s" can only be set '
                        'when "Structure" is enabled.', bom.display_name))
                continue
            if bom.type != 'normal':
                raise ValidationError(_(
                    'The structure can only be used on bills of materials of type '
                    '"Manufacture this product" ("%s").', bom.display_name))
            if not bom.structure_product_id:
                raise ValidationError(_(
                    'Set a product group on the bill of materials "%s": it is required '
                    'when "Structure" is enabled.', bom.display_name))
        # the product group may have changed: the lines must still match it
        self.bom_line_ids._check_structure_id()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._autoset_use_structure(vals)
        return super().create(vals_list)

    def write(self, vals):
        return super().write(self._autoset_use_structure(dict(vals)))

    @api.model
    def _autoset_use_structure(self, vals):
        """Same rule as the onchange, for imports and RPC calls: picking a product
        group enables the structure."""
        if vals.get('structure_product_id') and 'use_structure' not in vals:
            vals['use_structure'] = True
        return vals

    def _update_order_line_info(self, product_id, quantity, *, child_field=False, **kwargs):
        """Components added from the product catalog get their usual structure too."""
        if child_field != 'bom_line_ids':
            return super()._update_order_line_info(
                product_id, quantity, child_field=child_field, **kwargs)
        existing = self.bom_line_ids
        result = super()._update_order_line_info(
            product_id, quantity, child_field=child_field, **kwargs)
        new_lines = (self.bom_line_ids - existing).filtered(lambda line: not line.structure_id)
        if new_lines:
            element = self._get_structure_suggestions(new_lines.product_id).get(product_id)
            if element:
                new_lines.structure_id = element
        return result

    def _action_open_structure_boms(self, bom_ids, name):
        action = self.env['ir.actions.act_window']._for_xml_id('mrp.mrp_bom_form_action')
        action.update({
            'name': _("Bills of Materials: %s", name),
            'domain': [('id', 'in', list(bom_ids))],
            'context': {'active_test': False, 'create': False},
        })
        if len(bom_ids) == 1:
            action.update({'views': [(False, 'form')], 'res_id': next(iter(bom_ids))})
        return action
