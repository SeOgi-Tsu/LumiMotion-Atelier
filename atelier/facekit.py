"""Optional, hash-pinned MediaPipe files. Models and video never enter the repository."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile
import threading
from urllib.request import Request, urlopen

from .vision import NeedReview

BUNDLE = "tasks-vision-0.10.32-float16-v1"
PACKAGE = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.32/"
MODEL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
# name -> exact bytes, SHA256. Never load a partially downloaded or modified script.
FILES = {
    "vision_bundle.mjs": (
        137160,
        "de83c48ff329717a27aeb528d5ef5f47f077c628a5302dc483aca5b513e7464b",
    ),
    "vision_wasm_internal.js": (
        204816,
        "6f6b86509cf9e163ea1cfec7edc8cf53732699c04781e4c21c557c1ba402310e",
    ),
    "vision_wasm_internal.wasm": (
        11453626,
        "cb3ec20026a9aecc2a81a93c25630ceb5389297ddb7a5f0bd61dd09cde606b9b",
    ),
    "vision_wasm_nosimd_internal.js": (
        204669,
        "9f8fc960e363f0fb2f42f7937b97ae9cf9a5630490f71031fa90caa9bb121938",
    ),
    "vision_wasm_nosimd_internal.wasm": (
        10647962,
        "924274fcd5ac8985f6570a8573e7971b7bd2d580ba1b8f3beb0ba8f95db6347c",
    ),
    "face_landmarker.task": (
        3758596,
        "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
    ),
}
LOCK = threading.Lock()


def url(name):
    if name == "face_landmarker.task":
        return MODEL
    return PACKAGE + ("" if name.endswith(".mjs") else "wasm/") + name


def directory(home):
    root = Path(home).resolve()
    child = (root / ".tracker" / BUNDLE).resolve()
    if not child.is_relative_to(root):
        raise NeedReview("面捕缓存位置无效。")
    return child


def checked(data, name):
    size, digest = FILES[name]
    return len(data) == size and hashlib.sha256(data).hexdigest() == digest


def valid_file(folder, name):
    if name not in FILES:
        return None
    p = folder / name
    try:
        if p.is_symlink() or p.stat().st_size != FILES[name][0]:
            return None
        data = p.read_bytes()
        return data if checked(data, name) else None
    except OSError:
        return None


def inspect(home):
    root = directory(home)
    missing = [k for k in FILES if valid_file(root, k) is None]
    return dict(ready=not missing, package=BUNDLE, remaining=sum(FILES[k][0] for k in missing))


def download(name):
    req = Request(url(name), headers={"User-Agent": "LumiMotion Studio dependencies"})
    try:
        with urlopen(req, timeout=36) as response:
            return response.read(FILES[name][0] + 1)
    except (OSError, ValueError) as err:
        raise NeedReview("未能下载面捕组件。检查网络，再点重试。已校验文件会保留。") from err


def prepare(home, source=None):
    if not LOCK.acquire(blocking=False):
        raise NeedReview("另一个窗口正在准备面捕。请稍后重试。")
    try:
        root = directory(home)
        root.mkdir(exist_ok=True, parents=True)
        for name in FILES:
            if valid_file(root, name) is not None:
                continue
            data = download(name) if source is None else valid_file(Path(source), name)
            if not data or not checked(data, name):
                raise NeedReview("面捕组件缺失或校验失败，请重试或检查离线目录。" + name)
            fd, tmp = tempfile.mkstemp(prefix="part-", suffix=".tmp", dir=root)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                os.replace(tmp, root / name)
            finally:
                Path(tmp).unlink(missing_ok=True)
        return inspect(home)
    finally:
        LOCK.release()
