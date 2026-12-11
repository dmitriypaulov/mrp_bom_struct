from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import BomStructureCommon


@tagged('post_install', '-at_install')
class TestStructureCatalog(BomStructureCommon):

    def test_shared_element_is_a_single_record(self):
        """An element shared by two product groups is one record."""
        self.assertEqual(self.metal.product_ids, self.chair | self.desk)
        self.assertEqual(self.consumables.product_ids, self.chair | self.desk)
        self.assertEqual(self.wood.product_ids, self.desk)
        # both sides of the many2many use the same relation table
        self.assertEqual(
            self.env['mrp.structure.product']._fields['element_ids'].relation,
            self.env['mrp.structure.element']._fields['product_ids'].relation,
        )

    def test_element_names_are_unique_per_level(self):
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env['mrp.structure.element'].create({'name': 'metal PARTS'})
        # the same name is allowed under another parent
        frame = self.env['mrp.structure.element'].create({'name': 'Frame', 'parent_id': self.metal.id})
        self.env['mrp.structure.element'].create({'name': 'Frame', 'parent_id': self.plastic.id})
        self.assertEqual(frame.complete_name, 'Metal parts / Frame')

    def test_product_group_names_are_unique(self):
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env['mrp.structure.product'].create({'name': 'Office Chair'})

    def test_sub_elements_follow_their_parent(self):
        """A sub-element is available for the product groups of its parent."""
        frame = self.env['mrp.structure.element'].create({'name': 'Frame', 'parent_id': self.metal.id})
        screws = self.env['mrp.structure.element'].create({'name': 'Screws', 'parent_id': frame.id})
        self.assertEqual(screws.complete_name, 'Metal parts / Frame / Screws')
        self.assertIn(screws, self.chair._get_structure_elements())
        self.assertIn(screws, self.desk._get_structure_elements())
        self.assertNotIn(frame, (self.env['mrp.structure.product'].create({
            'name': 'Wardrobe', 'element_ids': [Command.set(self.wood.ids)],
        }))._get_structure_elements())
        # a third level is selected in a BoM line like any other element
        bom = self._create_bom(self.chair, structures=[screws])
        self.assertEqual(bom.bom_line_ids.structure_id, screws)

    def test_no_recursive_structure(self):
        frame = self.env['mrp.structure.element'].create({'name': 'Frame', 'parent_id': self.metal.id})
        # detected by the parent store (UserError) or by the constraint (ValidationError)
        with self.assertRaises(UserError):
            self.metal.parent_id = frame

    def test_unlink_used_values_is_blocked(self):
        """Used values cannot be deleted, archived BoMs included."""
        bom = self._create_bom(self.chair, structures=[self.metal])
        bom.action_archive()
        self.assertFalse(bom.active)
        with self.assertRaisesRegex(UserError, 'archive it instead'):
            self.metal.unlink()
        with self.assertRaisesRegex(UserError, 'archive it instead'):
            self.chair.unlink()
        # unused values are deleted as usual
        self.wood.unlink()
        self.assertFalse(self.wood.exists())
        self.env['mrp.structure.product'].create({'name': 'Unused'}).unlink()

    def test_unlink_is_restricted_by_the_database(self):
        """``ondelete='restrict'`` is the safety net behind the friendly message."""
        self._create_bom(self.chair, structures=[self.metal])
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env.cr.execute('DELETE FROM mrp_structure_element WHERE id = %s', [self.metal.id])

    def test_unlink_element_with_children_is_blocked(self):
        self.env['mrp.structure.element'].create({'name': 'Frame', 'parent_id': self.wood.id})
        with self.assertRaisesRegex(UserError, 'sub-elements'):
            self.wood.unlink()

    def test_archived_element_stays_on_lines_but_is_not_offered(self):
        """Archiving is always allowed."""
        bom = self._create_bom(self.chair, structures=[self.metal, self.plastic])
        self.metal.action_archive()
        self.assertEqual(bom.bom_line_ids[0].structure_id, self.metal)
        self.assertNotIn(self.metal, bom.structure_allowed_element_ids)
        self.assertNotIn(
            self.metal.id,
            [element_id for element_id, _name in self.env['mrp.structure.element'].name_search('Metal')],
        )
        # the archived value remains valid on the existing line
        bom.bom_line_ids[0].product_qty = 2
        bom.bom_line_ids._check_structure_id()

    def test_element_cannot_leave_a_product_group_using_it(self):
        self._create_bom(self.chair, structures=[self.plastic])
        with self.assertRaises(ValidationError):
            self.chair.element_ids = [Command.unlink(self.plastic.id)]
        with self.assertRaises(ValidationError):
            self.plastic.product_ids = [Command.unlink(self.chair.id)]
        # elements not used by the BoMs of the group can leave it
        self.chair.element_ids = [Command.unlink(self.upholstery.id)]
        self.assertNotIn(self.upholstery, self.chair.element_ids)

    def test_parent_cannot_leave_a_product_group_used_by_archived_children(self):
        """The check follows the tree, archived sub-elements included."""
        frame = self.env['mrp.structure.element'].create({'name': 'Frame', 'parent_id': self.plastic.id})
        self._create_bom(self.chair, structures=[frame])
        frame.action_archive()
        with self.assertRaises(ValidationError):
            self.plastic.product_ids = [Command.unlink(self.chair.id)]

    def test_usage_counters(self):
        bom = self._create_bom(self.chair, structures=[self.metal, self.metal])
        bom.copy()
        self.assertEqual(self.metal.bom_count, 2)
        self.assertEqual(self.chair.bom_count, 2)
        self.assertEqual(self.desk.bom_count, 0)
        action = self.metal.action_open_boms()
        self.assertEqual(action['res_model'], 'mrp.bom')
