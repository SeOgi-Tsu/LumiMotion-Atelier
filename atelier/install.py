"""Optional local Steam installation. No downloads, model replacement or host launch."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from .export import read, verify_zip
from .vision import NeedReview


def detect():
    """Resolve only VTube Studio's known Windows Steam directory."""
    if sys.platform != "win32":
        return None
    import winreg

    roots = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            roots.append(Path(winreg.QueryValueEx(key, "SteamPath")[0]))
    except OSError:
        pass
    for key in ("ProgramFiles(x86)", "ProgramFiles"):
        if key in os.environ:
            roots.append(Path(os.environ[key]) / "Steam")
    for base in list(dict.fromkeys(roots)):
        if not base.is_absolute() or base.drive.startswith("\\"):
            continue
        try:
            vdf = base / "steamapps/libraryfolders.vdf"
            if not vdf.is_file() or vdf.stat().st_size > 1_000_000:
                continue
            for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text("utf-8", errors="replace")):
                roots.append(Path(p.replace(chr(92) * 2, chr(92))))
        except OSError:
            continue
    for lib in dict.fromkeys(roots):
        if not lib.is_absolute() or lib.drive.startswith("\\"):
            continue
        install = lib / "steamapps/common/VTube Studio"
        home = install / "VTube Studio_Data/StreamingAssets/Live2DModels"
        if (install / "VTube Studio.exe").is_file() and home.is_dir():
            return home.resolve()
    return None


def unpack(model_root, source, profile):
    """Validate a locally produced bundle and install into a new direct child."""
    if profile not in ("camera", "mic"):
        raise NeedReview("请选择摄像头版或麦克风版。")
    if not model_root:
        raise NeedReview("未找到 VTube Studio 模型目录，请下载 ZIP 手动安装。")
    root = Path(model_root).resolve()
    if not root.is_dir() or root.name != "Live2DModels":
        raise NeedReview("VTS 模型目录不可用。")
    report = read(source / "report.json")
    stem = report["folder"]
    if not re.fullmatch("LM_[A-Za-z0-9_-]{1,22}_[a-f0-9]{8}", stem):
        raise NeedReview("模型目录名称不合规。")
    dest = root / stem
    if os.path.lexists(dest):
        raise NeedReview("这个模型已存在。为保护原有设置，请下载 ZIP 并自行备份、切换版本。")
    name = profile + ".zip"
    file = source / name
    if file.stat().st_size > 268435456:
        raise NeedReview("模型文件过大。")
    contents = file.read_bytes()
    digest = hashlib.sha256(contents).hexdigest()
    if digest != report["generatedFiles"][name]["sha256"]:
        raise NeedReview("压缩包已改变。建议在本机重新绑定。")

    def valid(member):
        key = re.escape(stem)
        return re.fullmatch(
            key
            + "/"
            + key
            + r"(?:\.(?:model3\.json|moc3|vtube\.json|physics3\.json|cdi3\.json)|_[a-zA-Z]+\.(?:exp3|motion3)\.json|_icon\.png|\.(?:1024|2048|4096)/texture_[0-9]{2}\.png)",
            member,
        )

    with zipfile.ZipFile(io.BytesIO(contents)) as z:
        entries = z.infolist()
        if (
            len(entries) > 128
            or sum(e.file_size for e in entries) > 536870912
            or len({e.filename.casefold() for e in entries}) != len(entries)
            or not all(valid(e.filename) for e in entries)
        ):
            raise NeedReview("压缩包结构异常，已取消安装。")
        params = json.loads(z.read(stem + "/" + stem + ".cdi3.json"))["Parameters"]
        verify_zip(io.BytesIO(contents), stem, [p["Id"] for p in params])
        # Only our private staging folder may be cleaned up on error. The
        # existing user's models are never modified, renamed or removed.
        with tempfile.TemporaryDirectory(dir=root, prefix=".atelier-") as tmp:
            stage = Path(tmp) / stem
            for entry in entries:
                out = Path(tmp) / entry.filename
                if not out.resolve().is_relative_to(stage.resolve()):
                    raise NeedReview("包内路径异常。")
                out.parent.mkdir(exist_ok=True, parents=True)
                with out.open("xb") as f:
                    f.write(z.read(entry))
            if os.path.lexists(dest):
                raise NeedReview("同名模型已存在。没有覆盖。")
            try:
                stage.rename(dest)
            except FileExistsError:
                raise NeedReview("同名模型已存在。没有覆盖。") from None
    return dest


def install(source, profile):
    try:
        return unpack(detect(), source, profile)
    except PermissionError:
        raise NeedReview("模型目录不可写，请下载 ZIP 后手动安装。") from None
    except (OSError, zipfile.BadZipFile):
        raise NeedReview("安装未完成，请检查磁盘空间或改用压缩包。") from None
