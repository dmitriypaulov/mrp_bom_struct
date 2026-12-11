{
    'name': 'ZDC | MRP: BoM Structure Tour',
    'summary': 'Guided tour of the BoM structure, played by the Web: Presenter',
    'description': """
BoM Structure Tour
==================
A guided tour of the BoM structure for the manufacturing managers: an
incomplete bill of materials blocks a manufacturing order, its structure is
completed with the suggestions, then the cost by structure is shown and the
order is confirmed. The tour plays on a demo chair of its own, reset at each
start, so it never touches the real data.
""",
    'version': '19.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'author': 'Dmytro Pavlov <dmitriy.paulov@gmail.com>',
    'license': 'LGPL-3',
    'depends': ['zdc_mrp_bom_struct', 'dp_web_presenter'],
    'data': [
        'data/presenter_tour_actions.xml',
    ],
    'demo': [
        'demo/presenter_tour_demo.xml',
    ],
    'installable': True,
    'auto_install': True,
}
