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
        data.update(self._get_structure_values(bom_line, data))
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
        data.update(self._get_structure_values(bom_line, data))
        return data

    @api.model
    def _get_structure_values(self, bom_line, data):
        """Structure of a component row of the overview.

        A row may stand for several lines of the BoM: the report merges the
        lines of the same component (see _merge_components). So the row keeps
        one part per element, with the cost of its lines.

        :param data: row of the component, with its cost
        """
        if not bom_line:
            return {}
        element = bom_line.structure_id
        missing = bool(bom_line.bom_id.use_structure and not element)
        if not element and not missing:
            parts = []
        else:
            parts = [{
                'key': f'element_{element.id}' if element else 'missing',
                'id': element.id,
                'name': element.display_name if element else _('Not set'),
                'color': element.color or 0,
                'missing': missing,
                'cost': data.get('bom_cost') or 0.0,
            }]
        return {'structure_parts': parts, 'structure_missing': missing}

    @api.model
    def _merge_components(self, component_1, component_2):
        super()._merge_components(component_1, component_2)
        if 'structure_parts' not in component_1:
            return
        parts = {part['key']: part for part in component_1['structure_parts']}
        for part in component_2.get('structure_parts') or ():
            if part['key'] in parts:
                parts[part['key']]['cost'] += part['cost']
            else:
                component_1['structure_parts'].append(dict(part))
        component_1['structure_missing'] = any(
            part['missing'] for part in component_1['structure_parts'])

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
            for part in component.get('structure_parts') or ():
                row = rows.setdefault(part['key'], {
                    'key': part['key'],
                    'kind': 'missing' if part['missing'] else 'element',
                    'name': part['name'],
                    'color': part['color'],
                    'cost': 0.0,
                })
                row['cost'] += part['cost']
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
        # the currency of the report: the one of the company of the BoM
        currency = data.get('currency') or self.env.company.currency_id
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
