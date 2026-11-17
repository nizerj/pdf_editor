"""Detaching the GUI from the terminal (pdf_toolbox/detach.py).

The tests start real background processes with a tiny stand-in script instead
of the GUI, and check the start-up handshake in each case.
"""
import os
import sys
import textwrap
import time

import pytest

from pdf_toolbox import detach


@pytest.fixture
def isolated_log(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.delenv(detach.DETACHED_ENV, raising=False)
    monkeypatch.delenv(detach.READY_FD_ENV, raising=False)
    return tmp_path / "cache" / "pdf_toolbox" / "app.log"


def _script(tmp_path, body):
    path = tmp_path / "fake_app.py"
    path.write_text(textwrap.dedent(f"""
        import os, sys, time
        sys.path.insert(0, {str(detach.Path(__file__).resolve().parent.parent)!r})
        from pdf_toolbox import detach
        {textwrap.dedent(body).strip()}
    """).replace("\n        ", "\n"))
    return path


def test_should_detach():
    assert detach.should_detach([], {})
    assert not detach.should_detach(["--foreground"], {})
    assert not detach.should_detach([], {detach.DETACHED_ENV: "1"})


def test_log_file_location(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert detach.log_file() == tmp_path / "pdf_toolbox" / "app.log"


@pytest.mark.skipif(os.name == "nt", reason="POSIX sessions / ready pipe")
def test_ready_child_keeps_running_in_own_session(isolated_log, tmp_path, capsys):
    pid_file = tmp_path / "pid"
    script = _script(tmp_path, f"""
        open({str(pid_file)!r}, "w").write(f"{{os.getpid()}} {{os.getsid(0)}} {{os.environ.get('{detach.DETACHED_ENV}')}}")
        print("hello from the background")
        sys.stdout.flush()
        detach.notify_ready()
        time.sleep(3)
    """)
    assert detach.launch_detached(script, ["--x"], timeout=20) == 0
    assert "is running" in capsys.readouterr().out
    pid, sid, marker = pid_file.read_text().split()
    assert int(sid) == int(pid) != os.getsid(0)   # new session: no SIGHUP from our terminal
    assert marker == "1"                           # child knows it is already detached
    os.kill(int(pid), 0)                           # still alive after the starter returned
    time.sleep(0.2)
    assert "hello from the background" in isolated_log.read_text()


@pytest.mark.skipif(os.name == "nt", reason="POSIX sessions / ready pipe")
def test_startup_failure_is_reported_in_terminal(isolated_log, tmp_path, capsys):
    script = _script(tmp_path, """
        print("Qt: could not load the platform plugin", file=sys.stderr)
        sys.exit(3)
    """)
    assert detach.launch_detached(script, [], timeout=20) == 3
    err = capsys.readouterr().err
    assert "failed to start (exit code 3)" in err
    assert "could not load the platform plugin" in err


@pytest.mark.skipif(os.name == "nt", reason="POSIX sessions / ready pipe")
def test_slow_start_does_not_block_forever(isolated_log, tmp_path, capsys):
    script = _script(tmp_path, "time.sleep(5)")
    start = time.time()
    assert detach.launch_detached(script, [], timeout=1) == 0
    assert time.time() - start < 4
    assert "still starting" in capsys.readouterr().out


def test_notify_ready_without_pipe_is_harmless(monkeypatch):
    monkeypatch.delenv(detach.READY_FD_ENV, raising=False)
    assert detach.notify_ready() is False


def test_main_detaches_unless_foreground(monkeypatch):
    import main
    calls = []
    monkeypatch.setattr(main.dependencies, "ensure_or_exit", lambda script, argv: None)
    monkeypatch.setattr(main.detach, "launch_detached", lambda script, argv: calls.append(argv) or 0)
    monkeypatch.delenv(detach.DETACHED_ENV, raising=False)
    monkeypatch.setattr(sys, "argv", ["main.py"])
    with pytest.raises(SystemExit) as exit_info:
        main.main()
    assert exit_info.value.code == 0 and calls == [[]]


@pytest.mark.skipif(os.name == "nt", reason="POSIX signals")
def test_crash_by_signal_gives_shell_style_exit_code(isolated_log, tmp_path, capsys):
    script = _script(tmp_path, "import signal; os.kill(os.getpid(), signal.SIGABRT)")
    assert detach.launch_detached(script, [], timeout=20) == 128 + 6
