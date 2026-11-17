"""Native Linux libraries that Qt needs but the system may lack - fetched without root.

Qt >= 6.5 (the PyQt6 wheels pywebview uses on Linux) needs libxcb-cursor.so.0
to open windows on X11. On Ubuntu it lives in the "universe" component
(package libxcb-cursor0), so `apt install` often cannot find it, and
installing it system-wide needs root anyway.

Workaround, no root needed:

    python3 -m pdf_toolbox.linux_libs          (./setup.sh runs this)

downloads the distribution's own .deb for the missing library, verified the
same way apt does it (InRelease signed with the distro keyring -> Packages
index hash -> .deb hash), and unpacks the library into .venv/vendor-libs/.
At start-up the app calls preload(), which loads it before Qt starts, so Qt's
xcb plugin finds it.

Standard library only (plus the gpgv / dpkg tools every Debian/Ubuntu has).
"""
import ctypes
import gzip
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from . import runtime

PROJECT_DIR = Path(__file__).resolve().parent.parent
VENDOR_DIR = PROJECT_DIR / ".venv" / "vendor-libs"

# Libraries we know how to fetch: soname -> Debian/Ubuntu package name.
FETCHABLE = {
    "libxcb-cursor.so.0": "libxcb-cursor0",
}

# Where to download from, per distribution (os-release ID).
_DISTROS = {
    "ubuntu": {
        "mirror": lambda arch: "http://archive.ubuntu.com/ubuntu" if arch in ("amd64", "i386")
        else "http://ports.ubuntu.com/ubuntu-ports",
        "keyring": "/usr/share/keyrings/ubuntu-archive-keyring.gpg",
        "components": ("main", "universe"),
    },
    "debian": {
        "mirror": lambda arch: "http://deb.debian.org/debian",
        "keyring": "/usr/share/keyrings/debian-archive-keyring.gpg",
        "components": ("main",),
    },
}


class FetchError(RuntimeError):
    pass


# ---- runtime -------------------------------------------------------------------

def _loadable(soname):
    """True if the dynamic loader can find `soname` (system paths / LD_LIBRARY_PATH)."""
    try:
        ctypes.CDLL(soname)
        return True
    except OSError:
        return False


def _vendored(soname):
    """A fetched copy (.venv/vendor-libs) or, in a binary, the bundled copy."""
    for directory in (VENDOR_DIR, runtime.bundle_dir()) if runtime.FROZEN else (VENDOR_DIR,):
        path = directory / soname
        if path.exists():
            return path
    return None


def preload(platform=sys.platform):
    """Load vendored copies of missing libraries so Qt can use them. Call before Qt starts."""
    loaded = []
    if not platform.startswith("linux"):
        return loaded
    for soname in FETCHABLE:
        path = _vendored(soname)
        if path and not _loadable(soname):
            ctypes.CDLL(str(path), mode=ctypes.RTLD_GLOBAL)
            loaded.append(soname)
    return loaded


def qt_xcb_plugin():
    """Path of the installed Qt X11 platform plugin (libqxcb.so), or None."""
    import importlib.util
    for binding, rel in (("PyQt6", "Qt6"), ("PySide6", "Qt"), ("PyQt5", "Qt5"), ("PySide2", "Qt")):
        try:
            spec = importlib.util.find_spec(binding)
        except (ImportError, ValueError):
            continue
        if spec and spec.submodule_search_locations:
            for base in spec.submodule_search_locations:
                plugin = Path(base) / rel / "plugins" / "platforms" / "libqxcb.so"
                if plugin.exists():
                    return plugin
    return None


def missing_for_qt():
    """Sonames Qt's X11 plugin needs that are neither on the system nor vendored."""
    plugin = qt_xcb_plugin()
    if plugin and shutil.which("ldd"):
        env = dict(os.environ)
        env["LD_LIBRARY_PATH"] = os.pathsep.join(filter(None, [str(VENDOR_DIR), env.get("LD_LIBRARY_PATH")]))
        out = subprocess.run(["ldd", str(plugin)], capture_output=True, text=True, env=env).stdout
        return sorted({line.split()[0] for line in out.splitlines() if "not found" in line})
    return [s for s in FETCHABLE if not _loadable(s) and not _vendored(s)]


# ---- fetching (no root) -----------------------------------------------------------

def _os_release():
    info = {}
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            key, _, value = line.partition("=")
            info[key] = value.strip().strip('"')
    except OSError:
        pass
    return info


def _distro():
    info = _os_release()
    ids = [info.get("ID", "")] + info.get("ID_LIKE", "").split()
    name = next((i for i in ids if i in _DISTROS), None)
    codename = info.get("VERSION_CODENAME") or info.get("UBUNTU_CODENAME")
    if name is None or not codename:
        raise FetchError(
            f"automatic download only supports Debian/Ubuntu (found {info.get('PRETTY_NAME', 'unknown')}).\n"
            "Install the library with your package manager, e.g. Fedora: sudo dnf install xcb-util-cursor, "
            "Arch: sudo pacman -S xcb-util-cursor"
        )
    if name == "ubuntu" and info.get("ID") != "ubuntu":
        codename = info.get("UBUNTU_CODENAME") or codename  # e.g. Linux Mint
    return name, codename


def _download(url):
    with urllib.request.urlopen(url, timeout=60) as resp:
        return resp.read()


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _verified_release(mirror, suite, keyring):
    """Download dists/<suite>/InRelease and return its content after gpgv verification."""
    signed = _download(f"{mirror}/dists/{suite}/InRelease")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "InRelease"
        src.write_bytes(signed)
        result = subprocess.run(
            ["gpgv", "--keyring", keyring, "--output", "-", str(src)],
            capture_output=True,
        )
    if result.returncode != 0:
        raise FetchError(f"signature check failed for {suite}/InRelease:\n{result.stderr.decode(errors='replace')}")
    return result.stdout.decode()


def _release_sha256(release_text, path):
    in_sha = False
    for line in release_text.splitlines():
        if not line.startswith(" "):
            in_sha = line.startswith("SHA256:")
            continue
        if in_sha:
            digest, _size, name = line.split()
            if name == path:
                return digest
    return None


def _find_package(packages_text, package):
    for stanza in packages_text.split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in stanza.splitlines() if ": " in line and not line.startswith(" ")
        )
        if fields.get("Package") == package:
            return fields
    return None


def locate_package(package, arch, distro, codename, log=print):
    """Return (url, sha256) of `package` from the distro's signed indexes."""
    conf = _DISTROS[distro]
    mirror = conf["mirror"](arch)
    if not Path(conf["keyring"]).exists():
        raise FetchError(f"keyring {conf['keyring']} not found; cannot verify downloads")
    for suite in (f"{codename}-updates", codename):
        try:
            release = _verified_release(mirror, suite, conf["keyring"])
        except (OSError, ValueError) as e:
            log(f"  {suite}: {e}")
            continue
        for comp in conf["components"]:
            index_path = f"{comp}/binary-{arch}/Packages.gz"
            expected = _release_sha256(release, index_path)
            if not expected:
                continue
            data = _download(f"{mirror}/dists/{suite}/{index_path}")
            if _sha256(data) != expected:
                raise FetchError(f"hash mismatch for {suite}/{index_path}")
            found = _find_package(gzip.decompress(data).decode(errors="replace"), package)
            if found:
                log(f"  found {package} {found['Version']} in {suite}/{comp}")
                return f"{mirror}/{found['Filename']}", found["SHA256"]
    raise FetchError(f"package {package} not found for {distro} {codename} ({arch})")


def fetch(sonames=None, log=print):
    """Download and unpack missing libraries into VENDOR_DIR. Returns the sonames installed."""
    sonames = [s for s in (sonames or FETCHABLE) if s in FETCHABLE]
    for tool in ("gpgv", "dpkg", "dpkg-deb"):
        if not shutil.which(tool):
            raise FetchError(f"required tool '{tool}' not found")
    distro, codename = _distro()
    arch = subprocess.run(["dpkg", "--print-architecture"], capture_output=True, text=True, check=True).stdout.strip()
    installed = []
    for soname in sonames:
        package = FETCHABLE[soname]
        log(f"Fetching {package} ({soname}) for {distro} {codename} {arch} ...")
        url, sha = locate_package(package, arch, distro, codename, log=log)
        deb = _download(url)
        if _sha256(deb) != sha:
            raise FetchError(f"hash mismatch for {url}")
        with tempfile.TemporaryDirectory() as tmp:
            deb_path = Path(tmp) / "pkg.deb"
            deb_path.write_bytes(deb)
            subprocess.run(["dpkg-deb", "-x", str(deb_path), str(Path(tmp) / "root")], check=True)
            libs = [p for p in (Path(tmp) / "root").rglob("*.so*") if p.is_file() or p.is_symlink()]
            VENDOR_DIR.mkdir(parents=True, exist_ok=True)
            for lib in libs:
                target = VENDOR_DIR / lib.name
                if target.exists() or target.is_symlink():
                    target.unlink()
                shutil.copy2(lib, target, follow_symlinks=False)
        if not (VENDOR_DIR / soname).exists():
            raise FetchError(f"{package} did not contain {soname}")
        log(f"  installed {soname} into {VENDOR_DIR}")
        installed.append(soname)
    return installed


def main(platform=sys.platform):
    if not platform.startswith("linux"):
        print("Nothing to do: extra native libraries are only needed on Linux.")
        return 0
    needed = [s for s in FETCHABLE if not _loadable(s) and not _vendored(s)]
    if not needed:
        print("Native libraries for Qt: OK (nothing to fetch).")
        return 0
    try:
        fetch(needed)
    except (FetchError, OSError, subprocess.CalledProcessError) as e:
        print(f"Could not fetch {', '.join(needed)}: {e}", file=sys.stderr)
        print("Alternative (needs root): sudo apt install " + " ".join(FETCHABLE[s] for s in needed)
              + "   (on Ubuntu enable 'universe' first: sudo add-apt-repository universe && sudo apt update)",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
