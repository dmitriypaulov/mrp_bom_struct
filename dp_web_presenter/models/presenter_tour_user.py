from odoo import fields, models


class PresenterTourUser(models.Model):
    """Answers of a user to the suggestions of a tour, and their completions.

    Written by the methods of ``dp.presenter.tour`` only; users read their own
    records, administrators all of them.
    """
    _name = 'dp.presenter.tour.user'
    _description = 'Guided Tour of a User'
    _order = 'write_date desc, id desc'
    _rec_name = 'tour_id'

    tour_id = fields.Many2one('dp.presenter.tour', required=True, index=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade')
    done_date = fields.Datetime(string='Last Completed')
    done_count = fields.Integer(string='Times Completed')
    postponed_until = fields.Datetime(string='Postponed Until')
    never_ask = fields.Boolean(string="Don't Ask Again")

    _tour_user_uniq = models.Constraint(
        'UNIQUE(tour_id, user_id)',
        "A user has a single state per tour.",
    )
