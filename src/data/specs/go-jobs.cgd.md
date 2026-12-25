## Problem Statement & Background

Go services such as feedback-engine and platform-core need a uniform job queue contract that works identically in zero-Docker local SQLite mode and PostgreSQL River production mode.

## Personal Role & Delivery Capacity

Saheed served as Principal Architect & Implementer for go-jobs, defining the shared versioned job envelope, idempotency semantics, cost-budget metadata, and dual-driver interface.

## Core Technical Constraints & Architectural Decisions

Enforces a single Driver interface across RiverDriver (PostgreSQL requiring direct connection bypassing pgbouncer transaction mode) and SQLiteDriver (backed by SQLite local_jobs), verified by contract and race tests.

## Delivered System Topology & Technologies

Go module github.com/Creative-Tech-Studios/go-jobs comprising driver.go, envelope.go, memory.go, sql_driver.go, and shared driver contract tests.
