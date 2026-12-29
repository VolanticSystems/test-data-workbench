"""Write the scenario and configuration files that go with the generators."""

from typing import Any, Dict, List

import yaml

from test_data_workbench import __version__
from test_data_workbench.core.identifiers import module_names
from test_data_workbench.core.models import EntityType, ScenarioConfig, SchemaInfo, Table
from test_data_workbench.core.values import integer_limit, kind_of, value_count

NO_LIMIT = 10 ** 12

# Rows per table in each scenario, by what the table holds.
_SCENARIOS = {
    "testing": ("Minimal data for tests and development", 5, {
        EntityType.USER: 10, EntityType.CUSTOMER: 10, EntityType.PRODUCT: 25, EntityType.ORDER: 30,
        EntityType.REVIEW: 15}),
    "small_store": ("A small data set for a demo", 20, {
        EntityType.USER: 50, EntityType.CUSTOMER: 50, EntityType.PRODUCT: 200, EntityType.ORDER: 150,
        EntityType.REVIEW: 100}),
    "growing_business": ("Moderate volume", 100, {
        EntityType.USER: 500, EntityType.CUSTOMER: 500, EntityType.PRODUCT: 1000, EntityType.ORDER: 2000,
        EntityType.REVIEW: 1200}),
    "enterprise": ("High volume", 500, {
        EntityType.USER: 10000, EntityType.CUSTOMER: 10000, EntityType.PRODUCT: 5000, EntityType.ORDER: 50000,
        EntityType.REVIEW: 20000}),
}


class ConfigurationBuilder:
    """Build scenarios and the configuration summary for an analyzed schema."""

    def create_scenario_templates(self, schema: SchemaInfo) -> Dict[str, ScenarioConfig]:
        """Row counts for every table, at four sizes."""
        return {
            name: ScenarioConfig(
                name=name,
                description=description,
                entities=self._counts(schema, default, counts),
                relationships=[
                    f"{rel.from_table}.{rel.from_column} -> {rel.to_table}.{rel.to_column}"
                    for rel in schema.relationships
                ],
            )
            for name, (description, default, counts) in _SCENARIOS.items()
        }

    @staticmethod
    def _counts(schema: SchemaInfo, default: int, by_type: Dict[EntityType, int]) -> Dict[str, int]:
        counts = {table.name: by_type.get(table.entity_type, default) for table in schema.tables}
        # A table can have no more rows than it has unique keys. Parents limit
        # their children, so repeat until chains of such limits have settled.
        for _ in schema.tables:
            before = dict(counts)
            for table in schema.tables:
                counts[table.name] = min(counts[table.name], capacity(table, counts))
            if counts == before:
                break
        return counts

    def scenario_yaml(self, scenario: ScenarioConfig) -> str:
        return _dump({
            "name": scenario.name,
            "description": scenario.description,
            "entities": scenario.entities,
        })

    def create_config_file(self, schema: SchemaInfo) -> str:
        """A summary of what was analyzed. It describes structure only, never data."""
        modules = module_names(table.name for table in schema.tables)
        tables: List[Dict[str, Any]] = [
            {
                "table": table.name,
                "generator": f"generators/{modules[table.name]}.py",
                "entity_type": table.entity_type.value,
                "depends_on": sorted({
                    rel.to_table for rel in schema.relationships
                    if rel.from_table == table.name and rel.to_table != table.name}),
            }
            for table in schema.tables
        ]
        return _dump({
            "created_by": f"test-data-workbench {__version__}",
            "database": schema.database_name,
            "tables": tables,
        })


def one_to_one_parents(table) -> List[str]:
    """Tables of which each row can be referred to only once by this table."""
    keys = [set(names) for names in table.unique_sets]
    keys.append({column.name for column in table.primary_keys})
    return [key.to_table for key in table.foreign_key_sets
            if set(key.columns) in keys and key.to_table != table.name]


def capacity(table: Table, counts: Dict[str, int]) -> int:
    """About how many rows a table can have before its unique keys run out."""
    limits = [NO_LIMIT]
    keys = [[column.name for column in table.primary_keys]] + table.unique_sets
    by_name = {column.name: column for column in table.columns}
    for names in keys:
        names = [name for name in names if name in by_name]
        if not names:
            continue
        size, exact, open_names = 1, True, set(names)
        for key in table.foreign_key_sets:
            if set(key.columns) <= open_names and key.to_table != table.name:
                size *= max(counts.get(key.to_table, NO_LIMIT), 1)
                open_names -= set(key.columns)
        for key in table.foreign_key_sets:
            # A key that shares a column with one above: only parents with the
            # same value there, such as the same tenant, can be combined.
            if set(key.columns) <= set(names) and open_names & set(key.columns) and key.to_table != table.name:
                shared = set(key.columns) - open_names
                groups = [counts[k.to_table] for k in table.foreign_key_sets
                          if set(k.columns) <= shared and k.to_table in counts]
                size = max(1, size * counts.get(key.to_table, NO_LIMIT) // max(1, *groups, 1) // 2)
                open_names -= set(key.columns)
        for name in open_names:
            column = by_name[name]
            if column.is_primary_key and kind_of(column) == "integer":
                size *= integer_limit(column)
            else:
                size *= value_count(column) or NO_LIMIT
                exact = False
        # Drawing at random, the last few unused values take very long to find.
        limits.append(size if exact and len(names) == 1 else max(1, size * 8 // 10))
    return min(limits)


def _dump(data: Dict[str, Any]) -> str:
    return yaml.safe_dump(data, default_flow_style=False, sort_keys=False, allow_unicode=True)
