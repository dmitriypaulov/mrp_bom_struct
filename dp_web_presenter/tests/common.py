from odoo.tests import TransactionCase, new_test_user


class PresenterCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # tours of other modules must not interfere with the assertions
        cls.env['dp.presenter.tour'].search([]).active = False
        cls.user = new_test_user(cls.env, login='presenter_user', groups='base.group_user')
        cls.partner_model = cls.env['ir.model']._get('res.partner')
        cls.tour = cls._create_tour('Contacts tour', trigger_model_id=cls.partner_model.id)

    @classmethod
    def _create_tour(cls, name, **values):
        return cls.env['dp.presenter.tour'].create({
            'name': name,
            'step_ids': [(0, 0, {'name': 'Welcome', 'step_type': 'info', 'content': '<p>Hello</p>'})],
            **values,
        })

    def _suggested_ids(self, user=None):
        Tour = self.env['dp.presenter.tour'].with_user(user or self.user)
        return [tour['id'] for tour in Tour._get_suggested_tours()]
