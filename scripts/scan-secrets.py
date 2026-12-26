from __future__ import annotations

import argparse
import math
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOW_MARKER = "secret-scan: allow"
ALLOWED_ENV_NAMES = {".env.example", ".env.live.example"}
# These tracked frontend manifests were reviewed: they contain only VITE_* public
# build/runtime values. Vite exposes such values to the browser, so no credential
# is permitted there; known-token and entropy checks still scan their contents.
ALLOWED_PUBLIC_ENV_PATHS = {
    Path("platform-web/.env"),
    Path("platform-web/.env.analyze"),
    Path("platform-web/.env.development"),
    Path("platform-web/.env.docker"),
    Path("platform-web/.env.platform.example"),
    Path("platform-web/.env.production"),
    Path("platform-web/.env.test"),
}
SKIP_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".pdf",
}
PRIVATE_SUFFIXES = (
    ".db",
    ".sqlite",
    ".sqlite3",
    ".duckdb",
    ".duckdb.wal",
    ".bak",
    ".backup",
    ".dump",
    ".sql.gz",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".zip",
    ".7z",
    ".tar",
    ".tar.gz",
    ".parquet",
    ".feather",
)
PRIVATE_ROOTS = (
    "platform-api/data/",
    "platform-api/scripts/data/",
    "execution-runtime/data/",
    "data/",
    "outputs/",
    "tmp/",
    ".codex/releases/",
    ".codex/dev-platform/",
)
PLACEHOLDER_TERMS = {
    "example",
    "placeholder",
    "dummy",
    "sample",
    "changeme",
    "replace-me",
    "replace_me",
    "replace_with",
    "test-token",
    "test-secret",
    "your-password",
    "your_password",
    "替换",
    "自行设置",
    "随机",
}

KNOWN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("github_classic_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("github_fine_grained_token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("openai_secret_key", re.compile(r"\bsk-[A-Za-z0-9]{32,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b")),
)
LITERAL_ASSIGNMENT = re.compile(
    r"""(?i)(?:\b|_)(?:api[_-]?(?:key|secret)|private[_-]?key|client[_-]?secret|password|access[_-]?token)\b"""
    r"""["']?\s*[:=]\s*(?:["']([^"']{20,})["']|([A-Za-z0-9_+/=.-]{20,})\s*(?:#.*)?$)"""
)
DOCUMENT_PASSWORD_ASSIGNMENT = re.compile(r"密码\s*[：:]\s*[`*_\"']*([A-Za-z0-9!@#$%^&./+_-]{6,})")
SQL_IDENTIFIED_BY = re.compile(r"(?i)\bIDENTIFIED\s+BY\s+['\"]([^'\"]{6,})['\"]")
WEAK_HASH_LITERAL = re.compile(r"(?i)\b(?:MD5|SHA1)\s*\(\s*['\"]([^'\"]+)['\"]\s*\)")


def tracked_files() -> list[Path]:
    try:
        output = subprocess.check_output(
            [
                "git",
                "-C",
                str(ROOT),
                "ls-files",
                "--cached",
                "--others",
                "--exclude-standard",
                "-z",
            ],
            stderr=subprocess.DEVNULL,
        )
        return [ROOT / item.decode("utf-8") for item in output.split(b"\0") if item]
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit("Cannot enumerate repository files. Secret scan stopped.") from exc


def private_reason(relative: Path) -> str | None:
    name = relative.name.lower()
    if (name == ".env" or name.startswith(".env.")) and (
        name not in ALLOWED_ENV_NAMES and relative not in ALLOWED_PUBLIC_ENV_PATHS
    ):
        return "private environment file"
    if relative.as_posix().lower().startswith(PRIVATE_ROOTS) or any(
        part.lower() in {"backup", "backups", ".local", "credentials"} for part in relative.parts
    ):
        return "private runtime or backup directory"
    if name.endswith(PRIVATE_SUFFIXES) or re.search(
        r"\.(?:db|sqlite3?|duckdb)-(?:wal|shm|journal)$", name
    ):
        return "database, backup or credential file"
    if name == "account.json" and relative.as_posix().startswith("platform-web/src/locales/"):
        return None
    if name in {"bybitapi.txt", "credentials.json", "secrets.json"} or re.fullmatch(
        r"(?:accounts?|account[_-](?:snapshot|statement|balance|export|credentials)|trade[_-]history|positions|wallet[_-]balance)(?:[-_]\d+)?\.(?:csv|xlsx?|jsonl?)",
        name,
    ):
        return "private account or credential file"
    return None


def shannon_entropy(value: str) -> float:
    counts = Counter(value)
    length = len(value)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def is_placeholder(value: str) -> bool:
    lowered = value.lower()
    return value.startswith("secret://") or any(term in lowered for term in PLACEHOLDER_TERMS)


def is_runtime_password_reference(line: str, value: str) -> bool:
    if "本次临时密码" not in line:
        return False
    return value.startswith("$") or "PowerShell" in line


def looks_like_high_entropy_secret(value: str) -> bool:
    if is_placeholder(value) or value.startswith(("process.env.", "import.meta.env.")):
        return False
    character_classes = sum(
        (
            any(char.islower() for char in value),
            any(char.isupper() for char in value),
            any(char.isdigit() for char in value),
            any(not char.isalnum() for char in value),
        )
    )
    return len(value) >= 24 and character_classes >= 3 and shannon_entropy(value) >= 3.5


def documentation_findings(line: str) -> list[str]:
    findings: list[str] = []
    password = DOCUMENT_PASSWORD_ASSIGNMENT.search(line)
    if password:
        value = password.group(1)
        if not is_placeholder(value) and not is_runtime_password_reference(line, value):
            findings.append("plaintext_document_password")
    sql_password = SQL_IDENTIFIED_BY.search(line)
    if sql_password and not is_placeholder(sql_password.group(1)):
        findings.append("fixed_sql_password")
    weak_hash = WEAK_HASH_LITERAL.search(line)
    if weak_hash and not is_placeholder(weak_hash.group(1)):
        findings.append("weak_password_hash_literal")
    return findings


def validate_detection_patterns() -> None:
    assert documentation_findings("密码：`example-secret-value`") == []
    assert documentation_findings("IDENTIFIED BY '替换为随机密码'") == []
    assert documentation_findings("本次临时密码：$DemoPassword") == []
    assert documentation_findings("密码：PowerShell A 中显示的本次临时密码") == []
    assert documentation_findings("密码：`12345678`") == ["plaintext_document_password"]
    assert documentation_findings("IDENTIFIED BY 'FixedPassword123!'") == ["fixed_sql_password"]
    assert documentation_findings("SELECT MD5('123456')") == ["weak_password_hash_literal"]


def scan_content(relative: Path, data: bytes) -> list[str]:
    if data.startswith(b"SQLite format 3\0"):
        return [f"{relative}: SQLite database"]
    text = data.decode("utf-8", errors="replace")
    findings: list[str] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if ALLOW_MARKER in line:
            continue
        for name, pattern in KNOWN_PATTERNS:
            if pattern.search(line):
                findings.append(f"{relative}:{line_number}: {name}")
        if any(
            looks_like_high_entropy_secret(m[1] or m[2]) for m in LITERAL_ASSIGNMENT.finditer(line)
        ):
            findings.append(f"{relative}:{line_number}: high_entropy_secret_assignment")
        if relative.suffix.lower() == ".md":
            for finding in documentation_findings(line):
                findings.append(f"{relative}:{line_number}: {finding}")
    return findings


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(ROOT), *args], stderr=subprocess.DEVNULL)


def changes(*args: str) -> Iterator[tuple[Path, str, str]]:
    raw = git(*args, "--raw", "-z", "--no-abbrev", "--no-renames", "--diff-filter=ACMTUXB", "--")
    fields = raw.split(b"\0")[:-1]
    for meta, name in zip(fields[::2], fields[1::2], strict=True):
        _, mode, _, oid, _ = meta.decode("ascii").split()
        yield Path(name.decode("utf-8")), mode, oid


def outgoing(remote: str, updates: list[str]) -> Iterator[tuple[Path, str, str]]:
    for update in updates:
        _, tip, _, base = update.split()
        if not all(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", oid) for oid in (tip, base)):
            raise ValueError("invalid push input")
        if not tip.strip("0"):  # Branch deletion.
            continue
        exclude = []
        if base.strip("0"):
            exclude = [base]  # The remote tip supplied by Git wins over local tracking refs.
        elif re.fullmatch(r"[\w.-]+", remote):
            exclude = (
                git("for-each-ref", "--format=%(objectname)", f"refs/remotes/{remote}/")
                .decode()
                .split()
            )
        commits = git(
            "rev-list",
            "--parents",
            "--reverse",
            "--topo-order",
            tip + "^{commit}",
            "--not",
            *exclude,
            "--",
        )
        for row in commits.decode().splitlines():
            # Compare merges to their first parent, including edits made during conflict resolution.
            commit, *parents = row.split()
            yield from changes(
                "diff-tree", "--no-commit-id", "-r", *(parents[:1] or ["--root"]), commit
            )


def scan(entries: Iterator[tuple[Path, str, str]]) -> list[str]:
    findings: list[str] = []
    seen = set()
    for relative, mode, oid in entries:
        if (relative, oid) in seen:
            continue
        seen.add((relative, oid))
        if reason := private_reason(relative):
            findings.append(f"{relative}: {reason}")
        elif mode not in {"100644", "100755"}:
            findings.append(f"{relative}: cannot verify link, submodule or unresolved entry")
        elif relative.suffix.lower() not in SKIP_SUFFIXES:
            try:
                data = git("cat-file", "blob", oid) if oid else (ROOT / relative).read_bytes()
            except (OSError, subprocess.CalledProcessError):
                findings.append(f"{relative}: unable to read content")
                continue
            findings.extend(scan_content(relative, data))
    return findings


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true")
    mode.add_argument("--push", metavar="REMOTE")
    args = parser.parse_args()
    validate_detection_patterns()
    try:
        if args.staged:
            findings = scan(changes("diff", "--cached"))
        elif args.push:
            findings = scan(outgoing(args.push, sys.stdin.readlines()))
        else:
            findings = scan(
                (path.relative_to(ROOT), "100644", "")
                for path in tracked_files()
                if not path.is_symlink() and path.is_file()
            )
    except (OSError, ValueError, subprocess.CalledProcessError):
        print(
            "Cannot verify Git objects or baseline. Check the input and fetch the remote tip before retrying."
        )
        return 1
    if findings:
        print("Secret scan failed. Remove or rotate the credential; do not merely rename it.")
        for finding in findings:
            print(f"- {finding}")
        return 1
    print("Secret scan passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
