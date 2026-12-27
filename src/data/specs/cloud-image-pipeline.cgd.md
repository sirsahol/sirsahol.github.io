## Problem Statement & Background

Visual asset pipelines in production environments face a trade-off between managed API speed and open-weight diffusion control. Commercial APIs offer low latency but enforce strict content constraints and inflexible parameters; self-hosted GPU clusters provide full parameter freedom but risk runaway cloud compute costs, cold-start latency, and driver incompatibilities across diverse GPU microarchitectures.

## Personal Role & Delivery Capacity

Sole author and principal systems architect (`sirsahol`). Designed the multi-tier routing architecture, declarative recipe compiler, dual-channel watchdog monitor, Compute Unit budget engine, GCS/Colab/Vertex pull-worker orchestration, FastMCP tool integration, and FinOps spending safety mechanisms.

## Core Technical Constraints & Architectural Decisions

- **FinOps Spending & CU Budget Engine**: Automated per-job compute budget ceiling (`budget limit` tripwire) and parameterized duration-based Compute Unit (CU) budget engine with live overrides, enforced by an out-of-band watchdog process.
- **Model-Tag to GPU-Tag Capability Routing**: Declarative hardware capability routing (`tier:light-16g`, `tier:mid-24g`, `tier:heavy-64g`, `tier:frontier-96g+`) enforcing zero-loss `BF16` CPU offload vs. full VRAM residency and escalating oversized suites to Vast.ai (`ADR-0004`).
- **Colab Attach Daemon & Cloud Pull-Workers**: Paired browser-allocated high-VRAM Colab runtimes (`L4`/`A100`) with a durable `watch-colab` auto-attach daemon, canary keepalive, headless `T4` Compute Unit harvester (`run-headless-t4`), and unified GCS pull-worker across Vertex AI and Colab Enterprise (`ADR-0003`).
- **Microarchitecture Attention Invariant**: Standardized on native PyTorch Scaled Dot-Product Attention (SDPA) rather than flash-attention C++ extensions, eliminating CUDA driver compilation failures across NVIDIA Ampere, Ada, and Blackwell GPUs.
- **Fail-Safe SSH Allocation SLA**: Strict 45-second SSH handshake timeout for remote Vast.ai workers; triggers automatic instance teardown and alternative host failover upon stall.

## Delivered System Topology & Technologies

Multi-tier execution routing across managed endpoints, Colab attach/harvester workers, and on-demand GPU micro-VMs:



- **Runtime Technologies**: Python 3.11+, Pydantic v2, Click, PyYAML, Pillow, PyTorch SDPA, ComfyUI Headless, FastMCP, Google Cloud Storage.
- **Interfaces**: CLI entrypoint `cip` and native Model Context Protocol (MCP) server.
