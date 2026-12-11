from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged

from odoo.addons.zdc_mrp_bom_struct.models.mrp_bom import CONFIRM_RESET_PARAM

from .common import BomStructureCommon

ONCHANGE_LOGGER = 'odoo.tests.form.onchange'


@tagged('post_install', '-at_install')
class TestBomStructure(BomStructureCommon):

    # ------------------------------------------------------------------
    # Consistency of the lines with the product group
    # ------------------------------------------------------------------

    def test_line_element_must_belong_to_the_product_group(self):
        with self.assertRaisesRegex(ValidationError, 'does not belong to the product group'):
            self._create_bom(self.chair, structures=[self.metal, self.wood])
        bom = self._create_bom(self.chair, structures=[self.metal, False])
        with self.assertRaises(ValidationError):
            bom.bom_line_ids[1].structure_id = self.wood
        # an empty structure is not blocked, only wrong values are
        bom.bom_line_ids[1].structure_id = self.upholstery
        bom.bom_line_ids[1].structure_id = False

    def test_line_structure_requires_a_product_group(self):
        with self.assertRaisesRegex(ValidationError, 'has no product group'):
            self._create_bom(structures=[self.metal])

    def test_backend_does_not_silently_clear_wrong_lines(self):
        """Changing the product group outside the form keeps the lines: the
        constraint refuses the inconsistent result instead."""
        bom = self._create_bom(self.chair, structures=[self.plastic])
        with self.assertRaises(ValidationError):
            bom.structure_product_id = self.desk
        bom.bom_line_ids.structure_id = False
        bom.structure_product_id = self.desk

    # ------------------------------------------------------------------
    # Header fields
    # ------------------------------------------------------------------

    def test_product_group_is_required_when_structure_is_enabled(self):
        with self.assertRaisesRegex(ValidationError, 'required'):
            self._create_bom(use_structure=True)

    def test_product_group_enables_the_structure(self):
        bom = self._create_bom(self.chair)
        self.assertTrue(bom.use_structure)
        other = self._create_bom()
        self.assertFalse(other.use_structure)
        other.structure_product_id = self.desk
        self.assertTrue(other.use_structure)

    def test_structure_only_for_manufacturing_boms(self):
        with self.assertRaisesRegex(ValidationError, 'Manufacture this product'):
            self._create_bom(self.chair, type='phantom')

    def test_copy_keeps_the_structure(self):
        bom = self._create_bom(self.chair, structures=[self.metal, self.plastic])
        copy = bom.copy()
        self.assertEqual(copy.structure_product_id, self.chair)
        self.assertEqual(copy.bom_line_ids.structure_id, self.metal | self.plastic)

    def test_allowed_elements_depend_on_the_product_group(self):
        """Only the elements of the selected product group are offered."""
        bom = self._create_bom(self.chair)
        self.assertEqual(
            bom.structure_allowed_element_ids,
            self.metal | self.plastic | self.upholstery | self.consumables,
        )
        self.assertNotIn(self.wood, bom.structure_allowed_element_ids)
        self.assertFalse(self._create_bom().structure_allowed_element_ids)

    # ------------------------------------------------------------------
    # Form behaviour (onchanges)
    # ------------------------------------------------------------------

    def _bom_form(self, product_group=None, structures=()):
        bom_form = Form(self.env['mrp.bom'])
        bom_form.product_tmpl_id = self.finished.product_tmpl_id
        if product_group:
            bom_form.structure_product_id = product_group
        for component, element in zip(self.components, structures):
            with bom_form.bom_line_ids.new() as line:
                line.product_id = component
                if element:
                    line.structure_id = element
        return bom_form

    def test_form_product_group_enables_the_checkbox(self):
        """Picking a product group in the form enables "Structure"."""
        bom_form = self._bom_form()
        self.assertFalse(bom_form.use_structure)
        bom_form.structure_product_id = self.chair
        self.assertTrue(bom_form.use_structure)

    def test_form_change_product_group_clears_the_lines(self):
        """The lines are cleared and a notification is shown."""
        bom_form = self._bom_form(self.chair, [self.metal, self.plastic, False])
        with self.assertLogs(ONCHANGE_LOGGER, level='WARNING') as logs:
            bom_form.structure_product_id = self.desk
        self.assertIn('Discard', logs.output[0])
        self.assertTrue(bom_form.use_structure)
        for index in range(3):
            with bom_form.bom_line_ids.edit(index) as line:
                self.assertFalse(line.structure_id)
        bom = bom_form.save()
        self.assertEqual(bom.structure_product_id, self.desk)

    def test_form_uncheck_clears_product_group_and_lines(self):
        """Unchecking "Structure" clears the product group and the lines."""
        bom_form = self._bom_form(self.chair, [self.metal])
        with self.assertLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.use_structure = False
        self.assertFalse(bom_form.structure_product_id)
        with bom_form.bom_line_ids.edit(0) as line:
            self.assertFalse(line.structure_id)
        bom = bom_form.save()
        self.assertFalse(bom.bom_line_ids.structure_id)

    def test_form_kit_type_clears_the_structure(self):
        """Switching to "Kit" behaves like unchecking "Structure"."""
        bom_form = self._bom_form(self.chair, [self.metal])
        with self.assertLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.type = 'phantom'
        self.assertFalse(bom_form.use_structure)
        self.assertFalse(bom_form.structure_product_id)
        bom = bom_form.save()
        self.assertEqual(bom.type, 'phantom')
        self.assertFalse(bom.bom_line_ids.structure_id)

    def test_form_no_notification_when_nothing_is_cleared(self):
        bom_form = self._bom_form(self.chair, [False, False])
        with self.assertNoLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.structure_product_id = self.desk
            bom_form.use_structure = False

    def test_form_no_notification_in_dialog_mode(self):
        """Dialog mode: the web client confirms, the server stays silent."""
        self.env['ir.config_parameter'].sudo().set_param(CONFIRM_RESET_PARAM, True)
        bom_form = self._bom_form(self.chair, [self.metal])
        self.assertTrue(bom_form.structure_confirm_reset)
        with self.assertNoLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.structure_product_id = self.desk
        with bom_form.bom_line_ids.edit(0) as line:
            self.assertFalse(line.structure_id)

    def _restrict_structure_to_selected_products(self):
        group = self.env.ref('zdc_mrp_bom_struct.group_bom_structure_by_product')
        self.env.ref('base.group_user')._apply_group(group)

    def test_form_structure_restricted_to_selected_products(self):
        """With the feature enabled, only flagged products use the structure."""
        self._restrict_structure_to_selected_products()
        bom_form = self._bom_form()
        self.assertFalse(bom_form.structure_available)
        self.finished.use_bom_structure = True
        bom_form = self._bom_form(self.chair, [self.metal])
        self.assertTrue(bom_form.structure_available)
        # Switching to a product without the option drops the structure. The
        # product field has no confirmation dialog: the notification is shown
        # even in dialog mode.
        self.env['ir.config_parameter'].sudo().set_param(CONFIRM_RESET_PARAM, True)
        other = self.env['product.product'].create({'name': 'Stool', 'type': 'consu'})
        with self.assertLogs(ONCHANGE_LOGGER, level='WARNING') as logs:
            bom_form.product_tmpl_id = other.product_tmpl_id
        self.assertIn('Discard', logs.output[0])
        self.assertFalse(bom_form.structure_available)
        self.assertFalse(bom_form.use_structure)
        with bom_form.bom_line_ids.edit(0) as line:
            self.assertFalse(line.structure_id)

    def test_form_restricted_structure_can_be_turned_off(self):
        """A BoM using the structure while its product is not allowed anymore:
        the values cleared in the form are saved, although the fields become
        read-only."""
        self.finished.use_bom_structure = True
        bom = self._create_bom(self.chair, structures=[self.metal])
        self._restrict_structure_to_selected_products()
        self.finished.use_bom_structure = False
        bom_form = Form(bom)
        self.assertFalse(bom_form.structure_available)
        with self.assertLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.use_structure = False
        bom_form.save()
        self.assertFalse(bom.use_structure)
        self.assertFalse(bom.structure_product_id)
        self.assertFalse(bom.bom_line_ids.structure_id)

        # same when the product of a BoM is replaced by a product without the option
        self.finished.use_bom_structure = True
        bom.write({
            'structure_product_id': self.chair.id,
            'bom_line_ids': [Command.update(bom.bom_line_ids.id, {'structure_id': self.metal.id})],
        })
        other = self.env['product.product'].create({'name': 'Stool', 'type': 'consu'})
        bom_form = Form(bom)
        with self.assertLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.product_tmpl_id = other.product_tmpl_id
        bom_form.save()
        self.assertEqual(bom.product_tmpl_id, other.product_tmpl_id)
        self.assertFalse(bom.use_structure)
        self.assertFalse(bom.structure_product_id)
        self.assertFalse(bom.bom_line_ids.structure_id)

    def test_restriction_to_selected_products_is_checked_on_save(self):
        """The restriction does not depend on the form: imports and RPC calls are checked."""
        self._restrict_structure_to_selected_products()
        with self.assertRaisesRegex(ValidationError, 'restricted to selected products'):
            self._create_bom(self.chair, structures=[self.metal])
        self.finished.use_bom_structure = True
        bom = self._create_bom(self.chair, structures=[self.metal])
        other = self.env['product.product'].create({'name': 'Stool', 'type': 'consu'})
        with self.assertRaisesRegex(ValidationError, 'Stool'):
            bom.product_tmpl_id = other.product_tmpl_id
        # once the option is removed from the product, the structure can still be disabled
        self.finished.use_bom_structure = False
        bom.write({
            'use_structure': False,
            'structure_product_id': False,
            'bom_line_ids': [Command.update(line.id, {'structure_id': False}) for line in bom.bom_line_ids],
        })
        self.assertFalse(bom.use_structure)
        # ... but not enabled again
        with self.assertRaisesRegex(ValidationError, 'restricted to selected products'):
            bom.structure_product_id = self.chair

    def test_restriction_keeps_the_boms_already_using_the_structure(self):
        """A BoM using the structure before the restriction keeps it: it can be
        edited and re-imported; its copies are new BoMs, without the structure."""
        bom = self._create_bom(self.chair, structures=[self.metal, self.plastic], code='OLD')
        self._restrict_structure_to_selected_products()
        self.assertFalse(bom.structure_available)

        # re-import of an export of the BoM (its product included)
        result = self.env['mrp.bom'].load(
            ['.id', 'product_tmpl_id/.id', 'code'],
            [[str(bom.id), str(bom.product_tmpl_id.id), 'IMPORTED']])
        self.assertFalse(result['messages'])
        self.assertEqual(bom.code, 'IMPORTED')
        bom.write({'product_qty': 2, 'type': 'normal'})
        self.assertTrue(bom.use_structure)
        self.assertEqual(bom.bom_line_ids.structure_id, self.metal | self.plastic)

        copy = bom.copy()
        self.assertFalse(copy.use_structure)
        self.assertFalse(copy.structure_product_id)
        self.assertEqual(len(copy.bom_line_ids), 2)
        self.assertFalse(copy.bom_line_ids.structure_id)
        # a copy for a product using the structure keeps it
        allowed = self.env['product.product'].create({
            'name': 'Stool', 'type': 'consu', 'use_bom_structure': True})
        copy = bom.copy({'product_tmpl_id': allowed.product_tmpl_id.id})
        self.assertEqual(copy.structure_product_id, self.chair)
        self.assertEqual(copy.bom_line_ids.structure_id, self.metal | self.plastic)

    # ------------------------------------------------------------------
    # Incomplete lines
    # ------------------------------------------------------------------

    def test_missing_structure_statistics(self):
        """An incomplete BoM is saved and its empty line is reported."""
        bom = self._create_bom(self.chair, structures=[
            self.metal, self.plastic, self.upholstery, self.consumables, False,
        ])
        self.assertEqual(bom.structure_missing_count, 1)
        self.assertEqual(bom.structure_filled_count, 4)
        self.assertAlmostEqual(bom.structure_progress, 80.0)
        self.assertEqual(len(bom.structure_issues), 1)
        issue = bom.structure_issues[0]
        self.assertEqual(issue['line'], 5)
        self.assertIn('Component 5', issue['message'])

        bom.bom_line_ids[4].structure_id = self.metal
        self.assertEqual(bom.structure_missing_count, 0)
        self.assertFalse(bom.structure_issues)
        self.assertAlmostEqual(bom.structure_progress, 100.0)

    def test_incomplete_structure_filter(self):
        complete = self._create_bom(self.chair, structures=[self.metal])
        incomplete = self._create_bom(self.chair, structures=[self.metal, False])
        without_structure = self._create_bom(structures=[False])
        search_view = self.env.ref('zdc_mrp_bom_struct.view_mrp_bom_filter_inherit_structure')
        self.assertIn('incomplete_structure', search_view.arch)
        boms = self.env['mrp.bom'].search([
            ('id', 'in', (complete | incomplete | without_structure).ids),
            ('use_structure', '=', True),
            ('bom_line_ids', 'any', [('structure_id', '=', False)]),
        ])
        self.assertEqual(boms, incomplete)

    # ------------------------------------------------------------------
    # Standard export / import
    # ------------------------------------------------------------------

    def test_standard_export_contains_the_structure(self):
        bom = self._create_bom(self.chair, structures=[self.metal, False], code='CHAIR-01')
        self.assertTrue(self.env['mrp.bom.line']._fields['structure_id'].exportable)
        # technical helper fields are kept out of the export dialog
        bom_fields = self.env['mrp.bom']._fields
        for name in ('structure_available', 'structure_confirm_reset',
                     'structure_allowed_element_ids', 'structure_issues'):
            self.assertFalse(bom_fields[name].exportable, name)
        rows = bom.export_data([
            'code', 'product_qty', 'bom_line_ids/product_id', 'bom_line_ids/product_qty',
            'bom_line_ids/product_uom_id', 'bom_line_ids/structure_id',
        ])['datas']
        self.assertEqual(rows[0][0], 'CHAIR-01')
        self.assertEqual(rows[0][5], 'Metal parts')
        self.assertEqual(rows[1][2], 'Component 2')
        self.assertFalse(rows[1][5])

    def test_import_checks_the_product_group(self):
        """The standard import resolves the element by name and checks it."""
        fields = [
            'product_tmpl_id', 'product_qty', 'structure_product_id',
            'bom_line_ids/product_id', 'bom_line_ids/product_qty', 'bom_line_ids/structure_id',
        ]
        result = self.env['mrp.bom'].load(fields, [
            ['Chair Comfort', '1', 'Office chair', 'Component 1', '2', 'Metal parts'],
            ['', '', '', 'Component 2', '1', 'Upholstery'],
            ['', '', '', 'Component 3', '1', ''],
        ])
        self.assertFalse(result['messages'], result['messages'])
        bom = self.env['mrp.bom'].browse(result['ids'])
        self.assertTrue(bom.use_structure)
        self.assertEqual(bom.bom_line_ids.mapped('structure_id'), self.metal | self.upholstery)
        self.assertEqual(bom.structure_missing_count, 1)

        result = self.env['mrp.bom'].load(fields, [
            ['Chair Comfort', '1', 'Office chair', 'Component 1', '2', 'Wooden parts'],
        ])
        self.assertFalse(result['ids'])
        self.assertIn('does not belong to the product group', result['messages'][0]['message'])

    def test_line_order_follows_the_form(self):
        """The banner numbers the lines in the order of the components tab."""
        bom = self._create_bom(self.chair, structures=[self.metal, False])
        bom.bom_line_ids[0].sequence = 10
        bom.invalidate_recordset(['bom_line_ids'])
        self.assertEqual(bom.structure_issues[0]['line'], 1)
        self.assertEqual(bom.bom_line_ids[0].product_id, self.components[1])

    def test_lines_are_identified_by_a_key(self):
        """Each entry carries the key of its line: the web client finds the line
        with it, whatever the page or the sorting of the list."""
        bom = self._create_bom(self.chair, structures=[self.metal, False])
        saved_line = bom.bom_line_ids.filtered(lambda line: not line.structure_id)
        self.assertEqual(bom.structure_issues[0]['key'], saved_line.id)
        self.assertEqual(bom.structure_breakdown['missing']['keys'], [saved_line.id])

        # in the form: the unsaved lines are identified by their virtual id
        bom_form = Form(bom)
        with bom_form.bom_line_ids.new() as line:
            line.product_id = self.components[2]
        first, second = bom_form.structure_issues
        self.assertEqual((first['line'], first['key']), (2, saved_line.id))
        self.assertEqual(second['line'], 3)
        self.assertTrue(second['key'].startswith('virtual_'), second['key'])
        # a line moved up in the form (unsaved sequence) is numbered accordingly
        with bom_form.bom_line_ids.edit(2) as line:
            line.sequence = -1
        self.assertEqual(
            [(issue['line'], issue['key'] == saved_line.id) for issue in bom_form.structure_issues],
            [(1, False), (3, True)])
