"""A user's non-destructive PNG corrections, stored separately from provider plates."""

from __future__ import annotations

import hashlib
import io
import re

import numpy as np
from PIL import Image

from .export import read
from .vision import MAX_BYTES, NeedReview, png


def locate(folder, job, number, ident):
    if (
        job.get("authored")
        or not isinstance(ident, str)
        or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,47}", ident)
        or not isinstance(number, int)
        or not 1 <= number <= job["generation"]
    ):
        raise NeedReview("请在已完成的自动模型中选取一个部件。")
    root = folder / f"v{number}" / "layers"
    info = root / "layers.json"
    if not info.resolve().is_relative_to(folder.resolve()) or not info.is_file():
        raise NeedReview("这份工程没有可编辑的单层 PNG。")
    parts = read(info)
    part = next((p for p in parts["layers"] if p["id"] == ident), None)
    if not part or not re.fullmatch(r"[0-9]{3,4}_[A-Za-z0-9_]+\.png", part["file"]):
        raise NeedReview("找不到这个图层。")
    path = root / part["file"]
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(folder.resolve()):
        raise NeedReview("找不到图层原件。")
    return part, path


def decode(data, rect, size):
    if (
        not isinstance(data, bytes)
        or not 0 < len(data) <= MAX_BYTES
        or not data.startswith(b"\x89PNG\r\n\x1a\n")
    ):
        raise NeedReview("请选透明 PNG 图层，文件不超过 30 MB。")
    x, y, w, h = rect
    try:
        with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
            if getattr(im, "n_frames", 1) != 1 or (
                "A" not in im.getbands() and "transparency" not in im.info
            ):
                raise NeedReview("需要带透明通道的单张 PNG，请隐藏其他图层再导出。")
            if im.size not in ((w, h), tuple(size)):
                raise NeedReview(f"请保持部件 {w} × {h}，也可以按原画布 {size[0]} × {size[1]} 导出。")
            im = im.convert("RGBA")
            if im.size != (w, h):
                bounds = im.getchannel("A").getbbox()
                if bounds and (
                    bounds[0] < x or bounds[1] < y or bounds[2] > x + w or bounds[3] > y + h
                ):
                    raise NeedReview("有可见像素超出原部件区域。请只导出这一层并保留原位。")
                im = im.crop((x, y, x + w, y + h))
            a = np.array(im)
    except (OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise NeedReview("无法读取该 PNG 图层。") from None
    if not np.any(a[..., 3] > 9):
        raise NeedReview("部件完全透明。")
    a[a[..., 3] == 0, :3] = 0
    return a


def stage(folder, job, correction):
    if not isinstance(correction, tuple) or len(correction) != 3:
        raise NeedReview("图层操作无效。")
    number, key, data = correction
    if number != job["generation"] or job["status"] != "done":
        raise NeedReview("版本已变化，请重新打开最新稿再修改。")
    layer, _ = locate(folder, job, number, key)
    changes = dict(job.get("corrections", {}))
    if data is None:
        if key not in changes:
            raise NeedReview("这个部件没有替换记录。")
        changes.pop(key)
    else:
        frame = decode(data, layer["bounds"], [job["width"], job["height"]])
        content = png(frame)
        digest = hashlib.sha256(content).hexdigest()
        root = folder / "corrections"
        if root.is_symlink() or not root.resolve().is_relative_to(folder.resolve()):
            raise NeedReview("修图目录异常。")
        root.mkdir(exist_ok=True)
        dest = root / (digest + ".png")
        if dest.exists():
            if dest.is_symlink() or hashlib.sha256(dest.read_bytes()).hexdigest() != digest:
                raise NeedReview("部件内容已改变。")
        else:
            with dest.open("xb") as f:
                f.write(content)
        changes[key] = {"sha256": digest, "bounds": layer["bounds"]}
    job["corrections"] = changes


def apply(folder, job, stack):
    changes = job.get("corrections", {})
    if not changes:
        return
    active = []
    for layer in stack.data:
        change = changes.get(layer.id)
        if not change:
            continue
        digest = change["sha256"]
        if not re.fullmatch("[a-f0-9]{64}", digest) or list(layer.bounds) != change["bounds"]:
            continue
        path = folder / "corrections" / (digest + ".png")
        if (
            not path.resolve().is_relative_to(folder.resolve())
            or path.is_symlink()
            or not path.is_file()
            or path.stat().st_size > MAX_BYTES
        ):
            continue
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            continue
        layer.pixels = decode(data, layer.bounds, (stack.w, stack.h))
        layer.paint = "retouched"
        stack.report["regions"][layer.id] = int(np.count_nonzero(layer.pixels[..., 3] > 80))
        active.append(layer.id)
    stack.report["corrections"] = active
    if len(active) != len(changes):
        stack.report["warnings"].append(
            "部分修正层的尺寸、位置或内容已改变，本次保留了对应的自动图层。"
        )
