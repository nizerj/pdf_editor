"""Fetching / preloading native Linux libraries for Qt (pdf_toolbox/linux_libs.py). Offline."""
import gzip
import hashlib

import pytest

from pdf_toolbox import dependencies, linux_libs as L

RELEASE = """Origin: Ubuntu
Codename: noble
MD5Sum:
 aaaa 10 main/binary-amd64/Packages.gz
SHA256:
 1111 10 main/binary-amd64/Packages.gz
 2222 20 universe/binary-amd64/Packages.gz
"""

PACKAGES = """Package: other
Version: 1
Filename: pool/o/other.deb
SHA256: ffff

Package: libxcb-cursor0
Architecture: amd64
Version: 0.1.4-1build1
Description: utility libraries for X C Binding
 multi-line: description
Filename: pool/universe/x/xcb-util-cursor/libxcb-cursor0_0.1.4-1build1_amd64.deb
SHA256: 137c
"""


def test_release_sha256():
    assert L._release_sha256(RELEASE, "universe/binary-amd64/Packages.gz") == "2222"
    assert L._release_sha256(RELEASE, "main/binary-amd64/Packages.gz") == "1111"  # not the MD5 one
    assert L._release_sha256(RELEASE, "missing/Packages.gz") is None


def test_find_package():
    found = L._find_package(PACKAGES, "libxcb-cursor0")
    assert found["Version"] == "0.1.4-1build1"
    assert found["Filename"].endswith("libxcb-cursor0_0.1.4-1build1_amd64.deb")
    assert found["SHA256"] == "137c"
    assert L._find_package(PACKAGES, "nope") is None


@pytest.mark.parametrize("os_release,expected", [
    ({"ID": "ubuntu", "VERSION_CODENAME": "noble"}, ("ubuntu", "noble")),
    ({"ID": "debian", "VERSION_CODENAME": "bookworm"}, ("debian", "bookworm")),
    ({"ID": "linuxmint", "ID_LIKE": "ubuntu debian", "VERSION_CODENAME": "wilma",
      "UBUNTU_CODENAME": "noble"}, ("ubuntu", "noble")),
])
def test_distro_detection(monkeypatch, os_release, expected):
    monkeypatch.setattr(L, "_os_release", lambda: os_release)
    assert L._distro() == expected


def test_unsupported_distro_explains_manual_install(monkeypatch):
    monkeypatch.setattr(L, "_os_release", lambda: {"ID": "fedora", "VERSION_ID": "40", "PRETTY_NAME": "Fedora 40"})
    with pytest.raises(L.FetchError, match="dnf install xcb-util-cursor"):
        L._distro()


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def test_locate_package_verifies_index_hash(monkeypatch, tmp_path):
    index = gzip.compress(PACKAGES.encode())
    release = f"SHA256:\n {_sha(index)} 1 universe/binary-amd64/Packages.gz\n"
    keyring = tmp_path / "k.gpg"
    keyring.write_bytes(b"")
    monkeypatch.setitem(L._DISTROS, "ubuntu", dict(L._DISTROS["ubuntu"], keyring=str(keyring)))
    monkeypatch.setattr(L, "_verified_release", lambda mirror, suite, kr: release)
    monkeypatch.setattr(L, "_download", lambda url: index)
    url, sha = L.locate_package("libxcb-cursor0", "amd64", "ubuntu", "noble", log=lambda *a: None)
    assert url == "http://archive.ubuntu.com/ubuntu/pool/universe/x/xcb-util-cursor/libxcb-cursor0_0.1.4-1build1_amd64.deb"
    assert sha == "137c"

    monkeypatch.setattr(L, "_download", lambda url: index + b"tampered")
    with pytest.raises(L.FetchError, match="hash mismatch"):
        L.locate_package("libxcb-cursor0", "amd64", "ubuntu", "noble", log=lambda *a: None)


def test_fetch_rejects_bad_deb_and_installs_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(L, "VENDOR_DIR", tmp_path / "vendor")
    monkeypatch.setattr(L, "_distro", lambda: ("ubuntu", "noble"))
    monkeypatch.setattr(L.shutil, "which", lambda tool: "/usr/bin/" + tool)
    monkeypatch.setattr(L.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": "amd64\n"})())
    monkeypatch.setattr(L, "locate_package", lambda *a, **k: ("http://x/pkg.deb", "0" * 64))
    monkeypatch.setattr(L, "_download", lambda url: b"not the real deb")
    with pytest.raises(L.FetchError, match="hash mismatch"):
        L.fetch(["libxcb-cursor.so.0"], log=lambda *a: None)
    assert not (tmp_path / "vendor").exists()


def test_ubuntu_ports_mirror_for_arm():
    assert L._DISTROS["ubuntu"]["mirror"]("arm64") == "http://ports.ubuntu.com/ubuntu-ports"
    assert L._DISTROS["ubuntu"]["mirror"]("amd64") == "http://archive.ubuntu.com/ubuntu"


def test_preload(monkeypatch, tmp_path):
    loaded = []
    monkeypatch.setattr(L, "VENDOR_DIR", tmp_path)
    monkeypatch.setattr(L.ctypes, "CDLL", lambda path, mode=0: loaded.append((path, mode)))
    assert L.preload(platform="win32") == []
    # system has it -> nothing to do
    monkeypatch.setattr(L, "_loadable", lambda soname: True)
    (tmp_path / "libxcb-cursor.so.0").write_bytes(b"")
    assert L.preload(platform="linux") == []
    # system lacks it, vendored copy exists -> loaded globally
    monkeypatch.setattr(L, "_loadable", lambda soname: False)
    assert L.preload(platform="linux") == ["libxcb-cursor.so.0"]
    assert loaded == [(str(tmp_path / "libxcb-cursor.so.0"), L.ctypes.RTLD_GLOBAL)]


def test_dependency_warning_points_to_fix(monkeypatch):
    monkeypatch.setattr(dependencies, "_qt_binding", lambda: "PyQt6")
    monkeypatch.setattr(dependencies, "_gtk_available", lambda: False)
    monkeypatch.setattr(L, "missing_for_qt", lambda: ["libxcb-cursor.so.0", "libfoo.so.1"])
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    problems, warnings = dependencies._check_gui_backend("linux")
    assert problems == []
    assert "./setup.sh" in warnings[0] and "libxcb-cursor0" in warnings[0]
    assert "libfoo.so.1" in warnings[1] and "package manager" in warnings[1]
    # GTK present -> pywebview uses GTK, Qt libraries don't matter
    monkeypatch.setattr(dependencies, "_gtk_available", lambda: True)
    assert dependencies._check_gui_backend("linux") == ([], [])
    # Wayland session -> Qt does not use the X11 plugin
    monkeypatch.setattr(dependencies, "_gtk_available", lambda: False)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert dependencies._check_gui_backend("linux") == ([], [])
