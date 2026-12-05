# Yubi Voice Guard — AI Voice Agent Safety & Invariant Verification

A deterministic safety-auditing prototype for autonomous voice-agent utterance events. It demonstrates policy checks for recording disclosure, call-state transitions, PII redaction, adversarial prompt patterns, and per-call audit hash chaining.

## Execution flow
1. **Schema validation (`models.py`):** Pydantic validates call IDs, turn indices, speaker values, timestamps, and call states.
2. **PII scanning (`pii_redactor.py`):** Compiled patterns identify PAN, Aadhaar-like identifiers, OTP/PIN/CVV/passcode strings, and Luhn-valid payment-card numbers. Matching values are redacted from the returned transcript.
3. **Policy evaluation (`policy_engine.py`):** Checks disclosure, turn ordering, allowed finite-state-machine transitions, coercive phrases, and unauthorized financial promises. Invalid state transitions do not update the trusted call state.
4. **Adversarial pattern checks (`semantic_guard.py`):** Unicode normalization, removal of format characters, and basic leetspeak normalization are applied before matching a small set of prompt-injection patterns. This is rule-based detection, not an ML intent model.
5. **Audit chain:** Each verdict links to the preceding per-call SHA-256 digest. The current implementation keeps state and audit heads in process memory; it is not a durable regulatory ledger.
6. **Shard dispatcher (`auditor.py`):** Call IDs are deterministically assigned to FIFO queues. Queues are bounded and async workers preserve the input order of events assigned to each shard. The policy evaluation itself is synchronous Python and is not CPU-parallelized.

## One-command execution
```bash
make run
```
Builds the Docker image using the fully pinned `requirements.lock`, runs the automated tests, and executes a 100,000-event synthetic workload. Benchmark numbers are printed by the program and must be measured on the machine used for evaluation; this repository does not claim fixed latency or throughput across environments.

## Development
```bash
python -m pip install -e '.[dev]'
pytest -q
python -m src.main
```

## Scope and production limitations
This is a single-process prototype. Production deployment would require durable shared storage for call state, terminal-call tombstones, and audit-chain heads; authenticated ingestion; retention controls; operational monitoring; and a measured multi-process or distributed execution design. Regex/pattern rules cannot guarantee detection of every semantic safety violation.
