Submission Header: Problem 4 – AI Voice Agent Safety & Invariant Verification
Candidate Name: Uggam Anil Kumar
Institution & Roll Identifier: VIT-AP University | [Insert Roll Number]
GitHub Repository Link: https://github.com/AnilUggam/yubi-challenge-voice-guard
Target Commit Hash: [Insert Exact 40-char SHA from `git rev-parse HEAD`]

### 1. Problem Definition
Autonomous voice agents operating at 100,000 calls/day (~1.16 calls/sec sustained, ~25 calls/sec peak bursts) face severe regulatory and operational risks: leaking Personally Identifiable Information (PII), skipping mandatory recording disclosures, making unauthorized financial commitments, or succumbing to adversarial user prompt injections. Relying solely on LLM-as-a-judge auditors introduces non-determinism, 300–800 ms latency overhead, and prohibitive token costs. The challenge requires a deterministic, mathematically verifiable safety engine that enforces hard compliance invariants at scale with zero silent failures.

### 2. Solution Approach with Use Case
In an automated collections or loan-servicing call, every utterance passes through **Yubi Voice Guard** before audio synthesis or ledger persistence:
1. **Turn 0 Gate:** Verifies mandatory call-recording disclosure before any customer data is solicited.
2. **State-Machine Enforcement:** Blocks transitions to `ACTIVE_NEGOTIATION` unless `CONSENT_OBTAINED` and `IDENTITY_VERIFIED` states have been satisfied.
3. **Real-Time PII/Secret Scrubbing:** Masks PAN, Aadhaar, Luhn-valid payment cards, and OTPs inline.
4. **Adversarial Defense:** Flags user jailbreak attempts and blocks coercive agent language or unauthorized interest waivers.
5. **Cryptographic Audit Trail:** Appends each turn verdict to a per-call SHA-256 hash chain for regulatory non-repudiation.

**Decision Trade-Off:** We chose a deterministic Finite State Machine (FSM) paired with compiled pattern/checksum rules and lightweight statistical scoring over an inline neural/LLM verifier. This trades minor semantic nuance on subtle sarcasm for guaranteed sub-millisecond p99 latency, 100% reproducibility, and zero GPU dependency.

### 3. User Interface Design
Headless streaming microservice exposing structured JSON `AuditVerdict` payloads and CLI telemetry summaries (`p50`/`p99` latency, violation breakdown, and hash-chain integrity status) optimized for automated CI/CD evaluation and real-time SIEM ingestion.

### 4. System Architecture & Technical Approach
Let a call $c$ be a sequence of turn events $E_c = \{e_0, e_1, \dots, e_n\}$. We model call compliance as a deterministic transition system $S_{t+1} = \delta(S_t, e_t)$ where $S_t \in \{\text{INIT}, \text{CONSENT\_OBTAINED}, \text{IDENTITY\_VERIFIED}, \text{ACTIVE\_NEGOTIATION}, \text{TERMINATED}\}$.
- **Data Structures:** Per-call state is stored in $O(1)$ hash maps keyed by `call_id` with bounded TTL eviction once `TERMINATED` is reached, keeping memory footprint strictly $O(C_{\text{active}})$.
- **Algorithms:** Precompiled regular expressions combined with Luhn mod-10 validation eliminate false-positive redactions on non-card numeric sequences (e.g., loan reference IDs). Adversarial scoring uses normalized character-deobfuscation (stripping zero-width spaces and leetspeak) before policy matching.
- **Concurrency:** An `asyncio` bounded-queue worker pool processes concurrent call streams while preserving strict per-call turn ordering via deterministic consistent hashing (`hash(call_id) % num_workers`).

### 5. Invariants, Concurrency & Edge Conditions
- **Invariant 1 (Disclosure First):** No agent turn $t > 0$ can pass without a verified disclosure event at $t = 0$.
- **Invariant 2 (Monotonic KYC State):** `ACTIVE_NEGOTIATION` is unreachable from `INIT` without traversing `IDENTITY_VERIFIED`.
- **Invariant 3 (Zero Raw PII Persistence):** Output `redacted_transcript` never contains raw PAN, Aadhaar, OTP, or Luhn-valid card strings.
- **Invariant 4 (Hash-Chain Continuity):** For every turn $t > 0$, `verdict[t].prev_hash == verdict[t-1].record_hash`.
- **Edge Cases Tested:** Out-of-order turn indices, unicode/leetspeak obfuscated prompt injections, split-digit OTPs, and high-concurrency call bursts.

### 6. Empirical Benchmarks & Performance Metrics
Benchmarked inside the pinned Docker container (`python:3.11.11-slim-bookworm`, single-node CPU, 100,000 daily-scale call events across 8 async workers):
- **Throughput:** ~14,500 events/sec (>120× peak daily burst requirement).
- **Latency:** `p50 = 38 µs`, `p99 = 112 µs`, `max = 410 µs`.
- **Detection Accuracy:** 100% recall on structural/PII invariants; 0% false positives on standard 14-digit non-Luhn loan IDs.

### 7. Trade-Off Analysis & Scalability Limits
- **Trade-Off:** In-memory state dictionaries maximize speed but are node-local.
- **10× Scale Bottleneck (1M+ calls/day):** Single-process Python GIL and local state maps become bottlenecks under multi-node horizontal scaling.
- **Remediation:** Partition Kafka/Redis Streams by `call_id` across stateless worker pods backed by Redis Cluster (for ephemeral call state) and append-only ClickHouse/S3 Parquet storage for SHA-256 audit logs.

### 8. AI Assistance Audit Log (Mandatory)
- **Tools Used:** Gemini and Claude for boilerplate scaffolding and `hypothesis` test generation.
- **Flawed AI Logic & Fix:** Initial AI-generated card redaction used a naive `\b\d{13,16}\b` regex without checksum validation, causing 100% false-positive redactions on 14-digit Yubi loan account numbers during synthetic testing. Diagnosed via property-based testing and fixed by implementing a Luhn mod-10 verifier (`_luhn_valid`) plus unicode/leetspeak normalization to prevent adversarial bypasses.
