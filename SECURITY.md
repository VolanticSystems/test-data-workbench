# Security

## Supported versions

Security fixes are made in the latest release. Version 1.0.0 has known vulnerabilities that are fixed in 1.1.0; see the [changelog](CHANGELOG.md).

## Reporting a vulnerability

Please report a suspected vulnerability privately, through "Report a vulnerability" on the [Security tab](https://github.com/VolanticSystems/test-data-workbench/security) of this repository. Do not open a public issue for it.

Include the version of the tool, the database engine, and the smallest schema or request that shows the problem. You will get an acknowledgement within five working days.

## What the tool treats as untrusted

Test Data Workbench reads databases that its user may not control, so it treats every table, column, schema and type name as untrusted input. Names reach generated code only as escaped strings, and file names are derived from a restricted form of them.

The REST API has no authentication. Run it on the machine that uses it. It answers only requests addressed to that machine and refuses requests from other origins.

`tdw validate` checks the structure of a generator file. It does not run the file unless `--run` is given, and it is not a review of whether untrusted code is safe to run.
