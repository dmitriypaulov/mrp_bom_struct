from collections import defaultdict

from odoo import Command, _, api, fields, models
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
        for bom in self:
            bom.structure_available = self._is_structure_available_for(bom.product_tmpl_id)

    @api.model
    def _is_structure_available_for(self, product_tmpl):
        """Whether a BoM of the given product can use the structure: always,
        unless it is restricted to the products with "Use Structure in BoM"."""
        restricted = self.env.user.has_group('zdc_mrp_bom_struct.group_bom_structure_by_product')
        return not restricted or product_tmpl.use_bom_structure

    def _compute_structure_confirm_reset(self):
        self.structure_confirm_reset = self._is_structure_reset_confirmed_by_dialog()

    @api.depends('structure_product_id.element_ids')
    def _compute_structure_allowed_element_ids(self):
        for bom in self:
            bom.structure_allowed_element_ids = bom.structure_product_id._get_structure_elements()

    @api.depends('use_structure', 'bom_line_ids.sequence', 'bom_line_ids.product_id',
                 'bom_line_ids.structure_id', 'bom_line_ids.structure_id.color')
    def _compute_structure_stats(self):
        for bom in self:
            numbered = bom._get_numbered_component_lines()
            missing = [entry for entry in numbered if not entry[2].structure_id]
            if not bom.use_structure:
                missing = []
            bom.structure_filled_count = len(bom.bom_line_ids.filtered('structure_id'))
            bom.structure_missing_count = len(missing)
            bom.structure_progress = (
                100.0 * (len(numbered) - len(missing)) / len(numbered)
                if bom.use_structure and numbered else 0.0
            )
            bom.structure_breakdown = bom._get_structure_breakdown(numbered, missing)

    @api.depends('use_structure', 'structure_product_id', 'bom_line_ids.sequence',
                 'bom_line_ids.product_id', 'bom_line_ids.structure_id')
    def _compute_structure_issues(self):
        for bom in self:
            if not bom.use_structure:
                bom.structure_issues = []
                continue
            missing = [entry for entry in bom._get_numbered_component_lines()
                       if not entry[2].structure_id]
            suggestions = bom._get_structure_suggestions(
                self.env['product.product'].union(*(line.product_id for _number, _key, line in missing)))
            bom.structure_issues = [
                {
                    'line': number,
                    'key': key,
                    'product_id': line.product_id.id,
                    'component': line.product_id.display_name,
                    'message': _(
                        'Line No. %(line)s, component [%(component)s] has no value '
                        'in the "Structure" column.',
                        line=number, component=line.product_id.display_name),
                    'suggestion': self._get_structure_element_values(
                        suggestions.get(line.product_id.id)),
                }
                for number, key, line in missing
            ]

    def _get_numbered_component_lines(self):
        """Component lines with their number and their key in the form.

        The number is the position of the line in the form: the lines are
        sorted by sequence, like the list of the form, empty lines included.
        The key identifies the line on the web client, whatever the page or
        the sorting of the list: the id of a saved line or, during an
        onchange, the virtual id the client gave to a new line.

        :return: list of ``(number, key, line)`` for the lines with a component
        """
        self.ensure_one()
        lines = self.bom_line_ids.sorted(lambda line: line.sequence)
        return [(number, self._get_line_key(line), line)
                for number, line in enumerate(lines, start=1) if line.product_id]

    @api.model
    def _get_line_key(self, line):
        line_id = line.id
        if isinstance(line_id, int):
            return line_id
        # new record of an onchange: id of the saved line or reference given by the client
        return line_id.origin or line_id.ref or False

    def _get_structure_breakdown(self, numbered, missing):
        """Lines of each structure element, in the order of the catalog."""
        self.ensure_one()
        if not self.use_structure:
            return False
        lines_by_element = defaultdict(list)
        for number, key, line in numbered:
            if line.structure_id:
                lines_by_element[line.structure_id].append((number, key))
        elements = self.env['mrp.structure.element'].union(*lines_by_element).sorted()
        return {
            'total': len(numbered),
            'segments': [
                {**self._get_structure_element_values(element),
                 **self._get_breakdown_lines(lines_by_element[element])}
                for element in elements
            ],
            'missing': self._get_breakdown_lines([(number, key) for number, key, _line in missing]),
        }

    @api.model
    def _get_breakdown_lines(self, entries):
        return {
            'count': len(entries),
            'lines': [number for number, _key in entries],
            'keys': [key for _number, key in entries],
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
            # the product field does not ask for a confirmation: always notify
            return self._clear_line_structures(confirmed=False)

    def _clear_line_structures(self, confirmed=None):
        """Clear the structure of every component line (onchange helper).

        :param confirmed: whether the web client already asked for a
            confirmation; by default, when the confirmation dialog is enabled
            (the header fields using the widgets of structure_confirm_fields.js)
        :return: the standard onchange warning when at least one value was
            cleared without confirmation, so the user knows "Discard" brings
            the values back.
        """
        lines = self.bom_line_ids.filtered('structure_id')
        if not lines:
            return None
        lines.structure_id = False
        if confirmed is None:
            confirmed = self._is_structure_reset_confirmed_by_dialog()
        if confirmed:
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

    def _check_structure_restriction(self):
        """The restriction to selected products applies when a BoM starts using
        the structure: created with it, enabled, or moved to another product.
        BoMs already using it when the restriction was enabled, or when the
        option was removed from their product, keep it (and can still be
        edited, re-imported or have their structure turned off)."""
        for bom in self:
            if bom.use_structure and not bom.structure_available:
                raise ValidationError(_(
                    'The structure is restricted to selected products: enable "Use Structure '
                    'in BoM" on the product "%(product)s" to use it in the bill of materials '
                    '"%(bom)s".',
                    product=bom.product_tmpl_id.display_name,
                    bom=bom.display_name))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._autoset_use_structure(vals)
        boms = super().create(vals_list)
        boms._check_structure_restriction()
        return boms

    def write(self, vals):
        vals = self._autoset_use_structure(dict(vals))
        starting = self.browse()
        if vals.get('use_structure'):
            starting |= self.filtered(lambda bom: not bom.use_structure)
        if 'product_tmpl_id' in vals:
            starting |= self.filtered(lambda bom: bom.product_tmpl_id.id != vals['product_tmpl_id'])
        result = super().write(vals)
        starting._check_structure_restriction()
        return result

    def copy_data(self, default=None):
        """A copy is a new BoM: it does not get a structure its product is not
        allowed to use (see _check_structure_restriction)."""
        vals_list = super().copy_data(default=default)
        for vals in vals_list:
            product = self.env['product.template'].browse(vals.get('product_tmpl_id'))
            if vals.get('use_structure') and not self._is_structure_available_for(product):
                vals.update(use_structure=False, structure_product_id=False)
                for command in vals.get('bom_line_ids', []):
                    if command[0] == Command.CREATE:
                        command[2]['structure_id'] = False
        return vals_list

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
