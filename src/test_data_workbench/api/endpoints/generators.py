"""Create generators for an analyzed database, and rows from those generators."""

import base64
import csv
import io
import json
import time
from dataclasses import replace
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException

from ..analyses import AmbiguousName, analyses
from ..models import (
    DataGenerationRequest,
    DataGenerationResponse,
    GeneratorCreationRequest,
    GeneratorCreationResponse,
)
from test_data_workbench.adaptation.config_builder import ConfigurationBuilder, one_to_one_parents
from test_data_workbench.adaptation.constraint_check import check_constraints, run_generators
from test_data_workbench.adaptation.generator_factory import GeneratorFactory
from test_data_workbench.core.models import SchemaInfo, Table
from test_data_workbench.core.values import kind_of
from test_data_workbench.core.template_generator import TeamTemplateGenerator

router = APIRouter()

MAX_RECORDS = 10_000
MAX_VALUES = 200_000
DEFAULT_PARENT_RECORDS = 10


def _schema_for(name_or_id: Optional[str]) -> SchemaInfo:
    try:
        analysis = analyses.find(name_or_id)
    except AmbiguousName as error:
        raise HTTPException(status_code=409, detail=str(error))
    if analysis is None:
        wanted = f"'{name_or_id}'" if name_or_id else "any database"
        raise HTTPException(
            status_code=404,
            detail=f"No analysis found for {wanted}. Run POST /v4/schema/analyze first.")
    return analysis.schema


@router.post("/create", response_model=GeneratorCreationResponse)
def create_adaptive_generators(request: GeneratorCreationRequest):
    """
    Return Python generator source for an analyzed database.

    Analyze the database first, then pass its `analysis_id` or `database_name`.
    `entity_types` accepts entity types or table names; leave it empty for
    every table.
    """
    started = time.perf_counter()
    schema = _schema_for(request.analysis_id or request.database_name)
    wanted = set(request.entity_types)
    known = {t.entity_type.value for t in schema.tables} | {t.name for t in schema.tables}
    if wanted - known:
        raise HTTPException(
            status_code=422,
            detail=f"Not in this database: {', '.join(sorted(wanted - known))}. Available: {', '.join(sorted(known))}")
    tables = [t for t in schema.tables if not wanted or t.name in wanted or t.entity_type.value in wanted]

    if not request.include_relationships:
        schema = replace(schema, relationships=[], tables=[replace(t, foreign_key_sets=[]) for t in schema.tables])
    created = GeneratorFactory().create_generators_from_schema(schema)
    template_generator = TeamTemplateGenerator()

    files: Dict[str, str] = {}
    fallbacks = 0
    for table in tables:
        module = created.modules[table.name]
        files[f"generators/{module}.py"] = created.generators[table.name]
        fallbacks += created.generators[table.name] == created.fallback_generators[table.name]
        files[f"generators/templates/{module}_{request.skill_level}.py"] = (
            template_generator.create_generator_template(table.name, table, request.skill_level))

    return GeneratorCreationResponse(
        success=True,
        generators_created=len(tables),
        fallbacks_created=fallbacks,
        templates_created=len(tables),
        generation_time=time.perf_counter() - started,
        files=files,
        warnings=created.warnings,
    )


@router.post("/generate", response_model=DataGenerationResponse)
def generate_test_data(request: DataGenerationRequest):
    """
    Return generated rows for an analyzed database.

    Counts come from `entities` (table name to row count) or, without it, from
    `scenario`. Tables that the requested ones refer to are included, so that
    every foreign key in the result points at a row in the result.
    """
    started = time.perf_counter()
    schema = _schema_for(request.analysis_id or request.database_name)
    counts = _with_parents(schema, _requested_counts(schema, request))
    values = sum(count * len(schema.get_table(name).columns) for name, count in counts.items())
    if sum(counts.values()) > MAX_RECORDS or values > MAX_VALUES:
        raise HTTPException(
            status_code=422,
            detail=f"{sum(counts.values())} rows with {values} values requested; the limits are {MAX_RECORDS} "
                   f"rows and {MAX_VALUES} values per request. Use tdw deploy for larger volumes.")

    code = GeneratorFactory().create_generators_from_schema(schema).generators
    dataset, failures, short = run_generators(schema, code, counts, seed=request.seed)
    errors = [f"{table}: {reason}" for table, reason in {**failures, **short}.items()]

    results: Dict[str, bool] = {}
    if request.validate_output:
        checked = check_constraints(schema, dataset)
        errors += checked.violations
        results = {table: table not in checked.tables_with_violations for table in dataset}

    postgresql = schema.analysis_metadata.get("dialect") == "postgresql"
    database_schema = schema.analysis_metadata.get("schema")
    render = _FORMATS[request.format]
    return DataGenerationResponse(
        success=not errors,
        records_generated={table: len(rows) for table, rows in dataset.items()},
        generation_time=time.perf_counter() - started,
        validation_results=results,
        errors=errors,
        data={table: render(schema.get_table(table), rows, postgresql, database_schema) for table, rows in dataset.items()},
    )


def _requested_counts(schema: SchemaInfo, request: DataGenerationRequest) -> Dict[str, int]:
    tables = {t.name for t in schema.tables}
    if request.entities:
        unknown = sorted(set(request.entities) - tables)
        if unknown:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown tables: {', '.join(unknown)}. Available: {', '.join(sorted(tables))}")
        return dict(request.entities)

    scenarios = ConfigurationBuilder().create_scenario_templates(schema)
    if request.scenario not in scenarios:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown scenario '{request.scenario}'. Available: {', '.join(sorted(scenarios))}")
    return dict(scenarios[request.scenario].entities)


def _with_parents(schema: SchemaInfo, counts: Dict[str, int]) -> Dict[str, int]:
    """Add every table that the requested tables refer to, directly or not."""
    requested = set(counts)
    counts = dict(counts)
    pending = list(counts)
    while pending:
        name = pending.pop()
        table = schema.get_table(name)
        exclusive = one_to_one_parents(table)
        for rel in schema.relationships:
            parent = rel.to_table
            if rel.from_table != name or schema.get_table(parent) is None or parent in requested:
                continue
            # Rows that each need their own parent need as many parents.
            needed = max(DEFAULT_PARENT_RECORDS, counts[name] if parent in exclusive else 0)
            if counts.get(parent, 0) < needed:
                counts[parent] = needed
                pending.append(parent)
    return counts


def _as_json(table: Table, rows: List[Dict[str, Any]], postgresql: bool, schema: Optional[str]) -> List[Dict[str, Any]]:
    return [
        {name: base64.b64encode(value).decode("ascii") if isinstance(value, bytes) else value
         for name, value in row.items()}
        for row in rows
    ]


def _as_csv(table: Table, rows: List[Dict[str, Any]], postgresql: bool, schema: Optional[str]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]) if rows else [], lineterminator="\n")
    writer.writeheader()
    writer.writerows({name: _as_text(value, postgresql) for name, value in row.items()} for row in rows)
    return buffer.getvalue()


def _as_sql(table: Table, rows: List[Dict[str, Any]], postgresql: bool, schema: Optional[str]) -> str:
    def name(identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'

    override = "OVERRIDING SYSTEM VALUE " if any(c.identity_always for c in table.columns) else ""
    target = f"{name(schema)}.{name(table.name)}" if schema else name(table.name)
    return "".join(
        f"INSERT INTO {target} ({', '.join(name(c) for c in row)}) "
        f"{override}VALUES ({', '.join(_sql_value(v, postgresql) for v in row.values())});\n"
        if row else f"INSERT INTO {target} DEFAULT VALUES;\n"
        for row in rows
    ) + _continue_numbering(table, target, rows, postgresql)


def _continue_numbering(table: Table, target: str, rows: List[Dict[str, Any]], postgresql: bool) -> str:
    """Move PostgreSQL's own numbering past the rows, so that the next insert does not collide."""
    references = {name for key in table.foreign_key_sets for name in key.columns}
    for column in table.primary_keys:
        if postgresql and rows and kind_of(column) == "integer" and column.name not in references:
            last = max(row[column.name] for row in rows)
            return (f"SELECT setval(pg_get_serial_sequence({_sql_value(target, True)}, "
                    f"{_sql_value(column.name, True)}), {last});\n")
    return ""


def _as_text(value: Any, postgresql: bool) -> Any:
    """A value as the text a database accepts for it."""
    if isinstance(value, bytes):
        return ("\\x" if postgresql else "") + value.hex()
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, list):
        items = [str(_as_text(item, postgresql)) for item in value]
        if not postgresql:
            return json.dumps(items)
        return "{" + ",".join('"' + i.replace("\\", "\\\\").replace('"', '\\"') + '"' for i in items) + "}"
    return value


def _sql_value(value: Any, postgresql: bool) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, bytes) and not postgresql:
        return f"X'{value.hex()}'"
    return "'" + str(_as_text(value, postgresql)).replace("'", "''") + "'"


_FORMATS = {"json": _as_json, "csv": _as_csv, "sql": _as_sql}
