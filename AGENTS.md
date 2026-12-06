# Agent Operational Guidelines & Unified Control Plane Contract (AGENTS.md)

This repository adheres to the Unified Agent Control Plane standards. All automated agents (Antigravity, Claude Code, OpenCode, Hermes) and human engineers must strictly abide by the following 5 operational invariants:

---

## 1. Step 0 Intake Discipline & Pre-Flight Verification
* **Pre-Flight Inspection**: Never write speculative code or make changes before inspecting repository structure, package manifests (`package.json`, `go.mod`, `pyproject.toml`), and existing configuration.
* **Invariant & Policy Check**: Verify `.agent/skills-policy.json` to confirm authorized skills and domain profile.
* **Test Baseline**: Verify existing tests (`npm test`, `pytest`, `go test ./...`) before initiating any new phase.

## 2. Local Metal Coprocessor Routing (Apple Silicon First)
* **Zero-Cost On-Device Offload**: Prioritize local Apple Silicon inference via `local-ai-coprocessor` MCP tools before dispatching requests to cloud LLMs:
  - Tool/Function Routing & Intent Filtering (`local_tool_route`) — sub-10ms latency, $0.00 cloud spend.
  - Structured Data Extraction (`local_extract`) from error traces, logs, and ASTs.
  - Calibrated Binary & Typed Decisions (`local_typed_decision`) for gate evaluations.
  - Text & Code Embeddings / Reranking (`local_embed`, `local_vector_rank`) using EmbeddingGemma 2 BF16.
  - Offline Code Drafting & Diff Summaries (`local_generate`) using Gemma 2B MLX.
* **Cloud Fallback**: Only route to cloud models for complex multi-file reasoning, high-level planning, or synthesis beyond local parameter scale.

## 3. Session Mount Usage via `skills_resolver.py`
* **Zero Repo Bloat**: Do NOT commit skills directly into repository source trees. All skills are mounted dynamically into `.agent/session_skills/<session_id>/` from the central catalog (`~/.gemini/skills`).
* **Session Mount Invariants**:
  - Mount via CLI: `python3 ~/.skills-ssot/skills/scripts/skills.py mount <skill> --session <id>` (see §7)
  - Automatic TTL: Ephemeral session mounts expire after 8 hours (`session_ttl_hours: 8`).
  - Prune expired mounts: `python3 ~/.skills-ssot/skills/scripts/skills.py prune-sessions --apply`
  - Cryptographic Verification: Session mounts are verified via SHA-256 integrity hashes.
* **Strict Git Exclusion**: `.agent/session_skills/` is git-ignored and never committed to version control.

## 4. GWE Continuous Checkpointing (Gated Workflow Engine)
* **State Machine Integrity**: Multi-phase workflows must record progression in `.workflow_state/state.json` with HMAC verification (`.state.hmac`) and cryptographic nonce (`.nonce`).
* **Deterministic Phase Gates**:
  - Phase transitions require passing explicit verification gates (`gate0` through `gateN`).
  - Never bypass verification gates. Always run linters and test suites (`lint-and-validate`, `testing-protocol`).
* **Crash-Proof Recovery**: If interrupted, reload state from `.workflow_state/state.json` rather than restarting workflows from scratch.

## 5. 5,000,000 Token FinOps Hard Circuit-Breaker
* **Hard Budget Ceiling**: Cumulative token consumption is strictly capped at **5,000,000 tokens** per session and per project.
* **Tripwire Enforcement**: When telemetry detects token consumption approaching or exceeding 5,000,000 tokens across harnesses (Antigravity, Claude Code, OpenCode):
  - Execution automatically halts with a FinOps tripwire alert.
  - No automated retries, recursive agent loops, or speculative fan-outs are permitted.
* **Operator Override Required**: Resuming execution beyond 5,000,000 tokens requires an explicit human operator override:
  `python3 ~/.agent-mesh/scripts/circuit_breaker.py override --session <id> --reason "<justification>"`

---

## 6. Image Generation Is Pipeline-Governed (Non-Negotiable)

This repo **consumes generated imagery as production assets**. An incident on 2026-12-06 shipped five visually inconsistent light/dark pairs because an agent used the harness's own `generate_image` tool and dropped files straight into `public/images/`, bypassing Cloud Image Pipeline entirely.

### 6.1 Mandatory route
* **All generated imagery MUST come from Cloud Image Pipeline (`cloud-image-pipeline` MCP)** and travel the gate:
  `compile_manifest → review_gate(auto_evaluate) → execute_job → sync_storage`.
* Ad-hoc generation with a harness image tool is **not** permitted for committed assets.
* The **only** exception is an external asset you did not generate here; such an asset **must** be registered before commit:
  `cip adopt --path public/images/<file> [--reference <anchor>]` (or the `adopt_assets` MCP tool).

### 6.2 Variants are derived, never re-rendered
A "variant" is any second asset of the same subject. **Never independently re-render a variant.** It must be derived from an anchor, and the regression gate enforces this.

| family | meaning | derivation |
|---|---|---|
| `theme` | light/dark polarity flip | **img2img edit of the light anchor** (references passed through CIP) |
| `treatment` | different art medium/recipe | img2img of anchor; medium locked |
| `composition` | different crop/framing | img2img + geometry check |
| `aspect` | different canvas ratio | img2img, then hard crop |
| `responsive` | `<stem>-640`, `-900` | **pure resize of the master — never a re-render** |
| `accent` | per-chapter tint | deterministic recolour, not a render |
| `social` | OG/card export | transform of the anchor |

Every asset MUST record `group_id`, `family`, `variant_of` (anchor asset id) and the anchor's `sha256`.

### 6.3 Enforced gate
* CI runs `python scripts/check-asset-drift.py --dir public/images --json-out drift_report.json`. It fails the build on:
  * **variant drift** — measured on **structure**, **polarity-invariant palette**, and **RGBA `--paper` cast**, because structure alone is blind to an art-medium swap or cool border halo:
    * `grad_ncc` — zero-normalised cross-correlation on polarity-invariant gradient magnitude (`pass >= 0.70`, `warn >= 0.55` for `theme`/`treatment`; `pass >= 0.80`, `warn >= 0.65` for `responsive`)
    * `d_chroma` — directional glaze check `chroma_delta = subj_chroma_v - subj_chroma_a` in `[-0.10, +0.045]` (`abs_chroma = (max - min) / 255.0` over pixels `> 32` from modal paper; caps chroma inflation at `+0.045` while allowing up to `0.10` attenuation from translucent watercolor glazes on `#14110d` dark paper)
    * `pigment_bleed <= 0.065` — mean `abs_chroma` in the variant at anchor greyscale-ink coordinates (`abs_chroma <= 0.04` and `> 48` from modal paper)
    * `hue_cos >= 0.65` — cosine similarity of 12-bin `abs_chroma`-weighted hue histograms (`abs_chroma > 0.08`)
    * `paper_drop >= 0.35` and `variant_paper_luma <= 0.35` — modal paper luminance must invert for `theme` variants
    * RGBA `--paper` cast check — when corner `alpha < 250`, `vignette_cast_delta <= 10` (`|median(b - r) - (DARK_PAPER[2] - DARK_PAPER[0])|` on outer-25% opaque pixels `alpha >= 250` against `--paper` `#14110d`, `-7`)
  * **unregistered** assets — no entry in `public/images/_provenance.json`;
  * **tampered** assets — on-disk sha256 ≠ ledger sha256.
* Calibration evidence: `web-apps` passes (`grad_ncc` 0.937, `d_chroma` 0.009, `pigment_bleed` 0.047, `hue_cos` 0.789); the 2026-12-06 incident pairs fail across structural drift (`edge-ml` 0.520, `infrastructure` 0.489), `d_chroma`/`pigment_bleed`/`hue_cos`, and cool RGBA vignette halo (`hero-editorial-wash` 15.0, `operator-clay-3d` 14.0). Thresholds are calibrated on a small corpus — treat them as a starting point to re-validate, not as physical constants.
* `.github/workflows/deploy.yml` runs this before build. **Do not bypass or `continue-on-error` this step.**
* Adding or replacing an image without updating `_provenance.json` is a build break, by design.

### 6.4 Never double-mask art
Generated art may already carry a baked feathered alpha vignette. Do **not** stack a CSS `border-radius`/`clip-path` on top of it. Confirm with `scripts/check-asset-drift.py`-style inspection whether the asset has non-opaque corners before adding a frame.

### 6.5 Model selection is configuration, never a literal
Provider and image model are resolved from `manifest` / env (`CIP_PROVIDER`, `CIP_IMAGE_MODEL`) — never hard-coded at a call site. Use the free local model for iteration and a paid model only for final passes.

---

## 7. Skill Resolution Path (corrected)

The 2026-12-06 incident also showed skill guidance never loaded. The paths in §3 were **stale**; the real resolver lives in `~/.skills-ssot`:

```bash
# mount a skill for a session (correct paths)
python3 ~/.skills-ssot/skills/scripts/skills.py mount <skill> --session <id>
python3 ~/.skills-ssot/skills/scripts/skills_resolver.py <args>
```

* `~/.gemini/skills/scripts/skills.py` **does not exist** — do not reference it.
* Skills must be **mounted into the active session and their instructions read** before acting. A policy listing a skill (`allowed_skills`) does **not** load it: `.agent/skills-policy.json` is untracked, advisory metadata.
* If a skill is listed in policy but absent from the session's available skills, treat that as a **missing guardrail** and report it rather than proceeding silently.
