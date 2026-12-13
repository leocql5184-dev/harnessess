"""Allocate disposable work files. Never adopt an existing file or recursively delete a directory."""
import hashlib
import html
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
from urllib.parse import unquote_to_bytes
import uuid
import zipfile


STORE = ".harnessess/work-files"
KINDS = {"frame": ".png", "screenshot": ".png", "recording": ".webm",
         "log": ".log", "model-draft": ".md", "test-result": ".json"}
TOKEN = re.compile(rb"[0-9a-fA-F]{32}")


def safe(root, path):
    if not path.is_relative_to(root) or path.resolve() != path:
        raise ValueError("work path is linked or outside the project")
    for p in (path, *path.parents):
        if p == root:
            break
        if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
            raise ValueError("linked work path")
    return path


def identity(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
        raise ValueError("unowned or linked file")
    return str(s.st_dev), str(s.st_ino)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()


OPAQUE = {".zip",".docx",".pptx",".xlsx",".odt",".ods",".odp",".7z",".rar",".gz",".bz2",".xz",".tgz",".tar",".pdf",".doc",".xls",".ppt",".bin"}


def scan_stream(stream, tokens, found):
    tail = b""
    for block in iter(lambda: stream.read(256*1024), b""):
        chunk = tail + block
        # UUID filenames are ASCII; include UTF-16 and escaped Markdown/URL spellings.
        raw = chunk.replace(b"\0", b"")
        for _ in range(4):
            prev = raw
            if b"&#" in raw or b"&sol;" in raw or b"&percnt;" in raw or b"&amp;" in raw:
                raw = html.unescape(raw.decode("latin1")).encode("latin1", "replace")
            if b"\\u00" in raw:
                raw = re.sub(rb"\\u00([0-7][0-9A-Fa-f])",lambda m: bytes([int(m[1],16)]),raw)
            if b"%" in raw:
                raw = unquote_to_bytes(raw)
            if raw == prev:
                break
        else:
            return False
        if re.search(rb"work-files[/\\]+(?:[*.?]|[\"'<>)]|$)",raw,re.I):
            return False
        for hit in TOKEN.findall(raw.lower()):
            if hit in tokens:
                found.add(tokens[hit])
        tail = chunk[-512:]
    return True


def references(root, folder, db, names, *, protect_links=False):
    """Scan project files once per cleanup. Opaque aliases/read errors leave files in place."""
    tokens = {n.split(".")[0].encode(): n for n in names}
    found = set()
    if any((p / ".git").exists() for p in (root, *root.parents)):
        result = subprocess.run(["git","-C",str(root),"ls-files","-z","--",STORE],
                                check=True, capture_output=True)
        found.update(os.fsdecode(p).rsplit("/",1)[-1] for p in result.stdout.split(b"\0") if p)
    def fail(err):
        raise err
    for base, dirs, files in os.walk(root, onerror=fail, followlinks=False):
        parent = Path(base)
        for name in list(dirs):
            path = parent/name
            if name == ".git":
                dirs.remove(name)
            elif path.is_symlink() or getattr(path, "is_junction", lambda: False)():
                dirs.remove(name)
                if protect_links:
                    return None
                if path.resolve().is_relative_to(folder) or folder.is_relative_to(path.resolve()) or path.relative_to(root).parts[0] == "docs":
                    return None
        for name in files:
            path = parent / name
            if parent == folder and (path == db or name in {db.name+s for s in ("-journal","-wal","-shm")}):
                continue
            if path.is_symlink():
                if protect_links:
                    return None
                target = path.resolve()
                if target.parent == folder:
                    found.add(target.name)
                elif path.relative_to(root).parts[0] == "docs":
                    return None
                continue
            if not stat.S_ISREG(path.stat().st_mode):
                raise ValueError("unreadable reference source")
            formal = path.relative_to(root).parts[0] == "docs"
            if formal and path.suffix.lower() in {".zip",".docx",".xlsx",".pptx",".odt",".ods",".odp"}:
                try:
                    with zipfile.ZipFile(path) as archive:
                        members = archive.infolist()
                        if len(members)>4096 or sum(m.file_size for m in members)>64*1024*1024:
                            return None
                        for member in members:
                            if member.flag_bits & 1 or Path(member.filename).suffix.lower() in OPAQUE:
                                return None
                            for hit in TOKEN.findall(member.filename.lower().encode()):
                                if hit in tokens:
                                    found.add(tokens[hit])
                            with archive.open(member) as stream:
                                if not scan_stream(stream,tokens,found):
                                    return None
                except (OSError,RuntimeError,ValueError,zipfile.BadZipFile,NotImplementedError):
                    return None
            elif formal and path.suffix.lower() in OPAQUE:
                return None
            else:
                with path.open("rb") as stream:
                    if not scan_stream(stream,tokens,found):
                        return None
    return found


def run(root, action, task=None, kind=None):
    from feature_registry import require_capability
    require_capability("document-scan")
    root = Path(root).resolve(strict=True)
    project_gate = root/"tools/workflow-gates.json"
    if project_gate.exists():
        require_capability("document-scan",safe(root,project_gate))
    folder = safe(root,root/STORE)
    db = safe(root,folder/"register.sqlite3")
    if action in {"preview","apply"} and not db.exists():
        return {"mode":action,"files":[]}
    if action in {"allocate","finish"} and (not task or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}",task)):
        raise ValueError("supply a task identifier")
    if action == "allocate":
        if kind not in KINDS:
            raise ValueError("unknown temporary artifact kind")
        folder.mkdir(parents=True,exist_ok=True)
        ignore = safe(root,folder/".gitignore")
        if not ignore.exists():
            with ignore.open("x",encoding="ascii") as out:
                out.write("*\n")
    if db.exists():
        identity(db)
    mode = {"allocate":"rwc","preview":"ro"}.get(action,"rw")
    conn = sqlite3.connect(db.as_uri()+"?mode="+mode,uri=True,timeout=3)
    try:
        if action != "preview":
            conn.execute("BEGIN IMMEDIATE")
        else:
            conn.execute("BEGIN")
        if action == "allocate":
            conn.execute("CREATE TABLE IF NOT EXISTS tasks(task TEXT PRIMARY KEY, closed INTEGER NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS files(name TEXT PRIMARY KEY,task TEXT,dev TEXT,ino TEXT,sha TEXT)")
            if conn.execute("SELECT closed FROM tasks WHERE task=?",(task,)).fetchone() == (1,):
                raise ValueError("task already finished")
            conn.execute("INSERT OR IGNORE INTO tasks VALUES (?,0)",(task,))
            path = safe(root, folder/(uuid.uuid4().hex+KINDS[kind]))
            with path.open("xb"):
                pass
            conn.execute("INSERT INTO files VALUES (?,?,?,?,NULL)",(path.name,task,*identity(path)))
            result = {"task":task,"file":path.relative_to(root).as_posix(),"kind":kind}
        else:
            rows = list(conn.execute("SELECT name,files.task,dev,ino,sha,closed FROM files JOIN tasks USING(task) ORDER BY name"))
            for name,*_ in rows:
                if not re.fullmatch(r"[0-9a-f]{32}\.(?:png|webm|log|md|json)",name):
                    raise ValueError("invalid registered filename; nothing cleaned")
            if action == "finish":
                if conn.execute("SELECT closed FROM tasks WHERE task=?",(task,)).fetchone() != (0,):
                    raise ValueError("task is not open")
                for name,owner,dev,ino,_,_ in rows:
                    if owner != task:
                        continue
                    path = safe(root, folder/name)
                    if identity(path) != (dev,ino):
                        raise ValueError("temporary file identity changed; task remains open")
                    conn.execute("UPDATE files SET sha=? WHERE name=?",(digest(path),name))
                conn.execute("UPDATE tasks SET closed=1 WHERE task=?",(task,))
                result = {"task":task,"finished":True}
            else:
                if action not in {"preview","apply"}:
                    raise ValueError("unknown work action")
                eligible = {n for n,_,_,_,sha,end in rows if end == 1 and sha}
                refs = references(root,folder,db,eligible) if eligible else set()
                findings = []
                for name,owner,dev,ino,sha,end in rows:
                    decision = "active" if not end else "referenced" if refs is not None and name in refs else "unverified"
                    if name in eligible and refs is not None and name not in refs:
                        path = folder/name
                        try:
                            if identity(safe(root,path)) == (dev,ino) and digest(path) == sha:
                                decision = "eligible"
                                if action == "apply":
                                    if identity(safe(root,path)) != (dev,ino):
                                        raise ValueError("file changed")
                                    path.unlink()
                                    conn.execute("DELETE FROM files WHERE name=?",(name,))
                                    decision = "removed"
                        except (OSError,ValueError):
                            decision = "unverified"
                    findings.append({"task":owner,"file":(folder/name).relative_to(root).as_posix(),"status":decision})
                result = {"mode":action,"files":findings}
        conn.commit()
        return result
    finally:
        conn.close()
