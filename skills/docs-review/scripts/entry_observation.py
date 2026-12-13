"""Collect observations at a product boundary independently of probe-authored trace labels."""
import base64
import http.client
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import time

from feature_registry import local_file
from evidence_contract import portable


def http_observation(root, row, state, environment):
    spec = row.get("http")
    route = re.fullmatch(r"(GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS|TRACE|CONNECT) (/[^\s#]*)", row["entry"])
    if not isinstance(spec, dict) or not route:
        raise ValueError("HTTP acceptance requires METHOD /path and an http.server command with expected responses")
    command = spec.get("server")
    expected = spec.get(state)
    if (not isinstance(command, list) or not command or not all(isinstance(x, str) and x for x in command)
            or not isinstance(expected, dict) or type(expected.get("status")) is not int
            or not isinstance(expected.get("contains", ""), str)):
        raise ValueError("HTTP acceptance requires server argv and on/off status with optional response text")
    with tempfile.TemporaryDirectory() as temp:
        ready = Path(temp) / "port"
        env = dict(os.environ, **environment, HARNESS_PORT_FILE=str(ready))
        argv = [sys.executable if command[0] == "python" else command[0], *command[1:]]
        with tempfile.TemporaryFile() as log:
            proc = subprocess.Popen(argv, cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
            try:
                deadline = time.monotonic() + 12
                while not ready.is_file() or not ready.stat().st_size:
                    if proc.poll() is not None or time.monotonic() > deadline:
                        log.seek(0)
                        raise ValueError("HTTP server failed to become ready: " + log.read(1200).decode(errors="replace"))
                    time.sleep(.02)
                port = int(ready.read_text().strip())
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=6)
                try:
                    conn.request(*route.groups(), body=spec.get("body"), headers=spec.get("headers", {}))
                    response = conn.getresponse()
                    raw = response.read(1048577)
                    if len(raw) > 1048576:
                        raise ValueError("HTTP evidence exceeds 1 MiB; use a bounded acceptance fixture")
                    body = raw.decode(errors="replace")
                    if response.status != expected["status"] or expected.get("contains","") not in body:
                        raise ValueError(f"{row['entry']} HTTP {state}: got {response.status} {body[:200]}")
                    headers = {k: ("[redacted]" if k.lower() in {"cookie","authorization","proxy-authorization","set-cookie"} else v)
                               for k, v in spec.get("headers", {}).items()}
                    exchange = dict(method=route[1], path=route[2], request_headers=headers,
                                    request_body=spec.get("body"), status=response.status, reason=response.reason,
                                    response_headers=[(k,"[redacted]" if k.lower()=="set-cookie" else v)
                                                      for k,v in response.getheaders()], body_text=body,
                                    body_base64=base64.b64encode(raw).decode("ascii"))
                    return {"action":row["entry"], "result":f"HTTP {response.status} {body[:500]}"}, exchange
                finally:
                    conn.close()
            finally:
                if proc.poll() is None:
                    proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def observe_processes(root, probe, key, programs, output, function=""):
    """For a Python probe, observe the real product children that it starts and waits for."""
    expected = {p: local_file(root, p).read_bytes().replace(b"\r\n", b"\n") for p in programs}
    seen = {}
    commands, calls = [], []
    module, _, member = function.rpartition(".")
    filename = (root / (module.replace(".", "/") + ".py")).resolve() if function else None
    def profile(frame, event, value):
        if event == "return" and frame.f_code.co_name == member and Path(frame.f_code.co_filename).resolve() == filename:
            calls.append({"function":function, "returned":repr(value)})
    def stream(value):
        if value is None:
            raise ValueError("product process must capture stdout and stderr")
        return value.decode("utf-8", "backslashreplace") if isinstance(value, bytes) else value
    original = subprocess.run

    def run(*args, **kwargs):
        result = original(*args, **kwargs)
        argv = result.args
        if isinstance(argv, (list, tuple)):
            base = Path(kwargs.get("cwd") or Path.cwd())
            executable = Path(argv[0]).name.lower()
            candidates = [argv[0]]
            if executable.startswith(("python", "pypy", "node")):
                for arg in argv[1:]:
                    if str(arg) in {"-c", "-m", "-e"}:
                        break
                    if str(arg).startswith("-") or str(arg) == "utf8":
                        continue
                    candidates.append(arg)
                    break
            for arg in candidates:
                if not isinstance(arg, (str, os.PathLike)):
                    continue
                for name, contents in expected.items():
                    path = base / arg
                    if (path.resolve().as_posix().endswith("/" + name) and path.is_file()
                            and path.read_bytes().replace(b"\r\n", b"\n") == contents):
                        seen.setdefault(name, []).append(result.returncode)
                        commands.append(dict(program=name, argv=list(map(str,argv)), cwd=str(base),
                                             stdout=stream(result.stdout), stderr=stream(result.stderr), exit=result.returncode))
        return result

    previous_profile = sys.getprofile()
    if function:
        sys.setprofile(profile)
    subprocess.run = run
    sys.argv = [str(probe), key]
    sys.path.insert(0, str(probe.parent))
    try:
        try:
            runpy.run_path(str(probe), run_name="__main__")
        except SystemExit as exc:
            if exc.code not in (0, None):
                raise
    finally:
        sys.setprofile(previous_profile)
        subprocess.run = original
    missing = set(programs) - set(seen)
    if missing:
        raise ValueError("public entry was not executed: " + ", ".join(sorted(missing)))
    if function and not calls:
        raise ValueError("public function entry was not executed: " + function)
    steps = [dict(action="Run " + name, result="exit " + ", ".join(map(str, codes)))
                                  for name, codes in seen.items()]
    output.write_text(json.dumps(dict(steps=steps, commands=portable(commands), calls=calls)), encoding="utf-8")


if __name__ == "__main__":
    probe, key, programs, output, function = sys.argv[1:]
    observe_processes(Path.cwd(), Path(probe).resolve(), key, json.loads(programs), Path(output), function)
