"""One loopback-only vLLM process for the lifetime of a local experiment run."""

import atexit
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request


def stop_server(process: subprocess.Popen) -> None:
    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def start_server(model_path: str, model_name: str, max_model_len: int, startup_timeout: float) -> tuple:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen(
        [
            sys.executable, "-m", "vllm.entrypoints.openai.api_server",
            "--model", model_path, "--served-model-name", model_name,
            "--host", "127.0.0.1", "--port", str(port),
            "--dtype", "bfloat16", "--tensor-parallel-size", "1",
            "--max-model-len", str(max_model_len), "--max-num-seqs", "1",
        ],
        start_new_session=True,
        # Use native sampling without FlashInfer's CUDA JIT build requirements.
        env={**os.environ, "VLLM_USE_FLASHINFER_SAMPLER": "0"},
    )
    atexit.register(stop_server, process)
    base_url = f"http://127.0.0.1:{port}"
    # Do not send loopback traffic through the cluster's HTTP proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + startup_timeout
    try:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"vLLM exited with code {process.returncode}; see job logs")
            try:
                with opener.open(f"{base_url}/health", timeout=2) as response:
                    if response.status == 200:
                        return process, f"{base_url}/v1"
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(1)
        raise TimeoutError(f"vLLM did not become ready within {startup_timeout}s; see job logs")
    except BaseException:
        stop_server(process)
        raise
