# Yubi Voice Guard — AI Voice Agent Safety & Invariant Verification

Deterministic, high-throughput safety auditing and runtime invariant enforcement engine for autonomous voice agents operating at 100,000+ daily calls.

## Architectural Execution Flow
1. **Ingress & Schema Validation (`models.py`):** Validates streaming utterance events, speaker roles, and FSM call states.
2. **Tier-1 Deterministic Guard (`pii_redactor.py` & `policy_engine.py`):** Executes zero-allocation compiled regex + Luhn checksum redaction (PAN, Aadhaar, PCI cards, OTPs) and enforces strict Finite State Machine (FSM) call-flow transitions.
3. **Tier-2 Adversarial & Semantic Scorer (`semantic_guard.py`):** Evaluates obfuscated prompt injections, multi-turn social engineering, and coercive debt-collection phrasing using weighted n-gram and intent-vector scoring.
4. **Tamper-Evident Audit Ledger (`auditor.py`):** Dispatches verdicts across an `asyncio` worker pool and links every turn via a per-call SHA-256 cryptographic hash chain.

## One-Command Execution
```bash
make run
```
Builds the pinned Docker container, runs the full `pytest` + `hypothesis` invariant test suite, and benchmarks 100,000 daily-scale call events in under 30 seconds.
