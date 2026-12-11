from datetime import datetime, timedelta

from odoo.exceptions import ValidationError
from odoo.tests import freeze_time, tagged
from odoo.tools import mute_logger

from .common import PresenterCommon

NOW = datetime(2026, 1, 10, 12, 0)


@tagged('post_install', '-at_install')
class TestPresenterRules(PresenterCommon):

    def _tour_as_user(self, tour=None):
        return (tour or self.tour).with_user(self.user)

    def test_never_taken_tour_is_suggested(self):
        self.assertEqual(self._suggested_ids(), [self.tour.id])
        values = self.env['dp.presenter.tour'].with_user(self.user)._get_suggested_tours()[0]
        self.assertEqual(values['model'], 'res.partner')
        self.assertFalse(values['action_id'])

    def test_completed_tour_comes_back_after_the_interval(self):
        with freeze_time(NOW):
            self._tour_as_user().presenter_done()
            self.assertEqual(self._suggested_ids(), [])
        with freeze_time(NOW + timedelta(days=29)):
            self.assertEqual(self._suggested_ids(), [])
        with freeze_time(NOW + timedelta(days=31)):
            self.assertEqual(self._suggested_ids(), [self.tour.id])

    def test_interval_is_set_per_tour(self):
        self.tour.suggest_interval = 7
        with freeze_time(NOW):
            self._tour_as_user().presenter_done()
        with freeze_time(NOW + timedelta(days=8)):
            self.assertEqual(self._suggested_ids(), [self.tour.id])
        with self.assertRaises(Exception), self.cr.savepoint(), mute_logger('odoo.sql_db'):
            self.tour.suggest_interval = 0
            self.tour.flush_recordset()

    def test_declining_postpones_the_suggestion(self):
        with freeze_time(NOW):
            self._tour_as_user().presenter_answer(False)
            self.assertEqual(self._suggested_ids(), [])
        with freeze_time(NOW + timedelta(days=31)):
            self.assertEqual(self._suggested_ids(), [self.tour.id])

    def test_abandoning_counts_as_declining(self):
        with freeze_time(NOW):
            self._tour_as_user().presenter_answer(True)
            self.assertEqual(self._suggested_ids(), [self.tour.id],
                             "accepting alone does not hide the tour, it is not completed yet")
            self._tour_as_user().presenter_abandon()
            self.assertEqual(self._suggested_ids(), [])
        with freeze_time(NOW + timedelta(days=31)):
            self.assertEqual(self._suggested_ids(), [self.tour.id])

    def test_dont_ask_again(self):
        with freeze_time(NOW):
            self._tour_as_user().presenter_answer(False, never_ask=True)
        with freeze_time(NOW + timedelta(days=400)):
            self.assertEqual(self._suggested_ids(), [])
            # still available from the user menu
            tours = self.env['dp.presenter.tour'].with_user(self.user).get_user_tours()['tours']
            self.assertEqual([(tour['id'], tour['never_ask']) for tour in tours], [(self.tour.id, True)])
            self._tour_as_user().presenter_suggest_again()
            self.assertEqual(self._suggested_ids(), [self.tour.id])

    def test_accepting_with_dont_ask_again(self):
        """The tour runs, but is never suggested again, even if abandoned."""
        self._tour_as_user().presenter_answer(True, never_ask=True)
        self._tour_as_user().presenter_abandon()
        with freeze_time(datetime.now() + timedelta(days=400)):
            self.assertEqual(self._suggested_ids(), [])

    def test_answers_are_per_user_and_per_tour(self):
        other_tour = self._create_tour('Other tour', trigger_model_id=self.partner_model.id)
        other_user = self.user.copy({'login': 'presenter_other'})
        self._tour_as_user().presenter_answer(False, never_ask=True)
        self.assertEqual(self._suggested_ids(), [other_tour.id])
        self.assertEqual(self._suggested_ids(other_user), [self.tour.id, other_tour.id])

    def test_completion_is_counted(self):
        self._tour_as_user().presenter_done()
        self._tour_as_user().presenter_done()
        state = self.tour.user_state_ids
        self.assertEqual(state.user_id, self.user)
        self.assertEqual(state.done_count, 2)
        self.assertEqual(self.tour.completed_count, 1)

    def test_hidden_suggestions(self):
        self.env['res.config.settings'].create({'dp_presenter_hide_suggestions': True}).execute()
        self.assertEqual(self._suggested_ids(), [])
        user_tours = self.env['dp.presenter.tour'].with_user(self.user).get_user_tours()
        self.assertTrue(user_tours['suggestions_hidden'])
        self.assertEqual([tour['id'] for tour in user_tours['tours']], [self.tour.id])

    def test_user_tours_count_visible_steps(self):
        """The dialog counts the steps as the player does: "Open an Action"
        steps only change the page."""
        self.tour.step_ids = [(0, 0, {
            'name': 'Open the contacts', 'step_type': 'action',
            'action_id': self.env.ref('base.action_partner_form').id,
        })]
        self.assertEqual(self.tour.step_count, 2)
        tours = self.env['dp.presenter.tour'].with_user(self.user).get_user_tours()['tours']
        self.assertEqual(tours[0]['step_count'], 1)

    def test_tours_not_suggested(self):
        archived = self._create_tour('Archived', trigger_model_id=self.partner_model.id, active=False)
        without_steps = self._create_tour('No steps', trigger_model_id=self.partner_model.id)
        without_steps.step_ids.unlink()
        manual = self._create_tour('Manual only')
        self.assertEqual(self._suggested_ids(), [self.tour.id])
        tours = self.env['dp.presenter.tour'].with_user(self.user).get_user_tours()['tours']
        self.assertEqual([tour['id'] for tour in tours], [self.tour.id, manual.id])
        self.assertNotIn(archived.id, [tour['id'] for tour in tours])

    def test_trigger_values(self):
        action = self.env.ref('base.action_partner_form')
        self.tour.write({
            'trigger_action_id': action.id,
            'trigger_view_type': 'kanban',
            'trigger_selector': '.o_kanban_view',
        })
        values = self.env['dp.presenter.tour'].with_user(self.user)._get_suggested_tours()[0]
        self.assertEqual(values, {
            'id': self.tour.id,
            'name': 'Contacts tour',
            'action_id': action.id,
            'model': 'res.partner',
            'view_type': 'kanban',
            'selector': '.o_kanban_view',
        })

    def test_tour_data(self):
        self.tour.step_ids = [(0, 0, {
            'step_type': 'fill', 'selector': 'input', 'value': 'Azure', 'sequence': 20,
        })]
        data = self._tour_as_user().get_tour_data()
        self.assertEqual(data['name'], 'Contacts tour')
        self.assertIn('Well done!', data['finish_message'])
        self.assertEqual([(step['type'], step['title'], step['value']) for step in data['steps']],
                         [('info', 'Welcome', ''), ('fill', '', 'Azure')])

    def test_done_condition_only_for_interactive_steps(self):
        """A "done" condition left on a step that does not wait for the user
        (e.g. after a change of its type) must not skip it."""
        self.tour.step_ids.write({'done_selector': '.o_form_view', 'done_text': 'Saved'})
        self.tour.step_ids = [(0, 0, {
            'step_type': 'click', 'selector': 'button', 'sequence': 20,
            'done_selector': '.o_form_saved', 'done_text': 'Saved',
        })]
        info, click = self._tour_as_user().get_tour_data()['steps']
        self.assertEqual((info['done'], info['done_text']), (False, False))
        self.assertEqual((click['done'], click['done_text']), ('.o_form_saved', 'Saved'))

    def test_step_requirements(self):
        Step = self.env['dp.presenter.step']
        for values in ({'step_type': 'click'},
                       {'step_type': 'fill', 'selector': 'input'},
                       {'step_type': 'action'}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                Step.create({'tour_id': self.tour.id, **values})

    def test_preview_and_pick_actions(self):
        preview = self.tour.action_preview()
        self.assertEqual((preview['tag'], preview['params']['tour_id']), ('dp_presenter.play', self.tour.id))
        self.tour.start_action_id = self.env.ref('base.action_partner_form').id
        pick = self.tour.step_ids.action_pick_element()
        self.assertEqual(pick['tag'], 'dp_presenter.pick')
        self.assertEqual(pick['params']['action_id'], self.tour.start_action_id.id)

    def test_reset_suggestions(self):
        self._tour_as_user().presenter_answer(False, never_ask=True)
        self.tour.action_reset_suggestions()
        self.assertFalse(self.tour.user_state_ids)
        self.assertEqual(self._suggested_ids(), [self.tour.id])
