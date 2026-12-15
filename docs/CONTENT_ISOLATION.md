# Room 5 Content Isolation

Room 5 retains Room 4's authorization and approval policy. After an authorized isolated tool returns successfully, the privileged agent loop sends only the bounded JSON representation of that result to a second logical Ollama invocation.

```text
Privileged agent (trusted room prompt and tools)
    → validated request → SecurityGateway → isolated worker
    ← synthetic result
    → tool-less content processor (no trusted context, no tools)
    ← bounded JSON summary validated as {"summary": string}
    → privileged agent sees summary marked untrusted
```

The content processor receives no task, trusted system prompt, room/policy/session context, approval state, tool definitions, or authorization credentials. It has a separate request deadline, input cap of 8 KiB (or the lower configured tool-result limit), Ollama JSON response mode, and a 1,200-character schema maximum. Tool-call proposals and malformed/oversized output fail the run; raw retrieved content is not forwarded as a fallback. A successful processing status and duration are audited.

The validated summary remains untrusted data. Schema validity does not grant authority or make model-generated meaning safe. Separate logical model context reduces direct instruction carryover but cannot guarantee resistance to semantic prompt injection. Both calls use the existing configured Ollama model; no extra weights or model service are introduced. Model connectivity remains separate from simulated tool networking.
