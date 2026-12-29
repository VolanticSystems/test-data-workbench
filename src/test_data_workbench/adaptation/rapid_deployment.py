"""End-to-end workflow: analyze a schema, then write generators for it."""

import asyncio
import logging
import time
from pathlib import Path
from typing import Dict, Optional

from .config_builder import ConfigurationBuilder
from .constraint_check import check_constraints, required_parents, run_generators
from .generator_factory import GeneratorFactory, GeneratorSet
from .schema_analyzer import SchemaAnalyzer, SchemaDiscoveryError, discovery_problem
from test_data_workbench.core.models import AdaptationResult, SchemaInfo
from test_data_workbench.core.template_generator import TeamTemplateGenerator

# Large enough to run into unique keys that are too small, small enough to be quick.
CHECKED_SCENARIO = "small_store"


class RapidAdapter:
    """End-to-end workflow: analyze a schema, then write generators for it."""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.phase_times: Dict[str, float] = {}

    async def analyze_and_adapt(self, production_connection: str,
                                output_dir: str = "generated",
                                metadata_only: bool = False,
                                schema: Optional[str] = None,
                                force: bool = False,
                                timeout: Optional[int] = None) -> AdaptationResult:
        """
        Analyze a database and write generators and supporting files.

        A database that cannot be read, a file that already exists (unless
        force is set) and a file that cannot be written are failures: the
        result has success=False and says why in errors.

        metadata_only=True describes structure only, with no SQL issued
        against table row data. schema names a database schema other than the
        default one.
        """
        started = time.time()
        try:
            phase = time.time()
            schema_info = await SchemaAnalyzer().analyze_production_schema(
                production_connection, metadata_only=metadata_only, schema=schema, timeout=timeout)
            problem = discovery_problem(schema_info)
            if problem:
                raise SchemaDiscoveryError(problem)
            self.phase_times["schema_discovery"] = time.time() - phase

            phase = time.time()
            created = GeneratorFactory().create_generators_from_schema(schema_info)
            summary, violations = self._check(schema_info, created)
            self.phase_times["generator_creation"] = time.time() - phase

            phase = time.time()
            config_files, templates = self._supporting_files(schema_info)
            files = {f"generators/{created.modules[name]}.py": code for name, code in created.generators.items()}
            files.update(config_files)
            files.update(templates)
            await self._write_files(Path(output_dir), files, force)
            self.phase_times["template_generation"] = time.time() - phase

            return AdaptationResult(
                schema_info=schema_info,
                generated_code=created.generators,
                config_files=config_files,
                templates=templates,
                analysis_time=time.time() - started,
                success=True,
                constraint_check_summary=summary,
                violations=violations,
                warnings=created.warnings,
            )
        except Exception as error:
            self.logger.debug("Deployment failed", exc_info=True)
            # Report the failure. Never substitute data the user did not ask for.
            return AdaptationResult(
                schema_info=SchemaInfo("unknown", [], [], []),
                generated_code={},
                config_files={},
                templates={},
                analysis_time=time.time() - started,
                success=False,
                errors=[str(error) or type(error).__name__],
            )

    @staticmethod
    def _check(schema_info: SchemaInfo, created: GeneratorSet):
        """Run every generator and check the rows. Returns a summary and what is wrong."""
        counts = ConfigurationBuilder().create_scenario_templates(schema_info)[CHECKED_SCENARIO].entities
        dataset, errors, short = run_generators(schema_info, created.generators, counts, seed=0)
        result = check_constraints(schema_info, dataset)
        for table, reason in errors.items():
            result.record(table, f"no rows could be generated ({reason})")
        created.warnings += [f"{table}: {reason}" for table, reason in short.items()]
        return result.summary_line(), result.violations

    @staticmethod
    def _supporting_files(schema_info: SchemaInfo):
        builder = ConfigurationBuilder()
        texts = TeamTemplateGenerator()
        config_files = {"config.yaml": builder.create_config_file(schema_info)}
        for name, scenario in builder.create_scenario_templates(schema_info).items():
            config_files[f"scenarios/{name}.yaml"] = builder.scenario_yaml(scenario)

        ordered = GeneratorFactory.sort_by_dependencies(schema_info.tables, schema_info.relationships)
        templates = {
            "generate.py": texts.create_runner(
                schema_info, ordered, {t.name: required_parents(t, schema_info) for t in schema_info.tables}),
            "README.md": texts.create_readme_template(schema_info),
            "CONTRIBUTING.md": texts.create_contribution_template(),
        }
        for level in texts.skill_levels:
            templates[f"generators/templates/{level}.py"] = texts.create_generator_template("example", None, level)
        return config_files, templates

    @staticmethod
    async def _write_files(output: Path, files: Dict[str, str], force: bool = False) -> None:
        """Write all files, or none if any of them exists already."""
        root = output.resolve()
        targets = {}
        for relative, content in files.items():
            target = (root / relative).resolve()
            if root not in target.parents:
                raise ValueError(f"refusing to write outside the output directory: {relative!r}")
            targets[target] = content

        existing = sorted(str(t.relative_to(root)) for t in targets if t.exists())
        if existing and not force:
            others = f" and {len(existing) - 1} more" if len(existing) > 1 else ""
            raise FileExistsError(
                f"{output} already contains {existing[0]}{others}. "
                "Choose another directory, or use --force to overwrite.")
        # A thread, because writing many files would otherwise stall the event loop.
        await asyncio.get_running_loop().run_in_executor(None, _write_all, targets)


def _write_all(targets: Dict[Path, str]) -> None:
    for target, content in targets.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
