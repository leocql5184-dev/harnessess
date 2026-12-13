"""A current report points at original artifacts. Historic records are never adopted."""
import html
from pathlib import Path
import json
import subprocess
from urllib.parse import quote

from feature_evidence import CURRENT, STORE, HASH, digest, encode
from feature_registry import KEY, local_file, read_json
from release_features import replace, writable


def references(root, hashes):
    # Reuse the work-file scanner's encoded link, archive and unreadable-file protections.
    from evidence_work import references as scan
    prefixes = {sha[:32] for sha in hashes}
    try:
        found = scan(root, root / ".harnessess", root / ".harnessess/publication.lock", prefixes, protect_links=True)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        found = None
    if found is None:
        return None
    return {sha for sha in hashes if sha[:32] in found}


def inventory(root):
    """Read-only. The absence of a known link is not authorization to delete."""
    from active_features import INDEX
    pointers = {}
    for name in (INDEX, CURRENT):
        data = read_json(local_file(root, name)) if (root / name).is_file() else {}
        pointers[name] = data if name == INDEX else (data or {}).get("features", {})
    store = writable(root, STORE)
    records = []
    for path in sorted(store.glob("*/*/record.json")):
        key, sha = path.parts[-3:-1]
        if path.resolve() != path or not KEY.fullmatch(key) or not HASH.fullmatch(sha):
            continue
        used = [name for name, items in pointers.items() if items.get(key, {}).get("digest") == sha]
        records.append(dict(feature=key, digest=sha, references=used))
    found = references(root, {item["digest"] for item in records}) if records else set()
    for item in records:
        if not item["references"]:
            item["references"] = (["unverified"] if found is None else
                                  ["other reference"] if item["digest"] in found else [])
    return dict(mode="preview", count=len(records), records=records)


def owned(root, folder, key, sha, token):
    # Only sealed, one-level, unmodified artifacts from this runner are replaceable.
    if not KEY.fullmatch(key) or not HASH.fullmatch(sha) or not token:
        return None
    directory = writable(folder, f"{key}/{sha}")
    if not directory.is_relative_to(root) or not directory.is_dir():
        return None
    path = local_file(directory, "record.json")
    if digest(path.read_bytes()) != sha:
        return None
    record = read_json(path)
    if record.get("feature") != key or record.get("review_run", {}).get("id") != token:
        return None
    expected = dict(record["files"], **{"record.json": sha})
    files = list(directory.iterdir())
    if set(expected) != {f.name for f in files}:
        return None
    for file in files:
        if (file.resolve() != file or file.is_symlink() or not file.is_file()
                or file.stat().st_nlink != 1 or digest(file.read_bytes()) != expected[file.name]):
            return None
    return directory, files


def retire(root, output, previous):
    """Forget no original until the replacement index and report are durable."""
    if not previous:
        return
    hashes = {sha for _, _, sha, _ in previous if HASH.fullmatch(sha)}
    if not hashes:
        return
    found = references(root, hashes)
    if found is None:
        print("Retained superseded evidence: references could not be verified")
        return
    for active, key, sha, token in previous:
        if sha not in hashes or sha in found:
            continue
        try:
            folder = writable(root, STORE) if active else output
            result = owned(root, folder, key, sha, token)
            if not result:
                continue
            directory, files = result
            if (root / ".git").exists():
                tracked = subprocess.check_output(["git", "-C", str(root), "ls-files", "-z", "--",
                                                    directory.relative_to(root).as_posix()])
                if tracked:
                    continue
            for file in files:
                file.unlink()
            directory.rmdir()
        except (OSError, RuntimeError, ValueError, AttributeError, KeyError, TypeError, subprocess.SubprocessError):
            print(f"Kept unverified evidence for {key}")


def report(output, bundle):
    esc = lambda value: html.escape(str(value), quote=True)
    labels = dict(passed="已实测", pending="待复核", failed="失败", interrupted="中断",
                  running="未完成", blocked="待验收")
    title = {"incremental":"增量验收", "selected":"指定验收", "full":"全量验收",
             "release":"发布范围验收"}[bundle["mode"]]
    status = labels[bundle["review_status"]]
    if bundle["review_status"] == "passed" and not bundle["selected"]:
        status = "本轮没有重测场景"
    parts = ['<!doctype html><html lang="zh"><meta charset="utf-8">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src \'self\' file:; media-src \'self\' file:">',
             f'<title>{title} · {status}</title><style>body{{font:16px/1.65 system-ui;max-width:990px;margin:3em auto;padding:0 5%}}'
             'pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f2f5f7;padding:1em}details,section{margin:1em 0}'
             'section{border-top:1px solid #ddd}img,video{display:block;max-width:100%;max-height:70vh}a{color:#146695}</style>',
             f'<h1>{title} · {status}</h1><p>{esc(bundle["started"])} · {esc(bundle["version"])} · {esc(bundle["target"])}</p>',
             f'<p>本轮范围 {len(bundle["selected"])} 项 · 未重测 {len(bundle["skipped"])} 项 · <a href="bundle.json">原始清单</a></p>']
    if bundle["selected"]:
        links = [f'<a href="#case-{key}">{esc(key)}</a>' for key in bundle["selected"]]
        parts.append("<nav>"+" · ".join(links)+"</nav>")
    if bundle.get("error"):
        parts.append('<pre>'+esc(bundle["error"])+'</pre>')
    for key in bundle["selected"]:
        info = bundle["results"][key]
        parts.append(f'<section id="case-{key}"><h2>{esc(key)} · {labels[info["status"]]}</h2><p>{esc(info["reason"])}</p>')
        if info.get("error"):
            parts.append('<pre>'+esc(info["error"])+'</pre>')
        if info.get("digest"):
            prefix = key + "/" + info["digest"] + "/"
            record = read_json(local_file(output, prefix + "record.json"))
            row = record["definition"]
            parts.append(f'<p>{esc(row["entry"])} · <a href="{prefix}record.json">操作原件</a></p>')
            for state in record["states"]:
                label = ("开启" if state == "on" else "关闭") if row.get("gate", True) else "常驻"
                parts.append(f'<h3>{label} · 预期 {esc(row[state])}</h3>')
                for item in record["evidence"]:
                    if item["state"] != state:
                        continue
                    name = item["file"]
                    file = local_file(output, prefix + name)
                    url = prefix + quote(name, safe="")
                    parts.append(f'<p><a href="{url}">{esc(name)}</a></p>')
                    if item["kind"] in ("recording","screenshot"):
                        if file.suffix.lower() in {".mp4",".webm"}:
                            parts.append(f'<video controls src="{url}"></video>')
                        else:
                            parts.append(f'<img src="{url}" alt="{esc(name)}">')
                    elif item["origin"] == "harness":
                        evidence = read_json(file)
                        if item["kind"] == "terminal-session":
                            for cmd in evidence["commands"]:
                                parts.append("<pre>"+esc(json.dumps(cmd["argv"], ensure_ascii=False))+
                                             "\n"+esc(cmd["cwd"])+"\nexit "+esc(cmd["exit"])+"\n"+
                                             esc(cmd["stdout"])+"\n"+esc(cmd["stderr"])+"</pre>")
                        else:
                            parts.append("<pre>"+esc(file.read_text(encoding="utf-8"))+"</pre>")
        if info.get("commands"):
            parts.append('<details><summary>探针和变异测试原始会话</summary><pre>'+
                         esc(json.dumps(info["commands"], ensure_ascii=False, indent=2))+'</pre></details>')
        parts.append('</section>')
    if bundle.get("deferred"):
        parts.append("<p>等待真实交互环境，未验收 · "+esc(", ".join(bundle["deferred"]))+"</p>")
    if bundle["skipped"]:
        parts.append("<h2>未重测，不计入本轮通过</h2>")
        for key in bundle["skipped"]:
            prior = bundle["results"].get(key, {})
            status = labels.get(prior.get("status"), "无本地记录")
            parts.append(f'<p>{esc(key)} · {status} · {esc(prior.get("started",""))}</p>')
            sha = prior.get("digest", "")
            if HASH.fullmatch(sha):
                prefix = f"{key}/{sha}/"
                try:
                    file = local_file(output, prefix + "record.json")
                    if digest(file.read_bytes()) != sha:
                        raise ValueError("record changed")
                    record = read_json(file)
                    links = []
                    for name, expected in record["files"].items():
                        if Path(name).name != name or digest(local_file(output, prefix + name).read_bytes()) != expected:
                            raise ValueError("changed artifact")
                        links.append(f'<a href="{prefix}{quote(name,safe="")}">{esc(name)}</a>')
                    parts.append("<details><summary>上次原件 · "+esc(prior.get("version",""))+"</summary>"+
                                 " · ".join(links)+"</details>")
                except (OSError, ValueError, KeyError):
                    parts.append("<p>上次原件无法核对，请重新验收。</p>")
    content = ("\n".join(parts)+"</html>\n").encode()
    replace(writable(output,"index.html"), content)
    bundle["page_sha256"] = digest(content)
    replace(writable(output, "bundle.json"), encode(bundle))
