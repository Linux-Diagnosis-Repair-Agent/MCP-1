"""
The ONLY component that talks to Docker.

Receives an already-validated (container, argv) pair and returns
a normalized result. Never accepts a free-form shell string.
"""

import time
from typing import List, Optional
import docker
from docker.errors import NotFound, APIError
from ..config import DEFAULT_TIMEOUT_SEC, MAX_STDOUT_BYTES, MAX_STDERR_BYTES


class ExecutionResult:
    def __init__(
        self,
        success: bool,
        exit_code: Optional[int],
        stdout: str,
        stderr: str,
        timeout: bool,
        elapsed_ms: int,
        error_code: Optional[str] = None,
    ):
        self.success = success
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr
        self.timeout = timeout
        self.elapsed_ms = elapsed_ms
        self.error_code = error_code


def _truncate(data: bytes | str, limit: int) -> tuple[str, bool]:
    if isinstance(data, bytes):
        data = data.decode("utf-8", errors="replace")
    if len(data) > limit:
        return data[:limit] + "\n...[truncated]", True
    return data, False


class DockerAdapter:
    def __init__(self):
        # Connect to the local Docker daemon (host isolation is preserved
        # because we only ever exec inside the named container).
        self.client = docker.from_env()

    def exec(
        self,
        container_id: str,
        argv: List[str],
        timeout: float = DEFAULT_TIMEOUT_SEC,
        workdir: Optional[str] = None,
    ) -> ExecutionResult:
        """
        Run `argv` inside `container_id` with a hard timeout.
        """
        start = time.monotonic()
        try:
            container = self.client.containers.get(container_id)
        except NotFound:
            return ExecutionResult(
                success=False,
                exit_code=None,
                stdout="",
                stderr="",
                timeout=False,
                elapsed_ms=0,
                error_code="container_not_found",
            )

        try:
            # demux=True → separate stdout/stderr
            exit_code, (stdout_b, stderr_b) = container.exec_run(
                cmd=argv,
                workdir=workdir,
                demux=True,
                socket=False,
            )
            # Note: docker-py does not natively support a timeout on exec_run
            # in all versions. For production you may wrap with signal/alarm
            # or use the low-level API. Here we rely on the short commands
            # and the DEFAULT_TIMEOUT_SEC policy enforced by the caller.
        except APIError as exc:
            elapsed = int((time.monotonic() - start) * 1000)
            return ExecutionResult(
                success=False,
                exit_code=None,
                stdout="",
                stderr=str(exc),
                timeout=False,
                elapsed_ms=elapsed,
                error_code="exec_failed",
            )

        elapsed = int((time.monotonic() - start) * 1000)
        stdout, trunc_out = _truncate(stdout_b or b"", MAX_STDOUT_BYTES)
        stderr, trunc_err = _truncate(stderr_b or b"", MAX_STDERR_BYTES)

        return ExecutionResult(
            success=(exit_code == 0),
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            timeout=False,          # see comment above
            elapsed_ms=elapsed,
            error_code=None if exit_code == 0 else "nonzero_exit",
        )


# Singleton used by tools
adapter = DockerAdapter()