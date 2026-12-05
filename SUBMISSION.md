Submission Header: Problem 4 – AI Voice Agent Safety & Invariant Verification
Candidate Name: Uggam Anil Kumar
Institution & Roll Identifier: VIT-AP University | 23BCE9355
GitHub Repository Link: https://github.com/AnilUggam/yubi-challenge-voice-guard
Frozen Commit SHA: Provided separately in the challenge submission form after the final commit.

### 1. Problem Definition
Voice agents can expose personal data, skip recording disclosures, make unauthorized promises, or follow adversarial instructions. The system must inspect utterances, enforce call-flow rules, and produce auditable results. This repository is a deterministic prototype, not a production deployment or guarantee of complete semantic detection.

### 2. Solution Approach with Use Case
For a loan-servicing call, each utterance is validated and checked:
1. Check the agent's first-turn recording disclosure.
2. Check monotonic turn ordering and the allowed call-state transition.
3. Scan and redact supported PAN, Aadhaar-like, OTP/PIN/CVV/passcode, and Luhn-valid card patterns.
4. Detect configured prompt-injection patterns after Unicode and basic leetspeak normalization.
5. Flag configured coercive phrases and unauthorized financial promises in agent output.
6. Return a structured verdict with violations, risk score, redacted text, latency, and a chained SHA-256 digest.

**Trade-off:** Rules are fast and repeatable, but miss subtle meaning, paraphrases, sarcasm, and novel attacks. Production needs separately evaluated semantic detection.

### 3. User Interface Design
Headless Python prototype; no HTTP API or graphical dashboard.

### 4. System Architecture & Technical Approach
A call is represented by a sequence of `UtteranceEvent` records. The policy engine maintains per-call state, disclosure status, expected turn index, terminal-call tombstones, and the current audit hash. Allowed transitions are explicitly represented as a finite-state machine. Pydantic validates event fields; compiled regular expressions and a Luhn checksum identify supported sensitive-data formats. The adversarial guard normalizes Unicode and common leetspeak substitutions before matching configured patterns.

Events are assigned to FIFO queues using a stable BLAKE2 hash of `call_id`. Each shard has a bounded asynchronous queue and worker. Events for one call therefore use the same queue and retain their input order. The policy checks themselves execute synchronously on the Python event loop; this implementation does not claim CPU-parallel processing.

### 5. Invariants, Concurrency & Edge Conditions
- **Disclosure:** An agent event cannot pass if the required first-turn disclosure is absent.
- **Turn order:** Only the next expected turn advances the trusted event cursor.
- **State integrity:** An invalid state transition is reported and does not change the trusted FSM state.
- **Terminal calls:** A terminated call ID is retained as a tombstone and cannot be reopened within the lifetime of the process.
- **PII output:** Supported detected patterns are redacted from the returned transcript.
- **Audit continuity:** Each verdict's `prev_hash` references the preceding digest for that call, including after termination.
- **Queue bounds:** Each shard queue has a configurable maximum size, applying backpressure to the producer.

Tests cover PII, non-Luhn references, hash continuity, invalid transitions, turn order, terminal replay, obfuscated injection, and bounded queues; they do not prove full compliance or 100% recall.

### 6. Empirical Benchmarks & Performance Metrics
A native Windows review run processed 100,000 synthetic events in 5.72 seconds (17,489 events/s). Measured policy latency was p50 38 µs, p99 95 µs, and maximum 114,594 µs. Environment: Windows 11 (10.0.26300), Python 3.13.5, 12 logical CPUs; 8 shards; one event per unique call ID; 25-event synthetic pattern cycle. The 12% blocked figure reflects this synthetic test mix, not real-world detection accuracy. These are native local results, not results from the pinned Python 3.11 Docker image. Docker build and container execution have not been verified.

### 7. Trade-Off Analysis & Scalability Limits
The in-memory design reduces lookup overhead but loses state and audit heads on process restart. Retaining terminal-call tombstones prevents call-ID reuse but consumes memory over the process lifetime. The asynchronous dispatcher provides bounded buffering and per-shard FIFO ordering, but synchronous Python policy evaluation is constrained by the GIL and does not provide CPU parallelism. At higher scale, partition events by `call_id` across worker processes or services and persist call state, terminal tombstones, and audit records in durable shared systems. Measure queue wait time and end-to-end latency before selecting the deployment topology.

### 8. AI Assistance Audit Log
- **Tools used:** Gemini and Claude were recorded in the initial development notes; ChatGPT was used for subsequent source review and targeted corrections. Add exact model/version identifiers if available.
- **Flawed AI logic and fix:** The original development notes report an AI-suggested card detector based on a broad digit-length regex. Synthetic loan-reference examples exposed false positives. The implementation was changed to apply a Luhn checksum before classifying a candidate number as a payment card. The relevant regression test verifies that a non-Luhn 14-digit loan reference remains unchanged.
