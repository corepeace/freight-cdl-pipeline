# Security Policy

## Supported Versions

This repository supports the current `main` branch only. This is a
small team project and is not independently versioned for
production use.

| Branch | Supported          |
| ------ | ------------------- |
| main   | :white_check_mark:  |

## Scope

This repo contains data pipeline code, SQL schema/loaders, and
analysis scripts connecting to a cloud-hosted MySQL instance (Azure / Aiven). It is
private to the project team and is not a public-facing application.
Sensitive items (DB credentials, connection strings) are kept out of
version control via `.gitignore` and loaded from a local
`db_config.env` (or legacy `aiven_config.env`) file — never commit credentials, `.env` files, or
connection details to this repository.

## Reporting a Vulnerability or Data Issue

If you find a security issue (e.g. accidentally committed
credentials, an exposed connection string, or a vulnerability in a
dependency) or a data-integrity issue (e.g. a loader bypassing the
FK/coverage pre-flight checks):

1. **Do not open a public issue** describing the exposure.
2. Contact the team directly:
   - Habib Chowdhury (Project Coordinator)
   - Jesus Castro (Database Lead)
   - James Sheppard (Visualization & Presentation Lead)
3. If credentials were exposed, rotate the affected database
   credentials immediately and update `db_config.env` locally —
   do not push the old or new credentials to the repo.

We'll acknowledge reports within 48 hours and aim to resolve
confirmed issues before the next scheduled team sync.
