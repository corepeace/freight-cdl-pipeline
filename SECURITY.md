# Security Policy

## Scope

This is a public repository containing data-pipeline code, a MySQL schema and
loaders, analysis scripts, and derived public datasets (BTS FAF5, BLS QCEW,
FMCSA). It holds no credentials, and no live database is required: the
dashboard export runs entirely from the CSVs in this repo (`DATA_SOURCE=files`).

If you connect the loaders to your own MySQL instance, supply credentials
through the `DATABASE_URL` environment variable or a local
`CrossWalk/db_config.env` file (both are gitignored). Never commit `.env`
files, connection strings, or passwords.

## Reporting a Vulnerability

If you find a security issue (for example, an exposed credential or a
vulnerable dependency), please **do not open a public issue**. Use GitHub's
private vulnerability reporting on this repository ("Security" tab →
"Report a vulnerability"), and we'll respond as soon as we can.
