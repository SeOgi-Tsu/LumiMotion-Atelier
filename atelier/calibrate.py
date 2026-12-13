"""Local tuning for hand-authored Atelier scenes.

The base is a local project snapshot. It is never deserialized as executable
code or accepted as an upload. Always derive a new revision from this same
snapshot to avoid multiplying an earlier adjustment twice.
"""

import base64
import gzip
import hashlib
import json
import re
import shutil
from pathlib import Path

import numpy as np

from . import VERSION
from .export import check_binary, dump, pack, read, verify_zip
from .moc import Axis, Deformer, Mesh, write_moc
from .performance import opening
from .vision import NeedReview


def adjust_geometry(scene, options):
    params = {
        v["id"]: Axis(v["id"], v["name"], v["family"], v["keys"], v["initial"])
        for v in scene["parameters"]
    }
    groups = {
        "turn": "AngleX AngleY AngleZ",
        "breath": "Breath Rib Collar",
        "flow": "HairFront HairSide HairSideTip HairBack HairBackTip HairLooseR HairLooseL Ribbon RibbonTip Veil Pendant Butterfly Wing PinSwing Hem Chiffon Tassel Strays Loose Halo Sleeve",
        "gaze": "EyeBallX EyeBallY",
        "open": "MouthOpenY",
    }
    factors = {
        "Param" + name: options.get(key, 1.0)
        for key, names in groups.items()
        for name in names.split()
    }

    def arr(b, dtype="<f4"):
        return np.frombuffer(base64.b64decode(b, validate=True), dtype=dtype)

    def forms(obj):
        axes = [params[a] for a in obj["ax"]]
        mat = np.stack([arr(v) for v in obj["frames"]])
        shape = [len(k.keys) for k in reversed(axes)]
        cube = mat.reshape((*shape, -1))
        edited = False
        for pos, k in enumerate(reversed(axes)):
            f = factors.get(k.key, 1.0)
            if abs(f - 1.0) < 0.0001:
                continue
            # Scale the displacement at the same coordinates on the other
            # axes. Do not translate masks or change opacity when tuning lips.
            j = int(np.argmin(np.abs(np.array(k.keys) - k.initial)))
            at = np.take(cube, [j], axis=pos)
            cube[:] = at + np.float32(f) * (cube - at)
            edited = True
        if edited:
            obj["frames"] = [
                base64.b64encode(form.astype("<f4", copy=False)).decode("ascii") for form in mat
            ]
        return axes, mat

    defs = []
    meshes = []
    for v in scene["warps"]:
        axes, mat = forms(v)
        defs.append(Deformer(v["id"], v["pa"], axes, mat, v["nx"], v["ny"], ()))
    for v in scene["meshes"]:
        axes, mat = forms(v)
        meshes.append(
            Mesh(
                v["id"],
                v["pa"],
                axes,
                mat,
                arr(v["uv"]),
                arr(v["tri"], "<u2"),
                v["alpha"],
                v["tex"],
                v["mask"],
            )
        )
    buf = write_moc(scene["width"], scene["height"], list(params.values()), meshes, defs)
    return buf, params, check_binary(buf, (len(meshes), len(defs), len(meshes), len(params)))


def retime(motion, pace):
    if abs(pace - 1.0) < 0.0001:
        return
    dur = motion["Meta"]["Duration"]
    length = round(dur * 60 / pace) / 60
    for curve in motion["Curves"]:
        seg = curve["Segments"]
        if any(k != 0 for k in seg[2::3]):
            raise NeedReview("此动作不是线性采样，请保留原速度。")
        for i in range(0, len(seg), 3):
            seg[i] = round(seg[i] * length / dur, 7)
    motion["Meta"]["Duration"] = round(length, 7)


def calibrate(folder, title, adjust, dest, emit):
    baseline = folder / "basis"
    if baseline.is_symlink() or not baseline.is_dir():
        raise NeedReview("找不到本地绑定底稿。")

    def trusted(rel):
        name = Path(rel)
        if (
            name.is_absolute()
            or name.drive
            or ".." in name.parts
            or ":" in str(name)
            or not (baseline / rel).resolve().is_relative_to(baseline.resolve())
        ):
            raise NeedReview("工程引用越界。")
        return baseline / rel

    emit("bind", "加载原始绑定和分层底稿", 0.21)
    scene = json.loads(gzip.decompress(trusted("preview.json.gz").read_bytes()))
    report = read(trusted("report.json"))
    stem = report["folder"]
    if not re.fullmatch("[a-zA-Z0-9_-]{1,60}", stem):
        raise NeedReview("基础工程名称无效。")
    model = dest / "model"
    model.mkdir(parents=True, exist_ok=False)
    refs = read(trusted("model/" + stem + ".model3.json"))["FileReferences"]
    scene["modifiers"] = adjust
    buf, params, counts = adjust_geometry(scene, adjust)
    report.update(counts)
    scene["opening"] = opening(params)
    (model / (stem + ".moc3")).write_bytes(buf)
    emit("bind", "保存角度、视线和呼吸幅度", 0.55)
    for name in [stem + ".model3.json", stem + ".cdi3.json", stem + "_icon.png", *refs["Textures"]]:
        src = trusted("model/" + name)
        if not src.resolve().is_relative_to((baseline / "model").resolve()):
            raise NeedReview("模型素材引用越界。")
        out = model / name
        out.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(src, out)
    for key, clip in scene["motions"].items():
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", key):
            raise NeedReview("动作名称无效。")
        if clip["Meta"].get("Loop"):
            retime(clip, adjust.get("pace", 1.0))
        dump(model / f"{stem}_{key}.motion3.json", clip)
    for key, exp in scene["expressions"].items():
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", key):
            raise NeedReview("表情名称无效。")
        dump(model / f"{stem}_{key}.exp3.json", exp)
    physics = read(trusted("model/" + stem + ".physics3.json"))
    for group in physics["PhysicsSettings"]:
        for p in group["Vertices"][1:]:
            p["Delay"] = round(min(0.99, max(0.35, p["Delay"] * adjust.get("lag", 1.0) ** 0.42)), 5)
    dump(model / (stem + ".physics3.json"), physics)
    emit("export", "打包保留专属手势的双版本模型", 0.78)
    vfile = stem + ".vtube.json"
    for key in ["mic", "camera"]:
        preset = read(trusted(key + ".vtube.json"))
        preset["Name"] = title
        for p in preset["ParameterSettings"]:
            p["Smoothing"] = max(1, round(p["Smoothing"] * adjust.get("steady", 1.0)))
        if key == "mic":
            dump(model / vfile, preset)
        data = json.dumps(preset, ensure_ascii=False, indent=1).encode()
        pack(dest / (key + ".zip"), model, list(model.rglob("*")), stem, {vfile: data})
        report[key] = verify_zip(dest / (key + ".zip"), stem, params)
    (dest / "preview.json.gz").write_bytes(
        gzip.compress(
            json.dumps(scene, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(),
            compresslevel=3,
            mtime=0,
        )
    )
    for name in ["map.png", "parts.zip", "art.psd"]:
        shutil.copyfile(trusted(name), dest / name)
    report.update(
        version=VERSION,
        name=title,
        adjust=adjust,
        vtsZipChecked=True,
        generatedFiles={
            n: dict(
                bytes=(dest / n).stat().st_size,
                sha256=hashlib.sha256((dest / n).read_bytes()).hexdigest(),
            )
            for n in ["mic.zip", "camera.zip", "parts.zip", "art.psd"]
        },
    )
    dump(dest / "report.json", report)
    emit("verify", "已核对参数、贴图与 VTS 快捷键", 0.991)
    return report
