# Repository Guidelines

## Project Structure & Module Organization

This repository is a Python 3.11+ package using a `src/` layout. Production code lives under `src/qua_trade/`, with contracts in `src/qua_trade/contracts/` and the CLI entry point in `src/qua_trade/cli.py`. Tests live in `tests/`. Requirement documents are in `docs/requirements/`, generated or exported schemas are in `docs/contracts/`, and experimental source material is kept in `prototypes/` until migrated. Codex coordination notes live under `agent_work/codex/` and are not production package code.

## Build, Test, and Development Commands

- `python3 -m pytest`: run the full test suite configured by `pyproject.toml`.
- `python3 -m pytest tests/test_contracts.py -v`: run contract-focused tests with verbose output.
- `python3 -m qua_trade.cli`: run the current CLI module locally.
- `python3 -m qua_trade.contracts.jsonschema`: export JSON Schemas to `docs/contracts/`.
- `ruff check src tests`: run lint checks if `ruff` is installed.

## Coding Style & Naming Conventions

Use 4-space indentation and standard Python naming: `snake_case` for functions, modules, and variables; `PascalCase` for pydantic models and enums. Keep modules focused by responsibility, following the existing split between `contracts`, future `transport`, `engine`, `checks`, and `reference` areas. Prefer explicit pydantic validation for public schemas over ad hoc parsing.

## Testing Guidelines

The project uses `pytest`. Name test files `test_*.py` and test functions `test_<behavior>()`. Add tests with any contract, CLI, schema, or validation change. For schema changes, verify both model validation and generated schema behavior where applicable. Keep fixtures in `tests/fixtures/` when shared by multiple suites.

## Commit & Pull Request Guidelines

The existing history uses short, direct messages such as `Add requirement docs and prototype scripts as source material`. Use concise imperative commits, for example `Add simulation contract models`. Pull requests should summarize purpose, list key changed areas, include test evidence, and call out schema or contract changes. Link related issues when available.

## Agent-Specific Instructions

Do not import candidate trading-system code; this repository validates candidates through black-box HTTP contracts. Do not remove `prototypes/` until equivalent production modules and tests exist. Keep coordination-only files under `agent_work/codex/`.
