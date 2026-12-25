## Problem Statement & Background

Multi-tenant campaign orchestration often couples workflow control planes tightly to specific industry verticals, ad-network SDKs, AI media backends, and edge attribution routers.

## Personal Role & Delivery Capacity

Saheed served as Principal Architect & Implementer for campaign-engine, designing the hexagonal ports-and-adapters core, Go control plane, Python ad and media worker, and edge attribution surfaces.

## Core Technical Constraints & Architectural Decisions

Built for standalone execution on workstation or Linux VPS nodes with dual-profile persistence (local-sqlite for dev/test and postgres-river with Row-Level Security for production), mandatory validate_only ad-mutation preflight, and PAUSED-over-REMOVED spend safeguards.

## Delivered System Topology & Technologies

Go control plane (services/campaign-api), Python 3.12 ad and media worker, TypeScript 3-mode edge attribution worker (edge/cts-campaign-edge), Astro 7 tenant portal (apps/portal), and dual-profile SQLite/PostgreSQL+River storage.
