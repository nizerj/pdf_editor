"""Detach feature: keep the app running after the terminal that started it closes.

`python3 main.py` starts the GUI as a separate background process (its own
session, no terminal attached, output in a log file) and returns once the
window is up. Closing the terminal then no longer closes the app.

The starting process waits until the app reports that its window has loaded
(through an inherited pipe), so start-up errors still appear in the terminal
instead of being lost in the background.

    python3 main.py --foreground     stay attached (useful for debugging)
"""
import os
import select
import subprocess
import sys
import time
from pathlib import Path

from . import runtime

FOREGROUND_FLAG = "--foreground"
DETACHED_ENV = "PDF_TOOLBOX_DETACHED"   # set in the background process
READY_FD_ENV = "PDF_TOOLBOX_READY_FD"   # pipe the background process reports "ready" on
READY_MESSAGE = b"ready"
START_TIMEOUT = 60.0                    # seconds to wait for the window before giving up waiting
LOG_TAIL_LINES = 25


def log_file():
    """Where the detached app writes its output."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "pdf_toolbox" / "app.log"


def should_detach(argv, environ=os.environ):
    return FOREGROUND_FLAG not in argv and environ.get(DETACHED_ENV) != "1"


def _tail(path, lines=LOG_TAIL_LINES):
    try:
        return "\n".join(Path(path).read_text(errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


def _report_failure(proc, log_path):
    try:
        code = proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        code = None
    print(f"PDF Toolbox failed to start (exit code {code}). Last lines of {log_path}:", file=sys.stderr)
    print(_tail(log_path), file=sys.stderr)
    if code is not None and code < 0:  # killed by a signal: shell convention 128 + signal
        return 128 - code
    return code or 1


def launch_detached(script, argv, timeout=START_TIMEOUT):
    """Start `script` in the background and wait for its window. Returns an exit code for this process."""
    log_path = log_file()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, **{DETACHED_ENV: "1"})
    if runtime.FROZEN:
        # start a fully independent copy of the binary: PyInstaller would otherwise let
        # it share (and lose, when this process exits) this process' unpacked files
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    cmd = runtime.relaunch_command(script, argv)

    with open(log_path, "wb") as log:
        if os.name == "nt":
            return _launch_windows(cmd, env, log, log_path)

        read_fd, write_fd = os.pipe()
        env[READY_FD_ENV] = str(write_fd)
        try:
            proc = subprocess.Popen(
                cmd, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True,  # own session: no SIGHUP when the terminal closes
                pass_fds=(write_fd,),
            )
        finally:
            os.close(write_fd)  # only the child keeps the write end open

    try:
        ready, _, _ = select.select([read_fd], [], [], timeout)
        message = os.read(read_fd, 64) if ready else None
    finally:
        os.close(read_fd)

    if message == READY_MESSAGE:
        print(f"PDF Toolbox is running (pid {proc.pid}); you can close this terminal. Log: {log_path}")
        return 0
    if message is None and proc.poll() is None:
        print(f"PDF Toolbox is still starting in the background (pid {proc.pid}). Log: {log_path}")
        return 0
    return _report_failure(proc, log_path)  # pipe closed without "ready": the app exited


def _launch_windows(cmd, env, log, log_path):
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if pythonw.exists():
        cmd = [str(pythonw), *cmd[1:]]
    proc = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=log,
                            stderr=subprocess.STDOUT, creationflags=flags, close_fds=True)
    time.sleep(3)  # no ready pipe on Windows: just catch immediate failures
    if proc.poll() is not None and proc.returncode != 0:
        return _report_failure(proc, log_path)
    print(f"PDF Toolbox is running (pid {proc.pid}). Log: {log_path}")
    return 0


def notify_ready():
    """Called by the background app once its window has loaded: lets the starter exit."""
    fd = os.environ.pop(READY_FD_ENV, None)
    if fd is None:
        return False
    try:
        os.write(int(fd), READY_MESSAGE)
        os.close(int(fd))
    except OSError:
        return False
    return True
