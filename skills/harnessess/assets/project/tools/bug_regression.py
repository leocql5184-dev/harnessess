"""Derive per-fix protection from existing receipts and the commands actually run by the suite."""
import json
import hashlib
import os
import re
from pathlib import Path


CACHE = ".harnessess/regression/last-run.json"
DIRECTORIES=("docs/exec-plans/changes","docs/exec-plans/completed/receipts")


def stamp(root):
    from delivery_evidence import working_state
    return working_state(root)


def cache(root):
    from verify_behavior import inside
    return inside(root, CACHE)


def fixes(root):
    from feature_registry import local_file, read_json
    found={}
    for path in sorted(p for d in DIRECTORIES for p in (root/d).glob("*.json")):
        name=path.relative_to(root).as_posix()
        d=read_json(local_file(root,name))
        if d.get("type")=="bugfix":
            ids=d.get("change")
            if not isinstance(ids,list) or not ids or any(not isinstance(k,str) or not k for k in ids):
                raise ValueError(f"{name}: a bugfix needs its change scenarios")
            found[name]=ids
    return found


def start(root):
    from verify_behavior import inside
    records=fixes(root)
    if records:
        ignore=inside(root,".harnessess/.gitignore")
        ignore.parent.mkdir(parents=True,exist_ok=True)
        if not ignore.exists():
            ignore.write_text("*\n",encoding="ascii")
    return records


def validate_cases(receipts, rows):
    keys={k for ids in receipts.values() for k in ids}
    missing=sorted(keys-rows.keys())
    if missing:
        raise ValueError("保护缺失：已登记的修复场景不存在 " + ", ".join(missing))
    for key in keys:
        row=rows[key]
        if "test" in row and any(".harnessess" in Path(p).parts for p in [row["test"],*row.get("fixtures",[])]):
            raise ValueError(f"{key}: keep the regression and fixtures outside temporary .harnessess files")


def row_info(row, observed=None, ci=None, replay=False):
    if not row:
        return {"status":"missing","label":"保护缺失：已登记的修复场景不存在"}
    if "manual" in row:
        return {"status":"manual","label":"仅人工验收","steps":row["manual"],"gap":row["gap"],"spec":row["page"]}
    info=dict(test=row["test"], command=row["command"], spec=row["page"],suite="python tools/verify_behavior.py run")
    if not observed:
        return dict(info,status="pending",label="已登记，待常规套件实跑")
    if not ci:
        return dict(info,status="local",label="本地套件已通过，CI 待核实")
    if not replay:
        return dict(info,status="ci",label="CI 套件已通过，旧版故障回放待核实",ci=ci)
    return dict(info,status="automated",label="已接入自动回归",ci=ci)


def definition(root,row):
    from verify_behavior import inside
    digest=hashlib.sha256(json.dumps({k:v for k,v in row.items() if k not in ("page","kind")},sort_keys=True).encode())
    for name in [row["test"],*row.get("fixtures",[])]:
        digest.update(hashlib.sha256(inside(root,name).read_bytes()).digest())
    return digest.hexdigest()


def replays(root,receipts,rows):
    from verify_behavior import inside, expected_diagnostic, compare, git
    verified=set()
    replayed=set()
    for name,ids in receipts.items():
        receipt=json.loads(inside(root,name).read_text(encoding="utf-8-sig"))
        base=receipt.get("base")
        if not isinstance(base,str) or not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?",base):
            continue
        try:
            git(root,"merge-base","--is-ancestor",base,"HEAD")
        except ValueError:
            continue  # Shallow clones can still report the observed CI command.
        try:
            doc=json.loads(inside(root,".harnessess/deliveries/"+Path(name).stem+".json").read_text(encoding="utf8"))
        except (OSError,ValueError):
            doc={}
        for key in ids:
            row=dict(rows[key],kind="change")
            if "test" not in row: continue
            row["old_failure"]=receipt.get("old_failure",{}).get(key,row.get("old_failure"))
            if not row["old_failure"]: continue
            sig=definition(root,row)
            try:
                session=doc["commands"][key]
                valid=(doc["base"]==base and doc["source"]==name and doc["tested_definitions"][key]==sig
                       and any(r["exit"] and expected_diagnostic(r["output"],row["old_failure"]) for r in session["before"])
                       and session["after"] and all(r["exit"]==0 for r in session["after"]))
            except (KeyError,TypeError):
                valid=False
            shared=(base,key,sig)
            if not valid and shared not in replayed:
                compare(root,{key:row},base,[key])
            replayed.add(shared)
            verified.add((name,key))
    return verified


def ci_entry(root):
    from verify_behavior import git
    e=os.environ
    workflow=re.fullmatch(r"[^/]+/[^/]+/(\.github/workflows/[^/@\\]+\.ya?ml)@.+", e.get("GITHUB_WORKFLOW_REF",""))
    if e.get("GITHUB_ACTIONS")=="true" and e.get("GITHUB_RUN_ID","").isdigit() and workflow and e.get("GITHUB_SHA"):
        try:
            if (git(root,"rev-parse","HEAD").strip()==e["GITHUB_SHA"] and (root/workflow[1]).is_file()
                    and not git(root,"status","--porcelain","--untracked-files=all").strip()):
                return f"{e['GITHUB_WORKFLOW_REF']} (run {e['GITHUB_RUN_ID']})"
        except ValueError:
            pass
    return None


def finish(root, receipts, rows, passed, before):
    from verify_behavior import scenario_commands
    from release_features import replace
    if not receipts: return
    if stamp(root)!=before:
        print("Regression coverage pending: inputs changed during this run")
        return
    ci=ci_entry(root)
    verified=replays(root,receipts,rows) if ci else set()
    observations={}
    for name,ids in receipts.items():
        observations[name]={}
        for key in ids:
            row=rows[key]
            ran="command" in row and scenario_commands([row]).keys() <= passed
            item=row_info(row,ran,ci,(name,key) in verified)
            observations[name][key]=item
            print("BUGFIX",key,item["label"],name,json.dumps(item,ensure_ascii=False))
    if stamp(root)!=before:
        raise ValueError("Regression inputs changed during the baseline replay; rerun the suite")
    path=cache(root)
    path.parent.mkdir(parents=True,exist_ok=True)
    replace(path,(json.dumps(dict(state=before,scenarios=observations),ensure_ascii=False,indent=2)+"\n").encode())


def report(root, data, selected, source=None, *, emit=True):
    if data.get("type")!="bugfix": return {}
    prior={}
    try:
        saved=json.loads(cache(root).read_text(encoding="utf8"))
        if isinstance(saved,dict) and isinstance(saved.get("scenarios"),dict) and saved["state"]==stamp(root):
            prior=saved["scenarios"].get(source,{})
    except (FileNotFoundError,ValueError,KeyError,TypeError):
        pass
    result={}
    for key in data["change"]:
        row=selected.get(key)
        item=prior.get(key) if row else None
        valid=isinstance(item,dict) and item.get("status") in {"local","automated","ci"}
        result[key]=row_info(row,valid,item.get("ci") if valid else None,valid and item["status"]=="automated")
        if emit:
            print("BUGFIX",key,result[key]["label"],json.dumps(result[key],ensure_ascii=False))
    return result


def html_report(rows):
    from html import escape
    return "".join("<h3>"+escape(key)+"</h3><pre>"+escape(json.dumps(info,ensure_ascii=False,indent=2))+"</pre>"
                   for key,info in rows.items())
