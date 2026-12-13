"""Acceptance artifacts. Producers write proof.json inside each isolated gate run."""
import re
import shlex
from pathlib import Path
from feature_registry import local_file, read_json, states_for

# Required provenance for each externally supplied form. Bytes are retained verbatim.
FORMS = {
    "recording": ("recorder",), "screenshot": ("recorder",),
    "terminal-session": ("command",), "http-exchange": ("request",),
    "automation-trace": ("replay",), "product-output": ("open_with",),
    "state-readback": ("object_id",), "event-chain": ("correlation_id",),
    "comparison": ("input", "before", "after"), "performance": ("workload", "unit", "replay"),
    "device-sample": ("device",), "live-environment": ("version", "fixture", "replay"),
}
NATIVE = {"terminal-session", "http-exchange", "state-readback"}
FORMAT = {"recording": {".gif", ".webm", ".mp4"}, "screenshot": {".png", ".jpg", ".jpeg"}}

def require_ui_media(definition, items, label):
    kinds = {item["kind"] for item in items}
    required = "screenshot" if screenshot_suffices(definition) else "recording"
    if "recording" not in kinds and required not in kinds:
        raise ValueError(f"{label}: UI requires a {required} of the real operation")
    if definition.get("comparison") is True:
        phases = {phase:{item["sha256"] for item in items if item["kind"] in FORMAT and item.get("phase") == phase}
                  for phase in ("before","after")}
        if not all(phases.values()) or not phases["before"].isdisjoint(phases["after"]):
            raise ValueError(f"{label}: comparison needs distinct before and after originals")


def screenshot_suffices(definition):
    # Existing journeys without an explicit classification retain their recording requirement.
    return definition.get("surface") == "ui" and definition.get("interaction") in ("static", "single-step")

def words(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip().lower() not in {"pass", "ok", "todo"}

def external_item(item, source):
    if not isinstance(item, dict) or item.get("kind") not in FORMS:
        raise ValueError("unknown acceptance evidence form")
    kind = item["kind"]
    required = ("file", "source", "entry", "action", "observed", *FORMS[kind])
    if any(not words(item.get(field)) for field in required):
        raise ValueError(f"{kind}: missing file, capture provenance or observed result ({', '.join(required)})")
    name = item["file"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) or name in {"record.json","proof.json","trace.json"}:
        raise ValueError("expected a plain artifact filename")
    path = local_file(source, name)
    if not path.stat().st_size or path.suffix.lower() == ".svg" and kind != "product-output":
        raise ValueError(f"{name}: empty evidence or illustrated summary")
    if kind in FORMAT and path.suffix.lower() not in FORMAT[kind]:
        raise ValueError(f"{kind}: wrong media format")
    return path

def import_proof(work, state, artifact, entry):
    manifest = work / "proof.json"
    items = read_json(local_file(work, "proof.json")) if manifest.exists() else []
    if not isinstance(items, list):
        raise ValueError("proof.json must list actual captured files")
    evidence = []
    names = set()
    for item in items:
        path = external_item(item, work)
        if item["file"] in names or item["entry"] != entry:
            raise ValueError("duplicate artifact or capture at a different entry")
        names.add(item["file"])
        dest = f"{state}-capture-{path.name}"
        (artifact / dest).write_bytes(path.read_bytes())
        evidence.append(dict(item, file=dest, state=state, origin="external"))
    extras = {p.name for p in work.iterdir()} - names - {"trace.json","proof.json"}
    if extras:
        raise ValueError("undeclared evidence; supply proof.json with capture provenance: " + ", ".join(sorted(extras)))
    return evidence

def validate(root, prefix, record, decode=None):
    rows = record.get("evidence")
    files = record["files"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("missing evidence at the product entry")
    allowed = states_for(record["definition"])
    if any(not isinstance(row,dict) or not isinstance(row.get("file"),str) or row.get("state") not in allowed for row in rows):
        raise ValueError("malformed evidence declaration")
    if len(rows) != len(files) or {r["file"] for r in rows} != set(files):
        raise ValueError("evidence and attachment inventory differ")
    definition = record["definition"]
    native_results = {}
    for state in allowed:
        current = [r for r in rows if r.get("state") == state]
        if (screenshot_suffices(definition) and
                sum(step.get("role") not in ("setup", "readback") for step in record["states"][state]) > 1):
            raise ValueError(f"{state}: screenshot evidence contains multiple user actions; register a multi-step recording")
        if not current:
            raise ValueError(f"{state}: missing evidence at the product entry")
        kinds = set()
        for row in current:
            name, kind = row["file"], row.get("kind")
            if kind not in FORMS or not name.startswith(state + "-") or Path(name).name != name or row.get("entry") != definition["entry"]:
                raise ValueError("unknown evidence form or mismatched entry/state")
            path = local_file(root, f"{prefix}/{name}")
            if row.get("origin") == "external":
                external_item(row, path.parent)
                if kind in FORMAT and decode:
                    decode(path)
            elif row.get("origin") == "harness" and kind in NATIVE and name == f"{state}-{kind}.json":
                data = read_json(path)
                if data.get("entry") != definition["entry"] or data.get("state") != state:
                    raise ValueError("raw capture belongs to a different entry or gate state")
                if kind == "terminal-session":
                    sessions = data.get("commands")
                    if not sessions or any(not s.get("argv") or type(s.get("exit")) != int or
                            not isinstance(s.get("stdout"), str) or not isinstance(s.get("stderr"), str) for s in sessions):
                        raise ValueError("incomplete terminal session")
                    if re.fullmatch(r"(?:python[0-9.]*|node|bash|pwsh)\s+[^→、]+", definition["entry"]):
                        arguments = shlex.split(definition["entry"])
                        if not any(any(Path(arg).name == Path(arguments[1]).name and cmd["argv"][i+1:] == arguments[2:]
                                       for i, arg in enumerate(cmd["argv"])) for cmd in sessions):
                            raise ValueError("registered CLI arguments were not executed")
                    expected = definition.get("cli_contains", {})
                    if not isinstance(expected,dict) or expected and (set(expected) != set(allowed)
                            or expected["on"] == expected.get("off") or not all(words(v) for v in expected.values())):
                        raise ValueError("cli_contains needs distinct on and off product output")
                    marker = expected.get(state, definition[state])
                    if not any(marker in (c["stdout"] + "\n" + c["stderr"]) for c in sessions):
                        raise ValueError("actual CLI output did not contain the registered outcome: " + marker)
                    native_results.setdefault(state, {})[kind] = [(c["exit"],c["stdout"],c["stderr"]) for c in sessions]
                elif kind == "http-exchange":
                    if data.get("method","") + " " + data.get("path","") != definition["entry"] or type(data.get("status")) != int or "body_base64" not in data:
                        raise ValueError("incomplete HTTP exchange")
                    native_results.setdefault(state, {})[kind] = (data["status"], data["body_base64"])
                elif not data.get("calls"):
                    raise ValueError("missing actual function readback")
                else:
                    native_results.setdefault(state, {})[kind] = data["calls"]
            else:
                raise ValueError("unrecognized capture source")
            kinds.add(kind)
        if definition["surface"].startswith("ui"):
            require_ui_media(definition, [dict(row, sha256=files[row["file"]]) for row in current], state)
        if kinds == {"comparison"}:
            raise ValueError("comparison requires underlying original observations")
        for row in current:
            if row["kind"] == "comparison":
                by_name = {r["file"]:r for r in rows}
                actual = []
                for ref in ("before","after"):
                    target = by_name.get(row[ref]) or by_name.get(f"{state}-capture-{row[ref]}")
                    if not target or target["kind"] == "comparison":
                        raise ValueError("comparison references missing original evidence")
                    actual.append(target["file"])
                if actual[0] == actual[1]:
                    raise ValueError("comparison needs two observations")
    if native_results and native_results.get("on") == native_results.get("off") and all(r["origin"] == "harness" for r in rows):
        raise ValueError("identical actual product results in both gate states")


def verify_delivery_artifacts(root, items, implementer):
    from feature_evidence import decode_media, digest
    if not isinstance(items, list) or not items:
        raise ValueError("delivery needs original acceptance artifacts")
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("invalid delivery artifact")
        path = local_file(root, item.get("file"))
        kind = item.get("kind")
        external_item(dict(item,file=path.name), path.parent)
        sha = digest(path.read_bytes())
        review = item.get("review", {})
        if (sha != item.get("sha256") or not isinstance(review,dict) or not words(review.get("by"))
                or not words(implementer) or review["by"].strip().casefold() == implementer.strip().casefold()
                or review.get("digest") != sha or not words(review.get("observed"))):
            raise ValueError("attach the independent observation of these exact bytes")
        if kind in FORMAT:
            decode_media(path)
    by_name = {r["file"]: r for r in items}
    if len(items) != len(by_name):
        raise ValueError("duplicate delivery artifact")
    for row in items:
        if row["kind"] == "comparison" and (row["before"] == row["after"] or
                any(by_name.get(row[k], {}).get("kind") in {None, "comparison"} for k in ("before","after"))):
            raise ValueError("comparison requires two distinct original attachments")
    return items

def portable(value):
    """Mask the local account prefix, including its JSON-escaped spelling inside CLI output."""
    home = str(Path.home())
    if isinstance(value, str):
        terms = {home, Path.home().as_posix(), home.replace(chr(92), chr(92)*2)}
        for term in sorted(terms, key=len, reverse=True):
            value = value.replace(term, "<HOME>")
        return value
    if isinstance(value, list):
        return [portable(x) for x in value]
    if isinstance(value, dict):
        return {k:portable(v) for k,v in value.items()}
    return value


def replay(path):
    data = read_json(path)
    if isinstance(data, dict):
        commands = data.get("commands")
        if isinstance(commands, dict):
            commands = [s for phases in commands.values() for phase in ("before","after") for s in phases.get(phase, [])]
    else:
        commands = data
    if not isinstance(commands,list) or not commands:
        raise ValueError("select a captured terminal session")
    for cmd in commands:
        if not isinstance(cmd, dict) or not isinstance(cmd.get("argv"),list) or type(cmd.get("exit")) != int:
            raise ValueError("invalid captured command")
        print("$ " + shlex.join(cmd["argv"]))
        for stream in ("stdout","stderr"):
            print("[" + stream + "]")
            print(cmd[stream], end="" if cmd[stream].endswith("\n") else "\n")
        print("[exit " + str(cmd["exit"]) + "]")
