from odoo import Command
from odoo.tests import Form, tagged

from .common import BomStructureCommon


@tagged('post_install', '-at_install')
class TestStructureSuggestions(BomStructureCommon):
    """Structure proposed from the other BoMs, and the segmented bar data."""

    @classmethod
    def _bom_with_lines(cls, product_group, lines):
        """:param lines: ``(component, element or False)`` per line"""
        return cls.env['mrp.bom'].create({
            'product_tmpl_id': cls.finished.product_tmpl_id.id,
            'type': 'normal',
            'structure_product_id': product_group.id,
            'bom_line_ids': [
                Command.create({
                    'product_id': component.id,
                    'product_qty': 1,
                    'structure_id': element.id if element else False,
                })
                for component, element in lines
            ],
        })

    def test_most_used_element_wins(self):
        frame = self.components[0]
        self._bom_with_lines(self.chair, [(frame, self.metal)])
        self._bom_with_lines(self.chair, [(frame, self.plastic)])
        self._bom_with_lines(self.chair, [(frame, self.plastic)])
        bom = self._bom_with_lines(self.chair, [(frame, False)])
        self.assertEqual(bom._get_structure_suggestions(frame), {frame.id: self.plastic})

    def test_most_recent_element_wins_a_tie(self):
        frame = self.components[0]
        old = self._bom_with_lines(self.chair, [(frame, self.metal)])
        self._bom_with_lines(self.chair, [(frame, self.plastic)])
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE mrp_bom_line SET write_date = write_date - interval '1 day' WHERE id = %s",
            [old.bom_line_ids.id])
        self.env.invalidate_all()
        bom = self._bom_with_lines(self.chair, [(frame, False)])
        self.assertEqual(bom._get_structure_suggestions(frame), {frame.id: self.plastic})

    def test_elements_shared_with_another_product_group(self):
        """History of a desk is used for a chair, for the elements they share only."""
        frame, top = self.components[:2]
        self._bom_with_lines(self.desk, [(frame, self.metal), (top, self.wood)])
        bom = self._bom_with_lines(self.chair, [(frame, False), (top, False)])
        self.assertEqual(bom._get_structure_suggestions(frame | top), {frame.id: self.metal})

    def test_own_lines_and_archived_elements_are_ignored(self):
        frame, fabric = self.components[:2]
        bom = self._bom_with_lines(self.chair, [(frame, self.metal), (fabric, False)])
        self.assertFalse(bom._get_structure_suggestions(frame))

        self._bom_with_lines(self.chair, [(fabric, self.upholstery)])
        self.assertEqual(bom._get_structure_suggestions(fabric), {fabric.id: self.upholstery})
        self.upholstery.action_archive()
        self.assertFalse(bom._get_structure_suggestions(fabric))

    def test_form_proposes_the_structure_of_a_new_component(self):
        frame, fabric = self.components[:2]
        self._bom_with_lines(self.chair, [(frame, self.metal)])

        bom_form = Form(self.env['mrp.bom'])
        bom_form.product_tmpl_id = self.finished.product_tmpl_id
        with bom_form.bom_line_ids.new() as line:
            line.product_id = frame
            # no structure on the BoM: nothing is proposed
            self.assertFalse(line.structure_id)
        bom_form.structure_product_id = self.chair
        with bom_form.bom_line_ids.new() as line:
            line.product_id = frame
            self.assertEqual(line.structure_id, self.metal)
        with bom_form.bom_line_ids.new() as line:
            line.product_id = fabric
            self.assertFalse(line.structure_id, "no history: no proposal")
        bom = bom_form.save()
        self.assertEqual(bom.bom_line_ids.mapped('structure_id'), self.metal)

    def test_banner_entries_carry_the_suggestion(self):
        frame, fabric, screw = self.components[:3]
        self._bom_with_lines(self.chair, [(frame, self.metal)])
        bom = self._bom_with_lines(self.chair, [(frame, False), (fabric, False), (screw, self.consumables)])
        first, second = bom.structure_issues
        self.assertEqual((first['line'], first['product_id']), (1, frame.id))
        self.assertEqual(first['suggestion'], {
            'id': self.metal.id, 'name': self.metal.display_name, 'color': self.metal.color,
        })
        self.assertEqual(second['line'], 2)
        self.assertFalse(second['suggestion'])

    def test_breakdown_of_the_lines_by_element(self):
        components = self.components
        bom = self._bom_with_lines(self.chair, [
            (components[0], self.upholstery),
            (components[1], False),
            (components[2], self.metal),
            (components[3], self.upholstery),
        ])
        breakdown = bom.structure_breakdown
        self.assertEqual(breakdown['total'], 4)
        # segments in the order of the catalog, with the numbers of their lines
        self.assertEqual(
            [(segment['id'], segment['count'], segment['lines']) for segment in breakdown['segments']],
            [(self.metal.id, 1, [3]), (self.upholstery.id, 2, [1, 4])])
        self.assertEqual(breakdown['missing'], {
            'count': 1, 'lines': [2], 'keys': [bom.bom_line_ids[1].id],
        })
        self.assertEqual(breakdown['segments'][1]['keys'], (bom.bom_line_ids[0] | bom.bom_line_ids[3]).ids)

        bom.bom_line_ids.structure_id = False
        bom.write({'use_structure': False, 'structure_product_id': False})
        self.assertFalse(bom.structure_breakdown)

    def test_catalog_lines_get_the_usual_structure(self):
        frame = self.components[0]
        self._bom_with_lines(self.chair, [(frame, self.metal)])
        bom = self._bom_with_lines(self.chair, [])
        bom._update_order_line_info(frame.id, 2, child_field='bom_line_ids')
        self.assertEqual(bom.bom_line_ids.structure_id, self.metal)
        self.assertEqual(bom.bom_line_ids.product_qty, 2)

        # a later change of the quantity keeps the value chosen by the user
        bom.bom_line_ids.structure_id = self.plastic
        bom._update_order_line_info(frame.id, 3, child_field='bom_line_ids')
        self.assertEqual(bom.bom_line_ids.structure_id, self.plastic)
