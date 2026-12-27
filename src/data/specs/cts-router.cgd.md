## Problem Statement & Background

Software engineers and AI application developers in emerging markets and global environments face fragmented access to frontier model providers, prohibitive international card payment restrictions, and privacy risks associated with persistent logging of prompt payloads. CTS Router was engineered as a high-throughput, OpenAI-compatible developer portal and model routing gateway providing transparent cached-input pricing, regional fiat checkout, non-custodial crypto settlement, and zero-retention transit.

## Personal Role & Delivery Capacity

Principal Architect and Full-Stack Implementer. Designed and developed the Next.js 16 / React 19 web portal, fail-closed Google SSO and dual-credential console, cryptographic API key issuance engine, native BIP-84 SegWit address derivation pipeline, Paystack payment integration, WebGL2 optical switchboard, and SSOT-generated public model catalog API. Configured live deployment and radiometry monitoring at `router.creativetechstudios.org`.

## Core Technical Constraints & Architectural Decisions

- **Fail-Closed Auth & Dual-Credential Console**: Enforced fail-closed Google SSO authentication with automated UUIDv7 wallet creation, instant NGN 300 complimentary developer signup credits, and server-verified first-key bootstrapping with coarse-pointer HUD accessibility compliance.
- **Dual-Currency Billing Architecture**: Integrated regional fiat checkout via Paystack (cards, bank transfer, USSD in Nigerian Naira) alongside native on-chain Bitcoin (BTC) and Litecoin (LTC) top-ups using BIP-84 native SegWit derivation (`bc1q...`, `ltc1q...`), avoiding third-party crypto custody.
- **Ephemeral-Transit Guard Pipeline**: Integrated lightweight transit guard sanitization providing prompt injection filtering and sensitive entity redaction in ephemeral memory buffers without durable disk persistence of prompt payloads, paired with `sk-cts-[tier]-[hex32]` HMAC SHA-256 keys.
- **SSOT-Generated Public Model Catalog**: Implemented strict catalog validation where `GET /api/v1/models` serves an SSOT-generated catalog with live SWR refresh, filtering candidate routes against verified provider availability, approved positive pricing, and active status.
- **Obsidian Sapphire & WebGL2 Visual Architecture**: Built with Next.js 16, React 19, and Tailwind CSS v4, featuring an Obsidian Sapphire circadian theme, responsive mobile navigation drawers, a WebGL2 3D optical switchboard and lattice-manifold visualization, and real-time radiometry telemetry (`/console/radiometry`).

## Delivered System Topology & Technologies

CTS Router operates as the client-facing gateway front-end connected to `platform-core` backend infrastructure:



- **Runtime Technologies**: Next.js 16 (App Router, Turbopack), React 19, Tailwind CSS v4, TypeScript, WebGL2, PostgreSQL (via `platform-core` data plane).
- **Billing Integrations**: Paystack API, BIP-84 Hierarchical Deterministic wallet derivation for BTC and LTC.
- **Compatibility**: Drop-in support for OpenAI Python/Node SDKs, Claude Code CLI, and Cursor IDE custom model endpoints.
