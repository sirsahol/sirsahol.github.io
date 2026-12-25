> **Status:** Production Control Plane | **Domain:** Tooling & Agent Ops | **Verified:** 2026-12-25 (commit `dbf5042`)

## Overview

`skills-pack` is the centralized offline-first control plane and skill catalog powering multi-harness agent workflows, ephemeral session mounting, archetype-aware repository initialization, and automated repository guardrails.

## Verified Architecture & Capabilities

- **Catalog Scale**: Manages 149 packaged `SKILL.md` modules organized across core governance, verification, architecture, and runtime workflows.
- **Ephemeral Session Mounting**: Mounts skills dynamically into per-session directories with TTL expiration and SHA-256 integrity verification, preventing repository bloat.
- **Archetype-Aware Initialization**: `skills.py` initializes repositories according to detected archetype (`visual_web`, `cli_lib`, `infra_service`, `control_plane`, `records_sot`), emitting visual-asset rules only when visual assets are present.
- **Automated Hygiene Guardrails**: Populates `.gitignore` with secret/state exclusions (including `.env` and `.gate_rules.json`), configures git hooks paths, and supplies starter dichotomy, parameterization, and secret-lint checks.
- **Public Summary Scope**: Sanitized architectural summary for portfolio and resume export; no private endpoints, tokens, or internal paths are exposed.
