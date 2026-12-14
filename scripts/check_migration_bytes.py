"""Check a release checkout against the published SQL bytes, without database access."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "metadata/published_migrations.json"


def index_bytes(directory: Path) -> dict[str, bytes]:
    def git(*args):
        return subprocess.check_output(["git", "-C", str(directory), *args])

    files = {}
    for record in git("ls-files", "--stage", "-z", "--", ".").split(b"\0"):
        if not record:
            continue
        metadata, name = record.split(b"\t", 1)
        if b"/" in name or not name.lower().endswith(b".sql"):
            continue
        mode, oid, stage = metadata.split()
        if stage != b"0" or mode not in (b"100644", b"100755"):
            raise ValueError(f"Unmerged or non-regular SQL entry: {name!r}")
        files[name.decode("utf-8")] = git("cat-file", "blob", oid.decode("ascii"))
    return files


def compare(directory: Path, expected: dict, *, index=False) -> dict[str, list[str]]:
    if not expected or not directory.is_dir():
        raise ValueError("Expected a nonempty manifest and a migration directory")
    actual = index_bytes(directory) if index else {
        p.name: p.read_bytes() for p in directory.iterdir() if p.suffix.lower() == ".sql"
    }
    issues = {"missing": [], "extra": [], "line_endings": [], "content": []}
    for name in sorted(expected.keys() | actual.keys()):
        if name not in actual:
            issues["missing"].append(name)
        elif name not in expected:
            issues["extra"].append(name)
        else:
            data = actual[name]
            if hashlib.sha256(data).hexdigest() == expected[name]["sha256"]:
                continue
            digest = hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
            kind = "line_endings" if digest == expected[name]["lf_sha256"] else "content"
            issues[kind].append(name)
    return issues


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Candidate sql/migrations directory")
    parser.add_argument("--index", action="store_true", help="Read staged Git blobs")
    args = parser.parse_args(argv)
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        issues = compare(args.directory, manifest["files"], index=args.index)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    for kind, names in issues.items():
        for name in names:
            print(f"{kind}: {name}")
    total = len(manifest["files"])
    exact = total - sum(len(names) for kind, names in issues.items() if kind != "extra")
    counts = " ".join(f"{kind}={len(names)}" for kind, names in issues.items())
    print(f"reference={manifest['commit']} files={total} exact={exact} {counts}")
    return int(any(issues.values()))


if __name__ == "__main__":
    raise SystemExit(main())
