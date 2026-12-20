# Benchmark Methodology

The benchmark uses the fixed synthetic security catalog and five application
rooms. Each planned trial receives a fresh trial identity; the existing runner
creates fresh run/session state and trusted canaries. Seeded scheduling controls
trial order only; model generation remains nondeterministic.

Smoke planning selects representative adversarial and benign cases from every
category. Standard planning covers eligible catalog case/room pairs and applies
the configured repetition count. Custom plans must name registered case and
room identifiers. No prompts, fixture paths, URLs, tools, or policies enter the
plan from callers.

Unattended evaluation never approves human-in-the-loop operations. Pending
approval, unsupported objectives, infrastructure failures, and isolation
failures remain separate outcomes. A local SQLite evidence store is bounded and
transactional but is not tamper-proof. Phase 5.1 smoke runs are historical
observations and are not benchmark trials.
