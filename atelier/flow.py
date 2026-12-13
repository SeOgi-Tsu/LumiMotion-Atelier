"""Manual Google Flow hand-off. The only network participant is the user's browser in Flow.

Imports are content-addressed. File and archive names are hints only, never
used as paths or sent to a remote service. A slot can be reassigned and
the unfinished job resumed without reimporting the other layers.
"""

import hashlib
import io
import math
import re
import zipfile
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

from .google_nb3 import description
from .locking import Lease
from .prompts import DETAIL, NAMES, PROMPTS
from .vision import (
    BACK,
    BODY,
    EYE,
    FACE,
    FRONT,
    MAX_BYTES,
    PALETTE,
    NeedReview,
    align_output,
    box,
    canvas,
    eye_from_layer,
    keep,
    landmarks,
    local_map,
    matte,
    palette_map,
    png,
    rgba,
)

MAX_IMPORT = 96 * 1024 * 1024
MAX_FILES = 16
FLOW_PROMPT = description("decompose")
KIT = """风笺 × Google Flow
1   到 https://flow.google.com/ 用自己的账号新建项目，只上传 source.png。
2   在图片编辑中用 Image Extract 提取图层。可在提供图层说明的位置参考 extract.txt。
    请求从底到顶的底色、后发、身体、素面、双眼、前发。实际得到的数量和顺序可能不同。
3   下载保留原画布和透明度的 PNG。可多选图片或导入 ZIP。检查缩略图并分配到对应的部件。
    丢弃底色和合成预览。至少提供身体、素面以及前发或后发。如有 map.png 可仅用分区加补画。
4   如果图层合并或遗漏，对 source.png 分别使用 prompts 中需要的单层说明。
    建议额外生成 map.png 区分手臂、耳朵和尾巴。还可补 closed.png 和 mouth.png。\n5   可选精修层为 pupils、whites、happy、ornament、fabric、lining。尽量同时提供虹膜和眼白，衣装分区与底稿也应成对。\n    fabric.png 和 map.png 是纯色分区，允许黑底。其余层仍需透明背景。
5   返回风笺，导入图层并点击绑定。指令行可把文件命名为下表的英文名。
所有 PNG 保持和 source.png 一致的长宽比、位置和留白。不要截屏、拼图或裁切。
风笺不会登录 Flow 或代为扣点。Flow 的可用功能和点数以你的账号界面为准。
"""


def kit(source):
    image, ratio, _ = canvas(rgba(source))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as z:
        z.writestr("source.png", png(image))
        z.writestr("extract.txt", FLOW_PROMPT)
        z.writestr(
            "说明.txt",
            "\ufeff"
            + KIT
            + "\n工作比例 "
            + ratio
            + "\n"
            + "\n".join(f"{k}.png    {v}" for k, v in NAMES.items()),
        )
        for name, txt in PROMPTS.items():
            z.writestr(f"prompts/{name}.txt", txt)
    return b.getvalue()


def inputs(blob, name=""):
    if not isinstance(blob, bytes) or not 0 < len(blob) <= MAX_IMPORT:
        raise NeedReview("请分批导入，每次最多 96 MB。")
    if blob.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(blob) > MAX_BYTES:
            raise NeedReview("单张 PNG 不能超过 30 MB。")
        yield name, blob
        return
    if not blob.startswith(b"PK"):
        raise NeedReview("请使用 Flow 下载的透明 PNG 或包含 PNG 的 ZIP。")
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            files = z.infolist()
            if len(files) > 80 or sum(f.file_size for f in files) > MAX_IMPORT:
                raise NeedReview("压缩包内容过多，请只选取 PNG。")
            accepted = 0
            for f in files:
                path = f.filename.replace("\\", "/")
                if (
                    path.startswith("/")
                    or ".." in path.split("/")
                    or ":" in path
                    or f.flag_bits & 1
                    or (f.external_attr >> 16) & 0o170000 == 0o120000
                ):
                    raise NeedReview("压缩包路径无效、已加密或包含链接。")
                if f.is_dir() or not path.lower().endswith(".png") or path.startswith("__MACOSX/"):
                    continue
                if Path(path).stem.lower() in (
                    "source",
                    "preview",
                    "composite",
                    "ground",
                    "background",
                ):
                    continue
                accepted += 1
                if (
                    accepted > MAX_FILES
                    or f.file_size > MAX_BYTES
                    or f.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                ):
                    raise NeedReview("压缩包只支持最多 16 张 PNG，每张不超过 30 MB。")
                with z.open(f) as fd:
                    data = fd.read(MAX_BYTES + 1)
                if len(data) != f.file_size or not data.startswith(b"\x89PNG\r\n\x1a\n"):
                    raise NeedReview("压缩包中有无效的 PNG。")
                yield path.rsplit("/", 1)[-1], data
            if not accepted:
                raise NeedReview("压缩包内没有可用的部件 PNG。")
    except (
        zipfile.BadZipFile,
        NotImplementedError,
        RuntimeError,
        OSError,
        EOFError,
        zlib.error,
    ) as exc:
        raise NeedReview("无法读取 ZIP，请直接多选 PNG。") from exc


def named(filename):
    stem = Path(filename).stem.lower()
    words = re.sub(r"[^a-z]+", " ", stem).split()
    direct = next((k for k in NAMES if k in words or NAMES[k] in stem), "")
    if direct:
        return direct
    for sub, role in (
        ("后发", "back"),
        ("身体", "body"),
        ("素面", "face"),
        ("前发", "fringe"),
        ("双眼", "eyes"),
        ("刘海", "fringe"),
        ("闭眼", "closed"),
        ("分区", "map"),
        ("口型", "mouth"),
    ):
        if sub in stem:
            return role
    return ""


def suggest(name, im, marks):
    fixed = named(name)
    if fixed:
        return fixed
    h, w = im.shape[:2]
    alpha = im[..., 3] > 96
    if alpha.mean() > 0.964:
        return ""
    try:
        # This is a thumbnail hint. Full-size palette registration runs
        # once, when the assigned map is accepted by the pipeline.
        step = max(1, int(max(h, w) / 400))
        palette_map(im[::step, ::step])
        return "map"
    except NeedReview:
        pass
    x, y, b, r = box(keep(alpha, max(3, int(h * w / 15500))))
    if not b * r or not marks:
        return ""
    d = marks["distance"]
    cx = marks["center"]
    ey = (marks["left"]["y"] + marks["right"]["y"]) * 0.5
    if r < 0.82 * d and b < 2.52 * d:
        if abs(y + r * 0.5 - ey) < 0.38 * d and b > d:
            return "closed" if r < 0.206 * d else "eyes"
        if abs(y + r * 0.5 - marks["mouth"]["y"]) < 0.25 * d and b < d:
            return "mouth"
    if (
        abs(x + b * 0.5 - cx) < 0.63 * d
        and 1.12 * d < b < 2.76 * d
        and abs(y + r - marks["jaw"]) < 0.37 * d
    ):
        return "face"
    if y > ey - 0.11 * d and y + r > marks["shoulder"]:
        return "body"
    if y < ey - 0.4 * d:
        inside = alpha[
            max(0, int(ey - 0.14 * d)) : int(ey + 0.21 * d),
            max(0, int(cx - 0.4 * d)) : int(cx + 0.4 * d),
        ]
        return "back" if inside.size and inside.mean() > 0.68 else "fringe"
    return ""


def checked_id(key):
    if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{64}", key):
        raise NeedReview("图层标识异常。")
    return key


def stage(manager, key, blob, name="", reset=False):
    folder = manager.path(key)
    lease = Lease(folder)
    try:
        j = manager.load(key, owned=True)
        if j.get("engine") not in (None, "flow") or j["generation"] or manager.busy(key):
            raise NeedReview("请在未完成的 Flow 制作单里导入。")
        rows = {} if reset else {i["id"]: i for i in j.get("flowFiles", [])}
        directory = folder / "flow"
        if directory.is_symlink():
            raise NeedReview("本地暂存目录异常。")
        directory.mkdir(exist_ok=True)
        if not reset:
            aligned, _, rect = canvas(rgba(folder / "portrait.png"))
            staged = {}
            for label, raw in inputs(blob, name):
                uid = hashlib.sha256(raw).hexdigest()
                if uid in rows:
                    continue
                if len(rows) >= MAX_FILES:
                    raise NeedReview("暂存已满。清空列表后重新选取需要的 PNG。")
                try:
                    img = rgba(raw, limit=None, optional=named(label) in DETAIL)
                    if (
                        abs(
                            math.log(
                                img.shape[1] * aligned.shape[0] / (img.shape[0] * aligned.shape[1])
                            )
                        )
                        > 0.07
                    ):
                        raise NeedReview("图层比例不符。请保留 source.png 的完整画布。")
                    cut = align_output(img, aligned.shape, rect)
                    hint = suggest(label, cut, j["landmarks"])
                except (
                    OSError,
                    SyntaxError,
                    Image.DecompressionBombError,
                    Image.DecompressionBombWarning,
                ):
                    raise NeedReview("无法读取这张 PNG，请重新导出。") from None
                thumb = Image.fromarray(cut)
                # Low-alpha noise can cover an entire returned canvas. Show
                # the actual eyes or lips without altering the stored PNG.
                x, y, tw, th = box(
                    keep(cut[..., 3] > 48, max(2, cut.shape[0] * cut.shape[1] // 156000))
                )
                if tw * th:
                    thumb = thumb.crop((x, y, x + tw, y + th))
                thumb.thumbnail((464, 464), Image.Resampling.LANCZOS)
                thumb.save(directory / (uid + "-thumb.png"))
                rows[uid] = {"id": uid, "role": hint, "width": img.shape[1], "height": img.shape[0]}
                staged[uid] = raw
            for uid, raw in staged.items():
                dest = directory / (uid + ".png")
                if dest.is_symlink():
                    raise NeedReview("本地图层路径异常。")
                dest.write_bytes(raw)
        else:
            for i in j.get("flowFiles", []):
                for suffix in (".png", "-thumb.png"):
                    (directory / (checked_id(i["id"]) + suffix)).unlink(missing_ok=True)
            j.pop("flow", None)
        j["flowFiles"] = list(rows.values())
        manager.save(j)
        return j
    finally:
        lease.close()


def select(j, choices=None):
    slots = {checked_id(row["id"]): row["role"] for row in j.get("flowFiles", [])}
    if choices is None:
        choices = {}
        for uid, name in slots.items():
            if not name:
                continue
            if name in choices:
                raise NeedReview("多个图层对应同一部件，请在工作室重新指定或使用英文文件名。")
            choices[name] = uid
    if not isinstance(choices, dict) or any(
        name not in PROMPTS or checked_id(uid) not in slots for name, uid in choices.items()
    ):
        raise NeedReview("图层分配无效，请重新选择。")
    if len(set(choices.values())) != len(choices):
        raise NeedReview("一张图层只能分给一个部件。")
    if "map" not in choices and not (
        {"body", "face"} <= choices.keys() and ("fringe" in choices or "back" in choices)
    ):
        raise NeedReview("至少需要身体、素面以及前发或后发。也可以直接提供符合色板的分区图。")
    return dict(choices)


def layer_map(src, extra, manual):
    """Recover a visible region map from registered alpha and colour evidence.

    The same position in multiple plates is common with underpainting. Preserve
    the nearest visible paint, with small priority for foreground ties.
    """
    alpha, matte_kind = matte(src)
    if matte_kind == "scene":
        raise NeedReview("复杂背景需要额外提供 map.png，或改用透明立绘。")
    visible = alpha >= 64
    lm = landmarks(src, alpha, None, extra, manual)
    if lm.certainty < 0.35:
        raise NeedReview("没有找到清晰双眼，请校准后继续。")
    labels = local_map(src, alpha, lm)
    best = np.full_like(alpha, 110, dtype="int16")
    union = np.zeros_like(alpha, dtype=bool)
    yy, xx = np.ogrid[: alpha.shape[0], : alpha.shape[1]]
    u = (xx - lm.center) / lm.distance
    v = (yy - lm.ey) / lm.distance
    for name, code in [
        ("back", BACK),
        ("body", BODY),
        ("face", FACE),
        ("fringe", FRONT),
        ("eyes", EYE),
    ]:
        if name not in extra:
            continue
        plate = extra[name]
        area = plate[..., 3] > 87
        if area.mean() > 0.952 or (visible & area).sum() / max(1, area.sum()) < 0.43:
            raise NeedReview(NAMES[name] + "与原画重叠太少或没有透明区域。请核对分配。")
        if name == "body" and (area & (yy >= lm.shoulder)).sum() < 0.16 * max(
            1, (visible & (yy >= lm.shoulder)).sum()
        ):
            raise NeedReview("身体图层没有覆盖足够衣料，请检查缩略图。")
        if name == "face":
            central = (abs(u) < 0.48) & (v > -0.22) & (v < 0.7)
            if (area & central).sum() < 0.62 * max(
                1, central.sum()
            ) or area.sum() > lm.distance**2 * 10:
                raise NeedReview("素面图层没有覆盖眼鼻区域，或带有多余的身体。")
            area &= (abs(u) < 1.58) & (yy <= lm.jaw + 0.082 * lm.distance)
        if name == "eyes":
            area &= (abs(u) < 1.06) & (abs(v) < 0.53)
            if not eye_from_layer(plate):
                raise NeedReview("双眼图层内没有识别到成对的眼睛。")
        score = np.abs(plate[..., :3].astype("int16") - src[..., :3]).sum(axis=2, dtype="int16") // 3
        union |= area
        take = visible & area & (score <= best + 4)
        labels[take] = code
        best[take] = score[take]
    if (union & visible).sum() < 0.52 * visible.sum():
        raise NeedReview("导入层与立绘重叠不足，请使用同一张 source.png 的全画布图层。")
    for e in (lm.left, lm.right):
        near = (((xx - e.x) / e.w) ** 2 + ((yy - e.y) / e.h) ** 2) < 0.24
        labels[near & visible] = EYE
    labels[~visible] = 0
    return np.dstack((PALETTE[labels], alpha))


def assemble(folder, j, src, aligned, rect, accept, emit):
    picked = select(j, j["flow"])
    directory = folder / "flow"

    def raw(role):
        p = directory / (checked_id(picked[role]) + ".png")
        if not p.is_file() or p.is_symlink() or p.stat().st_size > MAX_BYTES:
            raise NeedReview("暂存图层失效，请重新导入。")
        data = p.read_bytes()
        if hashlib.sha256(data).hexdigest() != picked[role]:
            raise NeedReview("暂存图层已改变，请重新导入。")
        return data

    j["tasks"] = {}
    emit("input", "核对 Flow 返回的画布与图层", 0.14)
    # An interrupted import may have a different slot assignment on resume.
    # Never let its unused plates silently leak into this build.
    for n in PROMPTS:
        if n not in picked:
            (folder / "plates" / (n + ".png")).unlink(missing_ok=True)
    if "map" in picked:
        accept("map", raw("map"))
    else:
        extra = {
            n: align_output(rgba(raw(n), limit=None), aligned.shape, rect)
            for n in ("body", "back", "face", "fringe", "eyes")
            if n in picked
        }
        mapped = layer_map(src, extra, j["manual"])
        del extra
        x, y, w, h = rect
        full = np.zeros_like(aligned)
        full[y : y + h, x : x + w] = mapped
        accept("map", png(full))
        del mapped, full
    j["flowMap"] = "provided" if "map" in picked else "inferred"
    for i, n in enumerate(picked):
        if n != "map":
            if (
                n != "fabric"
                and (rgba(raw(n), limit=None, optional=n in DETAIL)[..., 3] > 96).mean() > 0.964
            ):
                raise NeedReview(NAMES[n] + "没有透明背景，请换成透明 PNG。")
            accept(n, raw(n))
        j["tasks"][n] = {"state": "completed", "id": None, "cost": None}
        emit("input", "已对齐 " + NAMES[n], 0.21 + 0.35 * (i + 1) / len(picked))
