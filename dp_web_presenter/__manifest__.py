{
    'name': 'Web: Presenter',
    'summary': 'Guided tours with a spotlight, configured from the user interface',
    'description': """
Web Presenter
=============
Guided tours for the Odoo web client: a spotlight on each element, explanations,
clicks and texts made by the user and checked by the tour, and an autoplay mode
that plays the tour by itself. Tours are configured from the user interface and
suggested to each user at the right place.
""",
    'version': '19.0.1.0.0',
    'category': 'Productivity',
    'author': 'Dmytro Pavlov <dmitriy.paulov@gmail.com>',
    'license': 'LGPL-3',
    'depends': ['base_setup', 'web'],
    'data': [
        'security/dp_web_presenter_security.xml',
        'security/ir.model.access.csv',
        'views/presenter_tour_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dp_web_presenter/static/src/**/*',
        ],
        'web.assets_unit_tests': [
            'dp_web_presenter/static/tests/**/*',
        ],
    },
    'installable': True,
    'application': False,
}
