"""Fails when private data or build output is about to be published.

    python tools/security_scan.py                    # tracked files
    python tools/security_scan.py --commits A..B     # every file version added in a commit range
    python tools/security_scan.py --packages DIR     # *.nupkg and *.snupkg in a directory

Findings name the file and the category, never the matched value. Organisation-specific words
belong in the untracked file .security-terms.local (one per line); never commit them.
"""
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

# Placeholder and CI account names that may appear in paths.
PLACEHOLDERS = rb"(?:runneradmin|public|default|user|username|you|name|test|x)(?![a-z0-9._-])"
RULES = {
    "Windows user profile path": rb"(?i)\b[a-z]:(?:\\|/)+users(?:\\|/)+(?!" + PLACEHOLDERS + rb")[a-z0-9._-]+",
    "private package feed": rb"(?i)[a-z0-9-]+\.pkgs\.visualstudio\.com|pkgs\.dev\.azure\.com/[a-z0-9]",
    "token or key": rb"gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,}|sk-ant-[A-Za-z0-9_-]{40,}"
                    rb"|\boy2[a-z0-9]{43}\b|AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----\s+[A-Za-z0-9+/]{40}",
    "stored package credential": rb"(?i)<add\s+key=\"(?:cleartext)?password\"",
}
FORBIDDEN = re.compile(r"(?i)(^|/)(bin|obj|\.vs|BenchmarkDotNet\.Artifacts)/|(^|/)nuget\.config$|project\.assets\.json$"
                       r"|\.nuget\.(dgspec\.json|g\.props|g\.targets)$|\.(nupkg|snupkg|pfx|snk|pem|env|user|db)$")


def rules():
    compiled = {name: re.compile(rx) for name, rx in RULES.items()}
    local = Path(".security-terms.local")
    if local.is_file():
        terms = [re.escape(t.strip().encode()) for t in local.read_text(encoding="utf-8").splitlines() if t.strip()]
        if terms:
            compiled["local private term"] = re.compile(rb"(?i)" + rb"|".join(terms))
    return compiled


def git(*args, data=None):
    return subprocess.run(["git", *args], input=data, capture_output=True, check=True).stdout


def tracked():
    for path in git("ls-files", "-z").decode("utf-8").split("\0"):
        if path and Path(path).is_file():
            yield path, Path(path).read_bytes()


def commits(spec):
    seen = set()
    for commit in git("rev-list", spec).decode().split():
        raw = git("diff-tree", "-r", "-z", "--no-commit-id", "--root", "-m", commit).decode("utf-8").split("\0")
        for meta, path in zip(raw[::2], raw[1::2]):
            blob = meta.split()[3]
            if set(blob) != {"0"} and (blob, path) not in seen:
                seen.add((blob, path))
                yield path, git("cat-file", "blob", blob)


def packages(directory):
    files = list(Path(directory).glob("*.nupkg")) + list(Path(directory).glob("*.snupkg"))
    if not files:
        raise SystemExit(f"no packages in {directory}")
    for package in files:
        with zipfile.ZipFile(io.BytesIO(package.read_bytes())) as archive:
            for entry in archive.namelist():
                yield f"{package.name}:{entry}", archive.read(entry)


def scan(items, check_paths=True):
    compiled, findings, count = rules(), [], 0
    for path, data in items:
        count += 1
        if check_paths and FORBIDDEN.search(path):
            findings.append((path, "file that must not be published"))
        # A second pass without NUL bytes reads UTF-16 text and strings inside binaries.
        views = [data, data.replace(b"\0", b"")] if b"\0" in data else [data]
        findings += [(path, name) for name, rx in compiled.items() if any(rx.search(v) for v in views)]
    return findings, count


def main(argv):
    if not argv:
        findings, count = scan(tracked())
    elif argv[0] == "--commits" and len(argv) == 2:
        findings, count = scan(commits(argv[1]))
    elif argv[0] == "--packages" and len(argv) == 2:
        findings, count = scan(packages(argv[1]), check_paths=False)
    else:
        raise SystemExit(__doc__)
    for path, category in sorted(set(findings)):
        print(f"{path}: {category}")
    print(f"{count} files scanned, {len(set(findings))} findings")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
