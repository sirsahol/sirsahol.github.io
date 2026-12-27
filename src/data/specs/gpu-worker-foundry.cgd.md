## Problem Statement & Background

Application-owned GPU workloads require centralized provisioning, cost-limit enforcement, lease tracking, and verified cleanup against supplier inventory.

## Personal Role & Delivery Capacity

Saheed served as Principal Architect & Implementer for `gpu-worker-foundry`, designing the Go lifecycle control service, budget/lease accounting, supplier adapters, authenticated cancellation fencing, scoped audit retention, and cloud control host deployment.

## Core Technical Constraints & Architectural Decisions

- **Control-Service Inventory Authority**: The Go control service owns supplier mutations and verifies cleanup against inventory, enforcing application-reviewed profiles, cost limits, credential isolation, admission policy persistence, and revision-pin verification.
- **Authenticated Cancellation Fence**: Enforces full-identity cancellation fencing (`controller/cancellation_fence.go`, `controlplane/handler.go`) across worker lease states and disk persistence.
- **Scoped Audit & Durable Reporting**: Implements scoped report snapshot feeds, GCS reporting heartbeats, a dedicated reporting receiver service, scoped audit retention, and scheduled systemd audit backup/restore across source rotation (`reporting/audit_backup.go`).
- **Multi-Provider GPU & Mirror Adapters**: Parameterized provider adapters spanning RunPod inventory and multi-account Colab mirrors with mirror reaper tests (`providers/colab.go`, `providers/runpod_inventory.go`).

## Delivered System Topology & Technologies

Go control plane and worker packages (`broker`, `client`, `controller`, `controlplane`, `providers`, `cipsettlement`, `reporting`, `worker`, `cmd/foundryctl`) with `budget.go`, `lifecycle.go`, `provider.go`, `cancellation_fence.go`, `audit_backup.go`, and free-tier `e2-micro` control VM auto-shutdown scripts.
