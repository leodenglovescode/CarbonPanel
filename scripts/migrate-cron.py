"""Move panel-managed crontab entries into the dedicated job account."""

import re
import subprocess
import sys
from pathlib import Path

JOBS_USER = "carbonpanel-jobs"
TAG = re.compile(rb"^# carbonpanel-job id=([0-9a-f]{12}) label=[^\r\n]*$")


def crontab(user, content=None):
    args = ["/usr/bin/crontab", "-u", user, "-l" if content is None else "-"]
    result = subprocess.run(
        args,
        input=content,
        capture_output=True,
        check=False,
        env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"},
    )
    if result.returncode == 0:
        return result.stdout
    if (
        content is None
        and result.returncode == 1
        and result.stderr.strip() == f"no crontab for {user}".encode()
    ):
        return b""
    raise RuntimeError(
        f"Could not {'read' if content is None else 'write'} crontab for {user}: "
        + result.stderr.decode(errors="replace").strip()
    )


def split_jobs(content):
    other, jobs = [], {}
    lines = iter(content.splitlines(keepends=True))
    for line in lines:
        match = TAG.fullmatch(line.rstrip(b"\r\n"))
        if not match:
            other.append(line)
            continue
        entry = next(lines, b"")
        if len(entry.split(None, 5)) != 6 or match[1] in jobs:
            raise ValueError(
                "Invalid or duplicate managed cron job. Review the crontab before updating."
            )
        jobs[match[1]] = line + entry
    return b"".join(other), jobs


def migrate(source_user):
    source = crontab(source_user)
    other, jobs = split_jobs(source)
    if not jobs:
        return
    dest = crontab(JOBS_USER)
    _, existing = split_jobs(dest)
    missing = []
    for key, block in jobs.items():
        if key not in existing:
            missing.append(block.rstrip(b"\r\n") + b"\n")
        elif existing[key].rstrip() != block.rstrip():
            raise ValueError("Conflicting managed job in destination crontab")
    if missing:
        crontab(JOBS_USER, dest.rstrip(b"\r\n") + b"\n" + b"".join(missing))
    if crontab(source_user) != source:
        raise RuntimeError(
            "Source crontab changed during migration. Retry after edits finish."
        )
    crontab(source_user, other)


if __name__ == "__main__" and Path("/usr/bin/crontab").is_file():
    migrate(sys.argv[1])
