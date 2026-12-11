{
    'name': 'ZDC | MRP: BoM Structure',
    'summary': 'Split Bill of Materials components by product structure groups',
    'description': """
BoM Structure
=============
Adds a product structure catalog (Product Groups and their Structure Elements)
and lets every component line of a Bill of Materials be assigned to an element
of that structure.
""",
    'version': '19.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'author': 'Dmytro Pavlov <dmitriy.paulov@gmail.com>',
    'license': 'LGPL-3',
    'depends': ['mrp'],
    'data': [
        'security/zdc_mrp_bom_struct_security.xml',
        'security/ir.model.access.csv',
        'data/mail_activity_type_data.xml',
        'views/mrp_structure_element_views.xml',
        'views/mrp_structure_product_views.xml',
        'views/mrp_bom_views.xml',
        'views/mrp_production_views.xml',
        'views/product_template_views.xml',
        'views/res_config_settings_views.xml',
        'views/zdc_mrp_bom_struct_menus.xml',
    ],
    'demo': [
        'demo/mrp_structure_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'zdc_mrp_bom_struct/static/src/**/*',
        ],
        'web.assets_unit_tests': [
            'zdc_mrp_bom_struct/static/tests/**/*',
        ],
    },
    'pre_init_hook': 'pre_init_hook',
    'installable': True,
    'application': True,
}
