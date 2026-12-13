"""Build a transferable model and verify the references in the final ZIP."""

from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import re
import struct
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

from . import VERSION
from .performance import expressions, motions, opening, physics, vtube
from .psd import save_psd
from .rig import Binding
from .vision import PALETTE, save


def dump(path, obj):
    Path(path).write_text(
        json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=1), encoding="utf8"
    )


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def safe_title(s):
    return (
        re.sub(r"[^\w\u4e00-\u9fff. ·-]+", "", str(s), flags=re.UNICODE)[:55].strip(" .")
        or "New Avatar"
    )


def identity(src, title, uid):
    digest = hashlib.sha256(src.tobytes() + title.encode("utf8") + uid.encode("ascii")).hexdigest()
    base = re.sub("[^A-Za-z0-9_-]", "", title)[:22].strip("_-") or "Avatar"
    return "LM_" + base + "_" + digest[:8], digest


def pack(path, folder, files, root, swap=None):
    swap = swap or {}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        for f in sorted(files):
            if not f.is_file():
                continue
            name = f.relative_to(folder).as_posix()
            if name in swap:
                z.writestr(root + "/" + name, swap[name])
            else:
                z.write(f, root + "/" + name)
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise IOError("压缩包校验失败。")


def preview(binding, textures):
    def raw(arr, kind="<f4"):
        return base64.b64encode(np.ascontiguousarray(arr, dtype=kind).tobytes()).decode("ascii")

    def keyframes(obj):
        a = dict(
            id=obj.key,
            pa=obj.parent,
            ax=[k.key for k in obj.axes],
            frames=[raw(f) for f in obj.frames],
        )
        if hasattr(obj, "indices"):
            a.update(
                uv=raw(obj.uv),
                tri=raw(obj.indices, "<u2"),
                alpha=obj.alpha,
                tex=obj.texture,
                mask=obj.mask,
            )
        else:
            a.update(nx=obj.nx, ny=obj.ny)
        return a

    s = binding.stack
    return dict(
        width=s.w,
        height=s.h,
        textures=textures,
        modifiers=binding.adjust,
        landmarks=s.m.as_json(),
        layers=[p.record() for p in s.data],
        parameters=[
            dict(id=k.key, name=k.label, keys=k.keys, family=k.family, initial=k.initial)
            for k in binding.axes
        ],
        meshes=[keyframes(p) for p in binding.meshes],
        warps=[keyframes(p) for p in binding.warps],
    )


def check_binary(buf, nodes):
    if buf[:6] != b"MOC3\x01\x00" or len(buf) < 1984:
        raise ValueError("MOC3 文件头校验失败")
    start = struct.unpack_from("<I", buf, 64)[0]
    counts = struct.unpack_from("<23i", buf, start)
    if (counts[0], counts[1], counts[4], counts[5]) != nodes:
        raise ValueError("参数或网格数量不匹配。")
    return dict(bytes=len(buf), meshes=counts[4], parameters=counts[5], deformers=counts[1])


def verify_zip(file, stem, axes):
    """Structural verification only. It does not simulate an official Core."""
    prefix = stem + "/"
    with zipfile.ZipFile(file) as z:
        actual = set(z.namelist())

        def get(f):
            if not isinstance(f, str) or ".." in f.split("/") or prefix + f not in actual:
                raise ValueError("模型引用不完整。")
            return z.read(prefix + f)

        def doc(f):
            return json.loads(get(f))

        vts = doc(stem + ".vtube.json")
        refs = doc(vts["FileReferences"]["Model"])["FileReferences"]
        if get(refs["Moc"])[:4] != b"MOC3":
            raise ValueError("缺少模型二进制。")
        for f in refs["Textures"] + [vts["FileReferences"]["Icon"]]:
            with Image.open(io.BytesIO(get(f))) as pic:
                if pic.format != "PNG" or pic.mode != "RGBA":
                    raise ValueError("图集需要 RGBA PNG。")
                pic.verify()
        manifest = doc(refs["DisplayInfo"])
        if {a["Id"] for a in manifest["Parameters"]} != set(axes):
            raise ValueError("显示名称和参数不同步。")
        for m in [r for items in refs["Motions"].values() for r in items]:
            c = doc(m["File"])
            if not all(k["Id"] in axes and len(k["Segments"]) >= 5 for k in c["Curves"]):
                raise ValueError("未知动作参数。")
        for f in refs["Expressions"]:
            if any(p["Id"] not in axes for p in doc(f["File"])["Parameters"]):
                raise ValueError("未知表情参数。")
        for g in doc(refs["Physics"])["PhysicsSettings"]:
            if any(r["Source"]["Id"] not in axes for r in g["Input"]) or any(
                r["Destination"]["Id"] not in axes for r in g["Output"]
            ):
                raise ValueError("物理参数缺失。")
        for v in vts["ParameterSettings"]:
            if v["OutputLive2D"] not in axes:
                raise ValueError("VTS 映射无效。")
        for entry in vts["Hotkeys"]:
            if entry["File"]:
                get(entry["File"])
        for name in ("IdleAnimation", "IdleAnimationWhenTrackingLost"):
            if vts["FileReferences"][name]:
                get(vts["FileReferences"][name])
    return len(vts["ParameterSettings"])


def icon(stack):
    m = stack.m
    d = m.distance
    src = Image.fromarray(stack.source.copy())
    src.putalpha(Image.fromarray(stack.alpha))
    size = int(max(40, min(stack.h, 3.74 * d)))
    x = round(m.center - size / 2)
    y = round(m.ey - 0.48 * size)
    crop = src.crop((x, y, x + size, y + size)).resize((512, 512), Image.Resampling.LANCZOS)
    return crop


def output(stack, title, uid, options, dest, emit=None):
    dest = Path(dest)
    emit = emit or (lambda *a: None)
    title = safe_title(title)
    stem, digest = identity(stack.source, title, uid)
    folder = dest / "model"
    folder.mkdir(parents=True, exist_ok=True)
    art = dest / "layers"
    art.mkdir(parents=True, exist_ok=True)
    emit("rig", "生成形变器和面部关键形", 0.70)
    binding = Binding(stack, options)
    axes = {a.key: a for a in binding.axes}
    motion_set = motions(axes, binding.adjust)
    express = expressions(axes)
    physics_data = physics(axes, binding.adjust)
    buf = binding.binary()
    report = check_binary(buf, (len(stack.data), len(binding.warps), len(stack.data), len(axes)))
    (folder / (stem + ".moc3")).write_bytes(buf)
    textures = [f"{stem}.{binding.size}/texture_{i:02d}.png" for i in range(len(binding.pages))]
    for path, img in zip(textures, binding.pages):
        save(folder / path, img)
    icon(stack).save(folder / (stem + "_icon.png"))
    groups = list(dict.fromkeys(p.family for p in binding.axes))
    names = dict(
        Version=3,
        Parameters=[
            dict(Id=p.key, GroupId="Group" + str(1 + groups.index(p.family)), Name=p.label)
            for p in binding.axes
        ],
        ParameterGroups=[
            dict(Id="Group" + str(i + 1), GroupId="", Name=g) for i, g in enumerate(groups)
        ],
        Parts=[dict(Id="Part" + p.id, Name=p.name) for p in stack.data],
    )
    dump(folder / (stem + ".cdi3.json"), names)
    dump(folder / (stem + ".physics3.json"), physics_data)
    refs = dict(
        Moc=stem + ".moc3",
        Textures=textures,
        Physics=stem + ".physics3.json",
        DisplayInfo=stem + ".cdi3.json",
        Expressions=[],
        Motions={},
    )
    for k, v in motion_set.items():
        f = stem + "_" + k + ".motion3.json"
        refs["Motions"][k] = [{"File": f}]
        dump(folder / f, v)
    for k, v in express.items():
        f = stem + "_" + k + ".exp3.json"
        refs["Expressions"].append(dict(Name=k, File=f))
        dump(folder / f, v)
    dump(
        folder / (stem + ".model3.json"),
        dict(
            Version=3,
            FileReferences=refs,
            Groups=[
                dict(Target="Parameter", Name="EyeBlink", Ids=["ParamEyeLOpen", "ParamEyeROpen"]),
                dict(Target="Parameter", Name="LipSync", Ids=["ParamMouthOpenY"]),
            ],
            HitAreas=[],
        ),
    )
    emit("export", "打包图集、动作和两套 VTS 预设", 0.82)
    vfile = stem + ".vtube.json"
    mic = vtube(stem, title, digest, axes, False, binding.adjust)
    camera = vtube(stem, title, digest, axes, True, binding.adjust)
    dump(folder / vfile, mic)
    files = list(folder.rglob("*"))
    for key, preset in [("mic", mic), ("camera", camera)]:
        bundle = dest / (key + ".zip")
        pack(
            bundle,
            folder,
            files,
            stem,
            {vfile: json.dumps(preset, ensure_ascii=False, indent=1).encode("utf8")},
        )
        report[key] = verify_zip(bundle, stem, axes)
    record = []
    for i, p in enumerate(stack.data):
        item = p.record()
        f = f"{i + 1:03d}_{p.id}.png"
        # Include centred full-canvas PNGs for drag-and-drop editing as well
        # as compact cutouts with pixel offsets for other rigging tools.
        save(art / f, p.pixels)
        x, y, w, h = p.bounds
        page = np.zeros((stack.h, stack.w, 4), "uint8")
        page[y : y + h, x : x + w] = p.pixels
        save(art / "aligned" / f, page)
        record.append(dict(file=f, aligned="aligned/" + f, **item))
    dump(
        art / "layers.json",
        dict(canvas=[stack.w, stack.h], landmarks=stack.m.as_json(), layers=record),
    )
    save_psd(stack, dest / "art.psd")
    save(dest / "map.png", np.dstack((PALETTE[stack.labels], stack.alpha)))
    pack(dest / "parts.zip", art, list(art.rglob("*")), stem + "_parts")
    render = preview(binding, textures)
    render.update(motions=motion_set, expressions=express, opening=opening(axes))
    (dest / "preview.json.gz").write_bytes(
        gzip.compress(
            json.dumps(render, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
                "utf8"
            ),
            compresslevel=3,
            mtime=0,
        )
    )
    report.update(
        version=VERSION,
        name=title,
        folder=stem,
        width=stack.w,
        height=stack.h,
        motions=len(motion_set),
        expressions=len(express),
        textures=len(textures),
        motionNames=list(motion_set),
        expressionNames=list(express),
        adjust=binding.adjust,
        physics=physics_data["Meta"]["PhysicsSettingCount"],
        analysis=stack.report,
        vtsZipChecked=True,
        generatedFiles={
            name: dict(
                bytes=(dest / name).stat().st_size,
                sha256=hashlib.sha256((dest / name).read_bytes()).hexdigest(),
            )
            for name in ("mic.zip", "camera.zip", "art.psd", "parts.zip")
        },
    )
    dump(dest / "report.json", report)
    emit("verify", "已校验模型引用和压缩包", 0.991)
    return report
