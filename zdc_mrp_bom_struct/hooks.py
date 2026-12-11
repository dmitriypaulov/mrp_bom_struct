from odoo.tools.sql import column_exists, create_column


def pre_init_hook(env):
    """Create ``stock_move.structure_id`` up front.

    The field is a stored compute based on the BoM line, and no BoM line has a
    structure before the installation: creating the (empty) column ourselves
    spares the ORM a useless recomputation of every stock move of the database.
    """
    if not column_exists(env.cr, 'stock_move', 'structure_id'):
        create_column(env.cr, 'stock_move', 'structure_id', 'int4')
