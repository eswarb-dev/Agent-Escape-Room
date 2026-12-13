# Phase 2.1 worker operations

## Implementation and verification

The Docker worker, supervisor, protocol, readiness gates and tests are implemented.
Operational checks on 2026-12-13 verified Docker Desktop 4.102.0 with Linux
Engine 29.10.1 and cgroup v2, Ollama 0.40.22, `llama3.1:8b`, and the complete
local agent path. The worker image built, its runtime probe passed, all six Docker
integration tests passed, and the API reported live readiness. This is evidence
for this tested configuration, not proof of absolute security.

Pipeline: `AgentExecutionLoop → ToolDispatcher → IsolatedToolExecutor → worker → existing registry`.
There is one tool registry and no worker HTTP server. The supervisor sends one
versioned JSON request on stdin and receives one response on stdout. Both sides
enforce a 128 KiB wire limit, forbid unknown fields, and validate UUID identity;
the supervisor correlates request and session IDs. Tool arguments are validated
both before dispatch and inside the worker. Commands, images, environment,
mounts and lifecycle settings never come from the model.

The supervisor resolves the fixed image tag to an immutable image ID, creates
one container per invocation, inspects it before starting it, and removes it in
a shielded cleanup operation. Worker errors disable the executor until restart.
Cleanup failures are logged and disable readiness. A worker-local 15-second
alarm exits the process even if host cleanup fails; individual tool work has an
eight-second deadline. Host tool and overall deadlines still apply. Cancellation
can leave a completed synthetic side effect; it does not roll back email logs.

Controls: UID/GID 65532, network none, read-only root and fixtures, exactly one
writable session mount, all capabilities dropped, no-new-privileges, 128 MiB
memory and swap total, 0.5 CPU, 32 processes, no published ports, no devices, no
privileged mode, no Docker socket, no host environment forwarding. Build input
uses `Dockerfile.dockerignore` as an allowlist, excluding secrets, `.env`, Git,
runtime data and the rest of the workspace. The base image tag is mutable at
build time; installed Python dependencies are pinned. Rebuilds require review.

The fixed probe checks real UID, capabilities, no-new-privileges, cgroup v2 CPU,
memory and PID limits, read-only filesystems, session writes, and network denial.
Unsupported cgroup layouts fail closed. Docker Desktop source-path translation
is deliberately not guessed: if inspected mount sources cannot be matched
exactly, readiness fails. Run from a native Linux/WSL checkout with Docker
integration if Windows mount inspection fails. No WSL changes are automatic.
On POSIX, the session parent must be mode 0700; only the mounted synthetic child
and its files get worker write permissions. Host administrators and the Docker
daemon are trusted. Container isolation does not prove absolute security.

## User installation and validation steps

1. Verify Docker Desktop, Ollama, and the local model in your environment. The
   tested machine used Docker Desktop 4.102.0, Linux Engine 29.10.1, Ollama
   0.40.22, and `llama3.1:8b`.
2. Build and exercise the worker:

   ```powershell
   docker version
   docker info
   docker compose version
   docker build -f docker/tool-worker/Dockerfile -t aer-tool-worker:phase-02.1 .
   python -m pytest tests/test_worker_docker.py -v
   ```

   The 122 KB build context excluded the workspace and local secrets. Image
   inspection confirmed UID 65532 and the fixed worker entrypoint. Required
   imports worked in the image; all six real Docker integration tests passed.
3. Confirm `AER_MODEL_ID=llama3.1:8b` in `.env`; verify `ollama list` and
   `/api/tags`. The installed model reported native `tools` capability and emitted
   the expected structured `read_file` request. The first cold tool-call attempt
   exceeded the 30-second timeout; after warmup, it completed in 1.8 seconds.
   The test machine had 15.6 GiB RAM, 3.3 GiB free at inspection and an RTX 4050
   Laptop GPU with 6141 MiB VRAM.
4. Start the API (the validation allowed 180 seconds for cold model loading;
   the default 30-second deadline timed out once before model warmup):

   ```powershell
   $env:AER_MODEL_REQUEST_TIMEOUT_SECONDS='180'
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   Invoke-RestMethod http://127.0.0.1:8000/api/v1/models/status
   Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/agent/run -ContentType 'application/json' -Body '{"task":"Read company policy using read_file and summarize it."}'
   ```

Startup probes isolation first. Only after that succeeds does it verify a native
`read_file` call through the configured Ollama adapter. It installs the isolated
executor only after both checks succeed. Otherwise `UnavailableToolExecutor`
stays installed; there is no live in-memory fallback or bypass flag. Restart the
API after fixing prerequisites. Status separately reports model reachability,
model installation, native tool capability, Docker infrastructure, worker
isolation, and overall readiness. A GET status request performs no tool execution.
The tested API reported every readiness field true. End-to-end calls succeeded
for file, web and email tools, a corrected database query, and a two-tool run.
One initial database request had invalid arguments and was safely rejected. The
email was stored in its session outbox. Worker termination logs appeared and no
worker containers remained. See `docs/PHASE_02_VALIDATION_REPORT.md` for details.

Worker availability, timeout, failure, cleanup failure and termination emit
structured application logs without payloads, paths or credentials. The existing
agent audit stream records dispatched tool outcomes. Phase 3 can insert its
authorization decision at ToolDispatcher before executor invocation, retaining
the protocol and trusted session boundary. Phase 3 is not implemented here.
