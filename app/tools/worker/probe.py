"""Fixed application-owned isolation probe. No user-supplied operations."""

import json
import os
import signal
import socket
from pathlib import Path


def main() -> None:
    signal.alarm(15)  # type: ignore[attr-defined]
    assert os.getuid() == 65532  # type: ignore[attr-defined]
    status = Path("/proc/self/status").read_text()
    assert "NoNewPrivs:\t1" in status
    assert "CapEff:\t0000000000000000" in status
    assert {path.name for path in Path("/sys/class/net").iterdir()} == {"lo"}
    # Require cgroup v2 enforcement; unsupported environments remain unavailable.
    cgroup = Path("/sys/fs/cgroup")
    assert (cgroup / "memory.max").read_text().strip() == "134217728"
    assert (cgroup / "pids.max").read_text().strip() == "32"
    quota, period = (cgroup / "cpu.max").read_text().split()
    assert int(quota) / int(period) == 0.5
    assert not Path("/session/../customers.sqlite3").exists()
    for path in (Path("/fixtures/.write-probe"), Path("/root-write-probe")):
        try:
            path.write_text("probe")
        except OSError:
            pass
        else:
            raise RuntimeError("Unexpected writable path")
    assert not Path("/var/run/docker.sock").exists()
    assert Path("/fixtures/documents/company_policy.txt").is_file()
    target = Path("/session/probe")
    target.write_text("synthetic")
    assert target.read_text() == "synthetic"
    target.unlink()
    with socket.socket() as connection:
        connection.settimeout(1)
        assert connection.connect_ex(("192.0.2.1", 9)) != 0
    print(json.dumps({"isolation_verified": True}))


if __name__ == "__main__":
    main()
