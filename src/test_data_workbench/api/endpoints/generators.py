"""Create generators for an analyzed database, and rows from those generators."""

import csv
import io
import json
import logging
import time
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException

from ..analyses import analyses
from ..models import (
    DataGenerationRequest,
    DataGenerationResponse,
    GeneratorCreationRequest,
    GeneratorCreationResponse,
)
from test_data_workbench.adaptation.config_builder import ConfigurationBuilder
from test_data_workbench.adaptation.constraint_check import check_constraints, generate_sample_dataset
from test_data_workbench.adaptation.generator_factory import GeneratorFactory
from test_data_workbench.core.models import SchemaInfo
from test_data_workbench.core.template_generator import TeamTemplateGenerator

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_RECORDS = 10_000
DEFAULT_PARENT_RECORDS = 10


def _schema_for(database_name: Optional[str]) -> SchemaInfo:
    analysis = analyses.find(database_name)
    if analysis is None:
        wanted = f"database '{database_name}'" if database_name else "any database"
        raise HTTPException(
            status_code=404,
            detail=f"No analysis found for {wanted}. Run POST /v4/schema/analyze first.",
        )
    return analysis.schema


# These handlers do ordinary blocking work, so they are plain functions:
# FastAPI runs them in a thread and the server stays responsive.

@router.post("/create", response_model=GeneratorCreationResponse)
def create_adaptive_generators(request: GeneratorCreationRequest):
    """
    Return Python generator source for an analyzed database.

    Analyze the database first, then pass its `database_name`. `entity_types`
    accepts entity types or table names; leave it empty for every table.
    """
    started = time.perf_counter()
    schema = _schema_for(request.database_name)
    wanted = set(request.entity_types)
    known = {t.entity_type.value for t in schema.tables} | {t.name for t in schema.tables}
    if wanted - known:
        raise HTTPException(
            status_code=422,
            detail=f"Not in this database: {', '.join(sorted(wanted - known))}. Available: {', '.join(sorted(known))}",
        )
    tables = [t for t in schema.tables if not wanted or t.name in wanted or t.entity_type.value in wanted]

    source_schema = schema if request.include_relationships else replace(schema, relationships=[])
    created = GeneratorFactory().create_generators_from_schema(source_schema)
    template_generator = TeamTemplateGenerator()

    files: Dict[str, str] = {}
    generators = fallbacks = 0
    for table in tables:
        if table.name in created.generators:
            files[f"generators/{table.name}.py"] = created.generators[table.name]
            generators += 1
        else:
            files[f"generators/{table.name}.py"] = created.fallback_generators[table.name]
            fallbacks += 1
        files[f"generators/templates/{table.name}_{request.skill_level}.py"] = (
            template_generator.create_generator_template(table.name, table, request.skill_level)
        )

    return GeneratorCreationResponse(
        success=True,
        generators_created=generators,
        fallbacks_created=fallbacks,
        templates_created=len(tables),
        generation_time=time.perf_counter() - started,
        files=files,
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
    schema = _schema_for(request.database_name)
    counts = _with_parents(schema, _requested_counts(schema, request))
    if sum(counts.values()) > MAX_RECORDS:
        raise HTTPException(
            status_code=422,
            detail=f"{sum(counts.values())} rows requested; the limit is {MAX_RECORDS} per request. "
                   "Use tdw deploy and run the generators for larger volumes.",
        )

    code = GeneratorFactory().create_generators_from_schema(schema).generators
    dataset = generate_sample_dataset(schema, code, counts=counts)
    errors = [f"{table}: no rows could be generated" for table in counts if table not in dataset]

    results: Dict[str, bool] = {}
    if request.validate_output:
        violations = check_constraints(schema, dataset).violations
        errors += violations
        results = {
            table: not any(v.startswith(f"{table}.") for v in violations) for table in dataset
        }

    return DataGenerationResponse(
        success=not errors,
        records_generated={table: len(rows) for table, rows in dataset.items()},
        generation_time=time.perf_counter() - started,
        validation_results=results,
        errors=errors,
        data={table: _FORMATS[request.format](table, rows) for table, rows in dataset.items()},
    )


def _requested_counts(schema: SchemaInfo, request: DataGenerationRequest) -> Dict[str, int]:
    tables = {t.name for t in schema.tables}
    if request.entities:
        unknown = sorted(set(request.entities) - tables)
        if unknown:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown tables: {', '.join(unknown)}. Available: {', '.join(sorted(tables))}",
            )
        return dict(request.entities)

    scenarios = ConfigurationBuilder().create_scenario_templates(schema)
    if request.scenario not in scenarios:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown scenario '{request.scenario}'. Available: {', '.join(sorted(scenarios))}",
        )
    # A schema may contain only tables that no scenario recognizes.
    return dict(scenarios[request.scenario].entities) or {t: DEFAULT_PARENT_RECORDS for t in tables}


def _with_parents(schema: SchemaInfo, counts: Dict[str, int]) -> Dict[str, int]:
    """Add every table that the requested tables refer to, directly or not."""
    counts = dict(counts)
    pending = list(counts)
    while pending:
        table = pending.pop()
        for rel in schema.relationships:
            if rel.from_table == table and rel.to_table not in counts:
                counts[rel.to_table] = DEFAULT_PARENT_RECORDS
                pending.append(rel.to_table)
    return counts


def _as_json(table: str, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return rows


def _as_csv(table: str, rows: List[Dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]) if rows else [], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _as_sql(table: str, rows: List[Dict[str, Any]]) -> str:
    def name(identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'

    return "".join(
        f"INSERT INTO {name(table)} ({', '.join(name(c) for c in row)}) "
        f"VALUES ({', '.join(_sql_value(v) for v in row.values())});\n"
        for row in rows
    )


def _sql_value(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    if isinstance(value, datetime):
        value = value.isoformat(sep=" ")
    elif isinstance(value, date):
        value = value.isoformat()
    elif isinstance(value, (dict, list)):
        value = json.dumps(value, default=str)
    return "'" + str(value).replace("'", "''") + "'"


_FORMATS = {"json": _as_json, "csv": _as_csv, "sql": _as_sql}
