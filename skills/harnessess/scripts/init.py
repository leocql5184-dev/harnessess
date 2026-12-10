"""Materialize the published repository layout without replacing existing files."""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote


ASSETS = Path(__file__).resolve().parents[1] / "assets"
sys.path.insert(0, str(ASSETS / "project/tools"))
from check_harness import prose
from feature_registry import inspect_features, ledger_rows, local_file, read_json, require_capability
from feature_evidence import CURRENT


PREVIOUS = {
    "project/docs/RELEASES.md": {"bf9aa24b61229dab1608e4fc6d1b168decfaa7e57cd1abb7850b295cc5b93708"},
    "project/tools/release_features.py": {"d4a882e20d8a6e47dc3ac3ca329689756b5b8f7a0a06ecea363fa6237668eeae"},
    "project/tools/feature_evidence.py": {"afadb6b11e92ad1e582d3d8bc317021c0b40ac6ca19ab74817061e3eb91ea8cd"},
    "project/docs/FEATURES.md": {"babc5b0e8c94dded41474c89ae9e5941f0ed1dd140cd4abefa9d0aee03786d53"},
    "project/tools/feature_registry.py": {"026304b294494ff33ae4de59359a2616b07671f729f0453c89a72be3db2ade62"},
    "project/tools/.gitattributes": {"db21cf20d07b95dce1a86d28c3c7c701d7081b2155f630885c3fbcb762ea44b2",
                                     "f02065e7b23b8e3b356d440d7080902c6836b9c591836c122a0e85379a0d84a5"},
    "project/tools/scan_docs.py": {"144bddd3ee68442ef4ac12102a9627edc949fc2f0337a4276dcd95686d686016"},
    "project/tools/harness-suite.json": {"dfd1066d93f28d8ae4776d16d8f35e7fd52e6e4ffce3c906c3609d510277aec7"},
    "project/tools/check_delivery.py": {"bbae24cf5f72abb9061bd56e415aa8d6422905eb7685d3d546485f024951fe76",
                                        "9dde3a18ab9bd0555ccc7958168f91cf7b6f412d792156f5970ada9c33900d64"},
    "project/tools/check_harness.py": {"c6eca7f29099f271e0b638c8c364faa597c17f1f457e271bf553c34ad8457568",
                                       "581c8676ff3bcebb63b7f8f384bd28b8a6bd200fab3f08737659917aca7376cc"},
    "github-ci.yml": {"814c7529d94659f21213e245c27b4163949114b8af16898f7253b2bbe77a6cec",
                      "a4dabc45faf400f79c4dffd21579435ed1f21e4405328c0a92e5ce90620ea852",
                      "21eff09ace1656d087dfe0bd2a7d454b90bca40d6e8e7f0f18274324cfbd2dc9",
                      "409d72ef81542e47550fcacf17b6bcb878012d23a4e040125e91b0d1c763e430"},
    "project/AGENTS.md": {"4e0d475595c3caf6d66dac442d85d4fcc65b19032bf0a9b68dc1b3b08125ebf8",
                          "5d340288ca72adf5dde3123c8412b28dcd250465405230e53f344f73fb4b1fd9",
                          "2d9c1d1aefcb4e225a373e38da2de9975498f3b20b968c12c130aacc95a72a5f",
                          "7a5e6204200f04738b7e1ff6874b7060ac346619335ecc356367d2cf3b2adb46",
                          "6f6462254990d1c72fafe27c0027a5b666afd0669173ac72c751c4bfc4a15e17",
                          "7eaa7a877be62bc98a5ef30960e7dd260530a321a92a53f83810e01fb86c3d9c"},
    "project/docs/ACCEPTANCE.md": {"cfbf9665aabcc2cfe753e2b9c8f8b6fdd3915f73188a9bdde2972eeeb50f5330",
                                   "c3f94c2cf12aece6df724363304f5255f5575c60af38ec70bbc6c8d016de5519",
                                   "f22282b8f424383085dab600022db2524055ec42aa0d725146430a9bcb8383af",
                                   "3a98ea0ef8cf24cc6beb94a5f977506d9cf3aa1e98e44031a11a916b0696ff4b"},
    "project/tools/verify_behavior.py": {"5776458647e2a4e12bfd83cb6bd8cdb4fccd4cea44f4834a92e53888b1551ee4",
                                         "8e9fab938e24141e255d9432d496ac2a65a9bbca5d8ed1e29880fc97fdc3496b",
                                         "bf4a21c2cba6477df3991c74ad501c04029d7fb68690625beafcbff602da095f",
                                         "620379bdfdfbe01dd7974ccf5b75d7cac0f65e2a3aa5e2331cac58e331e7eca8",
                                         "da9394e8a92210f3274d825bdfe621a244429a13fb157ebec2726010a0626599",
                                         "d304de31ff680f4c20d7a2e738c8ebe4a544784126be3489e9200ce5f699e9e0",
                                         "1b4d7ff96d149322be4022acd65781dfa33d047ab39a790beb44af103635f5d8"},
    "project/docs/PLANS.md": {"d082f78d610f635673b9936da46d022cf5858fe6462619eb4e99ac44ba2d2922",
                              "e3e1c82c23d59c3230ccaaed7223f8bfe68abbd12774e8fdfbd5d45b6bcd48c3"},
    "project/docs/QUALITY_SCORE.md": {"d6cc4cf13560bf13d6e21ba0ffec736a4a2148138f5dd76d24ada52defc8f5aa",
                                      "6dd884d8ac082022bd083e142cd6706914a5ee3adb1354f83e6044a91ae056c7"},
}


# Pre-activation templates are upgraded only when their content still matches.
for path, signature in {
    "github-ci.yml": "4d697cf7fbdbf8225478ac46c73343ffca3b5942c2bd16c3ad1300f1ce8d93b4",
    "project/AGENTS.md": "e8cdb5df0e53de02bf39a5242f567a7ec871a1f5310436cd97ced21f52ec0dd0",
    "project/docs/ACCEPTANCE.md": "cee4381be71655e647dbf4db6d4a09d8a9ae2a051b218848180f624ee7eafd8f",
    "project/docs/FEATURES.md": "8bc087df6ecf81cbd5a66ba0319081bb2e636a3d3a54f3bb9799c51fb80072ca",
    "project/docs/RELEASES.md": "0ed3fc5c1f98ca670e17e35c6b154d807f62fee2ee216a01d608e06088b19796",
    "project/tools/check_delivery.py": "4f59097262a485cfd78d1b6735ec7bdeb69027ab5ed286c04c16d85e8439230a",
    "project/tools/feature_evidence.py": "d548bfd04b4a399235fa61edddb74001347259b6ce6facdabd98d0a574b2ee01",
    "project/tools/feature_registry.py": "2b1f6b74beb849049d40aa7e242fb5615e6249ee0bf8318f3e16e44f9d65ccf8",
    "project/tools/release_features.py": "c3665b3250ddd3eef543a61ea6831b6a4fa1658f35b856e03e8692e30c35021c",
    "project/tools/verify_behavior.py": "7a9ee8f8962a7eb03112080f956cf9c9283707d634e787dcdf4be9ce8c6c6e9a",
    "project/tools/workflow-gates.json": "8c69486b436fe5d3e90dd9dc344e35fb39b1c175f1ae6f36f6b7c68407d439b8",
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)



# Recognize the last published templates during a non-destructive upgrade.
for path, signature in {
    "github-ci.yml": "bab497f0c1053a722c18e90863386a77581b9e9a9a3b95af27c5ffb0bd8fa646",
    "project/AGENTS.md": "2340dec185602b000e5c97b6bf16948236ad7c371d944f7d7a3a48b4de76f1c1",
    "project/docs/ACCEPTANCE.md": "f75b8368fc0ee34d87c76f0969f4e9f7c7c92813d17e9e66897ecded6ade6685",
    "project/docs/FRONTEND.md": "078781500595a65b2a95e9daf57d480f50c83d5dcf13d399409da22f77edb6a8",
    "project/docs/RELEASES.md": "7b68ca9962b0e27e541a14853024487b86850a29e534e3643fd398232586cfbc",
    "project/tools/active_features.py": "b06001fbb241a0c1f2f6c86f12741a521156aef52b91fbaa749333e7ec2602c2",
    "project/tools/check_delivery.py": "241de1504336be0d592b86694538c6df96f421739b98e31ee94c995b4d144d31",
    "project/tools/entry_observation.py": "2f9efddda6d5b9a1b1d73ecca0aa7e79700dc27b5a3d7a364af39fd61a44bff1",
    "project/tools/feature_evidence.py": "2418738bd675d69148c0a2d877a4437c51fd22473c3f1d59bb8b1d69f2490b8b",
    "project/tools/release_features.py": "388536d41d4d56ad3d4adfcfb12364e393fe319847076af4e0f5e98e4a8ebbf7",
    "project/tools/verify_behavior.py": "f4d83077dd3ff10ee1614f3304535312240ae9b0084c89686b0a44fa75a8fbbf",
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)


# Previous public templates for evidence-retention upgrades.
for path, signature in {
    "project/docs/ACCEPTANCE.md": "14fd20d7524c6fbebf40db83d4176fa22020552efa5991e9addbc719c35b209a",
    "project/docs/ACCEPTANCE_EVIDENCE.md": "77ee4678a677ac38b5fe771d09e478118fb3c2fa4a55bdd6f6896c9ffbba969d",
    "project/docs/FRONTEND.md": "7e55c7dd3bb6848ca29a20dc892a1bab07e04ad17c86682d0b5d84b0efc00aa7",
    "project/docs/RELEASES.md": "f696092539c52dfa34e5ce76c9413c77ac14c4d891c16ba185b6694b64f5c283",
    "project/tools/check_delivery.py": "60a8650c90095e3a57a5429fe803fdd90f5e44b4012c749e715e03ccdf98c4d7",
    "project/tools/evidence_contract.py": "5ef09bafdbfd697e3f1cccc02464d37bc2897830fb7b597fc4dd759446ee4f04",
    "project/tools/feature_evidence.py": "93d441d22d7b726d3666b8b6c86afcd52867782ef9c29e914243e4763d038d46",
    "project/tools/release_features.py": "615499747c3326efd7c6260dd89c35f69533b160177f48aa58fec4e45ea77aba",
    "project/tools/scan_docs.py": "58492e63e87bc6f7899ae3159073406953ee9681424906a53b03106363d2d830"
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)


def refresh_navigation(existing, template, prior):
    # Only edit our released block. Preserve all surrounding bytes, including BOM and CRLF.
    title = re.escape("## harnessess 项目导航".encode())
    pattern = (rb"(?m)^<!-- harnessess:navigation -->\r?\n" + title
               + rb"\r?\n\r?\n([\s\S]*?)\r?\n<!-- /harnessess:navigation -->(?=\r?$)")
    blocks = list(re.finditer(pattern, existing))
    if len(blocks) != 1:
        return existing
    block = blocks[0]
    header, body = template.replace(b"\r\n", b"\n").split(b"\n", 1)
    original = header + b"\n\n" + block[1].replace(b"\r\n", b"\n") + b"\n"
    if hashlib.sha256(original).hexdigest() not in prior:
        return existing
    newline = b"\r\n" if b"\r\n" in block[0] else b"\n"
    return existing[:block.start(1)] + body.strip().replace(b"\n", newline) + existing[block.end(1):]


def template_files(root, github_ci, upgrade=False, existing_project=None):
    if existing_project is None:
        existing_project = root.is_dir() and any(item.name not in {".git", ".gitignore", ".gitattributes"}
                                                  for item in root.iterdir())
    template = ASSETS / "project"
    sources = [(p, p.relative_to(template)) for p in sorted(template.rglob("*"))
               if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    if not sources:
        raise ValueError(f"missing workflow templates: {template}")
    legacy_page = root / "docs/FEATURES.md"
    legacy = None
    if legacy_page.is_file() and legacy_page.resolve() == legacy_page and not (root / "tools/feature-catalog.json").exists():
        legacy_bytes = legacy_page.read_bytes()
        text = legacy_bytes.decode("utf-8-sig")
        if "<!-- harness-features -->" in text:
            legacy = ledger_rows(text)
            backup = root / "docs/FEATURES.legacy.md"
            if backup.exists() and backup.read_bytes() != legacy_bytes:
                raise ValueError("existing legacy feature backup differs; preserve both before adopting")
            sources.insert(0, (template / "docs/FEATURES.md", Path("docs/FEATURES.legacy.md")))
    # A configured release-only project opts into the new view on upgrade.
    deployment_page = Path("docs/DEPLOYED_FEATURES.md")
    active_index = Path("tools/active-evidence.json")
    old_release = (legacy_page.read_bytes() if legacy_page.is_file() and legacy_page.resolve() == legacy_page
                   and not (root / deployment_page).exists() and (root / CURRENT).is_file() else None)
    if old_release is not None and not upgrade:
        sources = [(source, relative) for source, relative in sources if relative not in {deployment_page, active_index}]
    migrate_release = upgrade and old_release is not None and b"<!-- harness-current-release -->" in old_release
    plan_index = Path("docs/exec-plans/active/README.md")
    upstream_index = Path("docs/plans/active/README.md")
    if (root / upstream_index.parent).is_dir() and not (root / upstream_index).exists():
        sources.append((template / plan_index, upstream_index))
    if github_ci:
        workflows = Path(".github/workflows")
        legacy_ci = workflows / "project-harness.yml"
        destination = legacy_ci if (root / legacy_ci).is_file() else workflows / "harnessess.yml"
        sources.append((ASSETS / "github-ci.yml", destination))

    # Check every destination before creating any files. Refuse redirected template paths.
    for _, relative in sources:
        path = root / relative
        if path.resolve() != path or (os.path.lexists(path) and not path.is_file()):
            raise ValueError(f"unsafe or conflicting destination: {path}")
        for parent in path.parents:
            if parent.exists() and not parent.is_dir():
                raise ValueError(f"expected directory: {parent}")
            if parent == root:
                break

    for source, relative in sources:
        dest = root / relative
        data = source.read_bytes()
        if relative in (plan_index, upstream_index) and not dest.exists():
            entries = []
            for plan in sorted(dest.parent.rglob("*.md")):
                if plan.name.casefold() == "readme.md" or plan.resolve() != plan or not plan.is_file():
                    continue
                name = plan.relative_to(dest.parent).as_posix()
                label = re.sub(r"[\[\]\r\n]", " ", name)
                entries.append(f"- [{label}]({quote(name)})")
            if entries:
                data += ("\n" + "\n".join(entries) + "\n").encode("utf-8")
        if relative == Path("tools/feature-audit.json") and existing_project and not dest.exists():
            config = json.loads(data)
            config["inventory"] = "pending"
            data = (json.dumps(config, indent=2) + "\n").encode()
        if legacy is not None and relative == Path("tools/feature-catalog.json"):
            for row in legacy.values():
                row.update(entry="", method="", surface="")
            data = (json.dumps(legacy, ensure_ascii=False, indent=2) + "\n").encode()
        if legacy is not None and relative == Path("docs/FEATURES.legacy.md"):
            data = legacy_bytes
        if migrate_release and relative == deployment_page:
            data = old_release
        status = "create"
        existing = dest.read_bytes() if dest.exists() else None
        if existing is not None:
            normalized = existing.replace(b"\r\n", b"\n")
            prior = PREVIOUS.get(source.relative_to(ASSETS).as_posix(), set())
            if normalized == data.replace(b"\r\n", b"\n"):
                status = "keep"
            elif (legacy is not None or migrate_release) and relative == Path("docs/FEATURES.md"):
                status = "upgrade"
            elif upgrade and hashlib.sha256(normalized).hexdigest() in prior:
                status = "upgrade"
            elif upgrade and relative == Path("AGENTS.md"):
                data = refresh_navigation(existing, data, prior)
                status = "upgrade" if data != existing else "keep (compare existing)"
            else:
                status = "keep (compare existing)"
        if relative == Path("AGENTS.md") and existing is not None and status.startswith("keep ("):
            link = "[当前工作流已激活功能清单](docs/FEATURES.md)"
            visible = prose(existing.decode("utf-8-sig"))
            if not re.search(r"\]\(\s*<?(?:\./)?docs/FEATURES\.md>?(?:#[^)]*)?\s*\)", visible):
                newline = b"\r\n" if b"\r\n" in existing else b"\n"
                data = existing + newline + link.encode() + newline
                status = "upgrade"
        yield relative, status, data, existing


def initialize(root, github_ci, upgrade=False):
    for relative, status, data, existing in template_files(root, github_ci, upgrade):
        dest = root / relative
        if status == "create":
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as out:
                out.write(data)
        elif status == "upgrade":
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
                pending = Path(tmp.name)
            try:
                pending.write_bytes(data)
                pending.chmod(dest.stat().st_mode)
                if dest.read_bytes() != existing:
                    raise ValueError(f"file changed during upgrade: {dest}")
                os.replace(pending, dest)
            finally:
                pending.unlink(missing_ok=True)
        print(f"{status}: {relative.as_posix()}")
        if github_ci and status == "keep (compare existing)" and relative.parent == Path(".github/workflows"):
            print(f"Merge the documentation scan and protection review from {ASSETS / 'github-ci.yml'} into {dest}, "
                  "then run both checks in the existing CI.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="target project directory")
    parser.add_argument("--github-ci", action="store_true", help="include a GitHub Actions check")
    parser.add_argument("--upgrade", action="store_true", help="also update matching unmodified released templates")
    args = parser.parse_args()
    try:
        require_capability("project-init")
        initialize(args.root.resolve(), args.github_ci, args.upgrade)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"init: {exc}\n")


if __name__ == "__main__":
    main()
