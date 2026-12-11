from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import PresenterCommon


@tagged('post_install', '-at_install')
class TestPresenterSecurity(PresenterCommon):

    def test_users_cannot_edit_tours(self):
        with self.assertRaises(AccessError):
            self.tour.with_user(self.user).name = 'Hacked'
        with self.assertRaises(AccessError):
            self.env['dp.presenter.tour'].with_user(self.user).create({'name': 'Mine'})

    def test_users_only_read_their_own_answers(self):
        other_user = self.user.copy({'login': 'presenter_other'})
        self.tour.with_user(self.user).presenter_done()
        self.tour.with_user(other_user).presenter_answer(False)
        States = self.env['dp.presenter.tour.user']
        self.assertEqual(States.with_user(self.user).search([]).user_id, self.user)
        self.assertEqual(len(States.search([('tour_id', '=', self.tour.id)])), 2)
        with self.assertRaises(AccessError):
            States.with_user(self.user).search([]).write({'never_ask': True})

    def test_tours_of_other_groups(self):
        testers = self.env['res.groups'].create({'name': 'Tour testers'})
        restricted = self._create_tour('Restricted', trigger_model_id=self.partner_model.id,
                                       group_ids=[(4, testers.id)])
        self.assertEqual(self._suggested_ids(), [self.tour.id])
        with self.assertRaises(AccessError):
            restricted.with_user(self.user).get_tour_data()
        with self.assertRaises(AccessError):
            restricted.with_user(self.user).presenter_done()
        # administrators can edit the tour, but it is not suggested to them
        self.assertNotIn(restricted.id, self._suggested_ids(self.env.ref('base.user_admin')))
        self.user.group_ids = [(4, testers.id)]
        self.assertEqual(self._suggested_ids(), [self.tour.id, restricted.id])
        self.assertEqual(restricted.with_user(self.user).get_tour_data()['name'], 'Restricted')
