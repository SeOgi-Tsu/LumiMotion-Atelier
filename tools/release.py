"""Package only the committed, allow-listed tree. No working files or model cache.
For a portable build, provide the directory of archives from runtime-lock.json.
The archives are verified and expanded from scratch. Never copy a user's runtime.
"""

import argparse
import hashlib
import io
import json
import re
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
SKILL = ".agents/skills/lumimotion/"
APP = "LumiMotion-Atelier/"
FILES = {
    "README.md",
    "LICENSE",
    "NOTICE.md",
    ".gitignore",
    ".gitattributes",
    "requirements.txt",
    "studio.py",
    "runtime-lock.json",
    "启动风笺.cmd",
}
DIRS = ("atelier/", "licenses/", "ui/", "tests/", "tools/", "docs/", "example/", SKILL)
PTH = b"python313.zip\r\n.\r\nLib\\site-packages\r\n..\r\n"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def verify_path(name):
    p = PurePosixPath(name)
    if not p.parts or p.is_absolute() or ".." in p.parts or ":" in name or "\\" in name:
        raise ValueError("Unsafe archive path")
    if any(w.casefold() in (".env", ".git", "secrets", "__pycache__") for w in p.parts):
        raise ValueError("Unexpected private file")


def verify_assets(tree):
    """Fail closed on unknown binary assets, frozen examples or user-session files."""
    pins = json.loads(tree["tools/share-assets.json"])
    # Only code, config and documentation may change without a dedicated asset review.
    text_types = {".py", ".md", ".html", ".css", ".js", ".cjs", ".ps1", ".cmd", ".txt", ".yaml"}
    standalone = {
        ".gitignore",
        ".gitattributes",
        "LICENSE",
        "runtime-lock.json",
        "tools/share-assets.json",
    }
    for name, data in tree.items():
        p = PurePosixPath(name)
        if any(
            part.casefold() in {".tracker", "projects", "private", "plates", "cache", "runtime"}
            for part in p.parts
        ):
            raise ValueError("Private working directory in source " + name)
        if name in pins:
            if hashlib.sha256(data).hexdigest() != pins[name]:
                raise ValueError("Asset changed since review " + name)
            continue
        if name.startswith(("example/", "ui/media/")) or (
            name not in standalone and p.suffix.lower() not in text_types
        ):
            raise ValueError("Unreviewed file in distribution " + name)
        if b"\0" in data:
            raise ValueError("Unexpected binary in source " + name)
        data.decode("utf-8")
    if set(pins) - tree.keys():
        raise ValueError("Missing reviewed assets")


def source_tree():
    if git("status", "--porcelain", "--untracked-files=normal").strip():
        raise ValueError("Commit the intended changes first. Working files are never packaged.")
    data = git("archive", "--format=zip", "HEAD")
    out = {}
    with zipfile.ZipFile(io.BytesIO(data)) as repo:
        for entry in repo.infolist():
            if entry.is_dir():
                continue
            name = entry.filename
            verify_path(name)
            if name not in FILES and not name.startswith(DIRS):
                raise ValueError("Unexpected source path " + name)
            if name.casefold().endswith(
                (".pyc", ".exe", ".dll", ".key", ".pem", ".log", ".cmd.bak")
            ):
                raise ValueError("Unexpected runtime or key file")
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("Symbolic links are not packaged")
            out[name] = repo.read(entry)
    verify_assets(out)
    for name in (
        "studio.py",
        "ui/perform.html",
        "ui/perform.css",
        "ui/perform.js",
        "ui/face-map.js",
        "ui/face-worker.js",
        "ui/take.js",
        "ui/signup.js",
        "ui/reel.js",
        "atelier/registration.py",
        "atelier/facekit.py",
        "docs/面捕与录制.md",
        "ui/index.html",
        "atelier/assets/lbpcascade_animeface.xml",
        "ui/media/sakura.jpg",
        "ui/media/swan.jpg",
        "ui/media/greeting.mp3",
        "ui/voice.js",
        "ui/video.js",
        "ui/audition.js",
        "ui/audition.css",
        "atelier/flow.py",
        "atelier/google_nb3.py",
        "example/project.json",
        "example/v1/mic.zip",
        "example/v1/camera.zip",
        "licenses/PrismRig.txt",
        SKILL + "SKILL.md",
    ):
        if name not in out:
            raise ValueError("Missing " + name)
    sample = json.loads(out["example/project.json"])
    if sample["id"] != "example" or sample.get("workbench") or sample.get("tasks"):
        raise ValueError("Example still contains job metadata")
    return out


def portable_files(source, wheels):
    root = "runtime/"
    for item in json.loads(source["runtime-lock.json"]):
        f = Path(wheels) / item["file"]
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("Missing or invalid archive " + item["file"])
        prefix = root if item["name"] == "python" else root + "Lib/site-packages/"
        with zipfile.ZipFile(f) as z:
            for entry in z.infolist():
                if entry.is_dir():
                    continue
                verify_path(entry.filename)
                name = prefix + entry.filename
                if name == root + "python313._pth":
                    continue
                yield name, z.read(entry)
    yield root + "python313._pth", PTH
    yield root + ".complete", b"1"


def skill_files(src):
    for path, data in src.items():
        if path.startswith(SKILL):
            yield "lumimotion/" + path[len(SKILL) :], data
        elif path.startswith(("atelier/", "licenses/", "ui/", "example/")) or path in (
            "studio.py",
            "runtime-lock.json",
            "docs/Google.md",
            "docs/面捕与录制.md",
            "docs/动作验收.md",
            "docs/VTS使用.md",
            "docs/选型对照.md",
            "requirements.txt",
            "tools/bootstrap.ps1",
            "LICENSE",
            "NOTICE.md",
            "启动风笺.cmd",
        ):
            yield "lumimotion/app/" + path, data


def package(dest, entries):
    print("Building", dest.name, flush=True)
    seen = set()
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as out:
        for name, data in entries:
            verify_path(name)
            if name.casefold() in seen:
                raise ValueError("Duplicate path " + name)
            seen.add(name.casefold())
            if name.endswith(".cmd"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            row = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            row.external_attr = 0o100644 << 16
            row.create_system = 3
            out.writestr(row, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    with zipfile.ZipFile(dest) as z:
        if z.testzip():
            raise ValueError("Archive checksum error")
    return hashlib.sha256(dest.read_bytes()).hexdigest() + "  " + dest.name


def release():
    import itertools

    p = argparse.ArgumentParser()
    p.add_argument("destination", type=Path)
    p.add_argument("--wheels", type=Path, help="Folder containing verified Windows archives")
    args = p.parse_args()
    base = args.destination.resolve()
    if base.is_relative_to(ROOT):
        raise ValueError("Choose an output directory outside the repository")
    src = source_tree()
    version = re.search(
        r'VERSION\s*=\s*["\']([\d.]+)["\']', src["atelier/__init__.py"].decode()
    ).group(1)
    base.mkdir(exist_ok=True, parents=True)

    def app(entries):
        for name, data in entries:
            yield APP + name, data

    hashes = [
        package(base / ("LumiMotion-Atelier-" + version + "-source.zip"), app(src.items())),
        package(base / ("lumimotion-skill-" + version + ".zip"), skill_files(src)),
    ]
    if args.wheels:
        all_files = itertools.chain(src.items(), portable_files(src, args.wheels))
        hashes.append(
            package(base / ("LumiMotion-Atelier-" + version + "-win64.zip"), app(all_files))
        )
    (base / "SHA256SUMS.txt").write_text("\n".join(hashes) + "\n", "utf8")
    print("Verified", len(hashes), "packages")


if __name__ == "__main__":
    release()
