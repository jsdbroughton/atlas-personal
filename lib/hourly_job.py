"""Hourly LaunchAgents of this repo. install.sh and the kits load theirs with this."""

import os
import plistlib
import subprocess
from pathlib import Path

HOME = Path.home()
DOMAIN = f"gui/{os.getuid()}"
PATH = ":".join(map(str, [HOME / ".local/bin", HOME / ".local/share/mise/shims", "/opt/homebrew/bin",
                          "/usr/local/bin", "/usr/bin", "/bin"]))


def launchctl(*args):
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def plist_path(label):
    return HOME / f"Library/LaunchAgents/{label}.plist"


def loaded(label):
    return launchctl("print", f"{DOMAIN}/{label}").returncode == 0


def load(label, command, **keys):
    """None when it already runs like this, "" when it is loaded now, else what launchctl said."""
    plist = plistlib.dumps({"Label": label, "ProgramArguments": command, "EnvironmentVariables": {"PATH": PATH},
                            "StartInterval": 3600, "RunAtLoad": True, **keys})
    job, was_loaded = plist_path(label), loaded(label)
    if was_loaded and job.exists() and job.read_bytes() == plist:
        return None
    job.parent.mkdir(parents=True, exist_ok=True)
    job.write_bytes(plist)
    if was_loaded:
        launchctl("bootout", f"{DOMAIN}/{label}")
    done = launchctl("bootstrap", DOMAIN, str(job))
    return "" if done.returncode == 0 else done.stderr.strip() or f"launchctl exit {done.returncode}"


def unload(label):
    """What launchctl said, "" when it is gone now, None when there was nothing."""
    job, was_loaded = plist_path(label), loaded(label)
    if not was_loaded and not job.exists():
        return None
    done = launchctl("bootout", f"{DOMAIN}/{label}") if was_loaded else None
    job.unlink(missing_ok=True)
    return done.stderr.strip() or f"launchctl exit {done.returncode}" if done and loaded(label) else ""
