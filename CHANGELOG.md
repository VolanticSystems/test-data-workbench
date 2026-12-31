# Changelog

## 1.1.0

This release rebuilds the part of the tool that writes generators. Upgrading is recommended for everyone, because it also fixes two security problems in 1.0.0.

### Security

- Table and column names can no longer run code, alter the SQL that the tool sends, or cause files to be written outside the output directory. In 1.0.0, analyzing a database with specially crafted names could do all three.
- `tdw validate` reads the file it checks and no longer runs it. Pass `--run` to run a generator that you trust.
- Passwords in connection strings are kept out of error messages, API responses and logs.
- The REST API answers only requests addressed to the local machine, refuses requests from other origins, and will not listen on a public address unless started with `--allow-remote`.

### Fixed

- Generated rows now follow the type, length, precision and allowed values of each column, and its unique constraints. In 1.0.0, many rows were refused by PostgreSQL.
- Foreign keys are filled from rows that exist, including composite keys, references within one table, and one-to-one relations.
- A database that cannot be read, or that has no tables, is reported as an error. 1.0.0 wrote generators for a made-up schema and reported success.
- A plain `postgresql://` connection string works with SQLAlchemy 2.1.
- All tables are analyzed. 1.0.0 stopped after twenty without saying so.
- The same seed gives the same rows on any day and on any operating system.

### Added

- `tdw deploy` writes `generate.py`, which produces linked data for every table as JSON, CSV or SQL.
- `tdw deploy` checks the generated rows against the schema, lists what the database would refuse, and exits with code 3 in that case.
- `--schema` selects a PostgreSQL schema other than the default one.
- `--force` allows `tdw deploy` and `tdw demo` to overwrite existing files. Without it they stop.
- The REST API can create generators, generate data, validate a generator and list starting templates.

### Changed

- The seed belongs to `generate.py` and to the generator classes. `tdw deploy --seed` is gone, because the generated code no longer depends on a seed.
- Generated SQL for PostgreSQL carries the schema name and moves the table's sequence past the inserted rows.
- API requests with unknown fields are refused.

### Removed

- The `tdw team` command and the team endpoints of the API.
- The files `.env.template` and `contribution_guide.yaml` from the output of `tdw deploy`.
- The `aiofiles` dependency.

## 1.0.0

First public release.
