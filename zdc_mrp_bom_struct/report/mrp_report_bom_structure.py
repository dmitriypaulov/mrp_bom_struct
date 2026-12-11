from odoo import _, api, models


class ReportBomStructure(models.AbstractModel):
    """Add the "Structure" of the component lines to the BoM Overview."""
    _inherit = 'report.mrp.report_bom_structure'

    @api.model
    def _get_bom_data(self, bom, warehouse, product=False, line_qty=False, bom_line=False, level=0,
                      parent_bom=False, parent_product=False, index=0, product_info=False,
                      ignore_stock=False, simulated_leaves_per_workcenter=False):
        data = super()._get_bom_data(
            bom, warehouse, product=product, line_qty=line_qty, bom_line=bom_line, level=level,
            parent_bom=parent_bom, parent_product=parent_product, index=index,
            product_info=product_info, ignore_stock=ignore_stock,
            simulated_leaves_per_workcenter=simulated_leaves_per_workcenter)
        # a sub-assembly is also a component line of its parent BoM
        data.update(self._get_structure_values(bom_line))
        if not bom_line:
            # Top-level BoM: every row of the table needs to know whether the
            # "Structure" column is displayed, to keep the cells aligned.
            self._set_structure_column(data, bool(bom.use_structure))
            if bom.use_structure:
                data['structure_costs'] = self._get_structure_costs(data)
        return data

    @api.model
    def _get_component_data(self, parent_bom, parent_product, warehouse, bom_line, line_quantity,
                            level, index, product_info, ignore_stock=False):
        data = super()._get_component_data(
            parent_bom, parent_product, warehouse, bom_line, line_quantity, level, index,
            product_info, ignore_stock=ignore_stock)
        data.update(self._get_structure_values(bom_line))
        return data

    @api.model
    def _get_structure_values(self, bom_line):
        if not bom_line:
            return {}
        element = bom_line.structure_id
        return {
            'structure_id': element.id,
            'structure_name': element.display_name or '',
            'structure_color': element.color or 0,
            'structure_missing': bool(bom_line.bom_id.use_structure and not element),
        }

    @api.model
    def _get_structure_costs(self, data):
        """Cost of the product split by the structure element of its components.

        The operations and the components without structure get their own
        rows. Like the cost of the product, the amounts are reduced by the
        share of the by-products, so they add up to the displayed cost.

        :param data: top-level line of the overview
        :return: ``{'total': float, 'rows': [...]}`` sorted by decreasing cost,
            or False when there is nothing to split
        """
        rows = {}
        for component in data.get('components') or ():
            element_id = component.get('structure_id')
            if element_id:
                row = rows.setdefault(element_id, {
                    'key': f'element_{element_id}',
                    'kind': 'element',
                    'name': component['structure_name'],
                    'color': component['structure_color'],
                    'cost': 0.0,
                })
            else:
                row = rows.setdefault('missing', {
                    'key': 'missing', 'kind': 'missing', 'name': _('Not set'), 'color': 0, 'cost': 0.0,
                })
            row['cost'] += component.get('bom_cost') or 0.0
        missing = rows.pop('missing', None)
        result = sorted(rows.values(), key=lambda row: -row['cost'])
        if data.get('operations_cost'):
            result.append({
                'key': 'operations', 'kind': 'operations', 'name': _('Operations'), 'color': 0,
                'cost': data['operations_cost'],
            })
        if missing:
            result.append(missing)
        total = sum(row['cost'] for row in result)
        if total <= 0:
            return False
        currency = self.env.company.currency_id
        cost_share = data.get('cost_share', 1.0)
        for row in result:
            row['share'] = row['cost'] / total
            row['percent'] = round(100 * row['share'])
            row['cost'] = currency.round(row['cost'] * cost_share)
        return {'total': currency.round(total * cost_share), 'rows': result}

    @api.model
    def _set_structure_column(self, data, show):
        data['show_structure'] = show
        for key in ('components', 'operations', 'byproducts'):
            for child in data.get(key) or ():
                self._set_structure_column(child, show)
