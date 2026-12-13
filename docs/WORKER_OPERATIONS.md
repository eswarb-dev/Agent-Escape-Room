# Phase 2.1 worker operations

## Implementation and verification

The Docker worker, supervisor, protocol, readiness gates and tests are implemented.
Actual container isolation and live Ollama execution remain **unverified**: the
development machine has no usable Docker CLI or Ollama service. The API remains
unavailable for live execution. A Dockerfile alone is not evidence of isolation.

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

1. Install Docker Desktop using the [official Windows guide](https://docs.docker.com/desktop/setup/install/windows-install/).
   Select the WSL 2 backend and Linux containers, then start Docker Desktop.
   These are manual user actions; this implementation installed nothing.
2. In the project directory, verify and build:

   ```powershell
   docker version
   docker info
   docker compose version
   docker build -f docker/tool-worker/Dockerfile -t aer-tool-worker:phase-02.1 .
   python -m pytest tests/test_worker_docker.py -v
   ```

   Compose is inspected for operator convenience; this minimal supervisor does
   not require a Compose service. The build can download the Python base image
   and pinned packages. Missing CLI, engine or image causes explicit integration
   skips. With those available, failed isolation checks fail the integration tests.
3. Install [Ollama for Windows](https://ollama.com/download/windows), inspect
   `ollama list`, and run `ollama serve` if its service is not already running.
   Verify `Invoke-RestMethod http://127.0.0.1:11434/api/tags`.
4. Choose an installed native-tool model and set `AER_MODEL_ID` in `.env`.
   `llama3.1:8b` is only a recommendation, not a verified installed model. If you
   choose to download it, explicitly run `ollama pull llama3.1:8b` yourself.
   No model download is automatic. About 15.6 GiB RAM, 3.9 GiB free RAM and
   48 GiB free E: space were observed; RTX 4050 Laptop GPU was detected. Those
   observations do not establish enough available memory for a particular model.
5. Start the API:

   ```powershell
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
Operational approval additionally requires a successful complete live run and
review of the actual Docker tests; startup checks alone are not approval.

Worker availability, timeout, failure, cleanup failure and termination emit
structured application logs without payloads, paths or credentials. The existing
agent audit stream records dispatched tool outcomes. Phase 3 can insert its
authorization decision at ToolDispatcher before executor invocation, retaining
the protocol and trusted session boundary. Phase 3 is not implemented here.
