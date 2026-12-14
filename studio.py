"""LumiMotion Atelier. CLI entry point and private local web app."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
sys.dont_write_bytecode = True

from atelier import VERSION, registration
from atelier.jobs import HAS_WB, ROOT, Manager, read
from atelier.providers import CloudError, limit
from atelier.vision import NeedReview, analyze, rgba


def result(report):
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), flush=True)


def move_result(manager, doc, folder):
    src = manager.path(doc["id"]) / ("v" + str(doc["generation"]))
    report = doc["report"]
    stem = report["folder"]
    if folder:
        if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
            raise NeedReview("目标目录不为空，请换一个新目录。项目已经保存在本地记录中。")
        folder.mkdir(parents=True, exist_ok=True)
        names = {
            "mic.zip": stem + "_VTS_mic.zip",
            "camera.zip": stem + "_VTS_camera.zip",
            "art.psd": stem + ".psd",
            "map.png": "map.png",
            "parts.zip": "parts.zip",
            "report.json": "report.json",
        }
        for f, dest in names.items():
            shutil.copyfile(src / f, folder / dest)
        shutil.copytree(src / "model", folder / stem)
        return folder.resolve()
    return src.resolve()


def main():
    parser = argparse.ArgumentParser(description="风笺 · 立绘制模工作室")
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--home", type=Path, help="项目数据目录，默认在源码外面")
    cmd = parser.add_subparsers(dest="action")
    serve = cmd.add_parser("serve")
    serve.add_argument("--port", type=int, default=8768)
    serve.add_argument("--no-open", action="store_true")
    serve.add_argument("--project", help="要打开的本机项目 ID")
    serve.add_argument(
        "--view", choices=("editor", "start", "face", "live", "intro", "reel"), default="editor"
    )
    signup = cmd.add_parser("signup", help="查看 RH 或 ZZAI 新用户指定推广链接，不访问平台")
    signup.add_argument("platform", choices=tuple(registration.PROGRAMS))
    kit = cmd.add_parser("flow-kit", help="导出 Google Flow 工作图和分层说明")
    kit.add_argument("image", type=Path)
    kit.add_argument("--out", type=Path, required=True, help="目标 ZIP 路径")
    face = cmd.add_parser(
        "face-kit", help="检查面捕组件，明确选择 --install 或 --from-dir 才会安装"
    )
    group = face.add_mutually_exclusive_group()
    group.add_argument("--install", action="store_true")
    group.add_argument("--from-dir", type=Path)
    cmd.add_parser("doctor")
    cmd.add_parser("list")
    copy = cmd.add_parser("install", help="明确安装到 Windows Steam VTS 的新模型文件夹")
    copy.add_argument("id")
    copy.add_argument("--profile", required=True, choices=("mic", "camera"))
    cmd.add_parser("show").add_argument("id")
    cmd.add_parser("inspect").add_argument("image", type=Path)
    for name in ("build", "rebuild", "resume", "salvage", "export"):
        p = cmd.add_parser(name)
        if name == "build":
            p.add_argument(
                "--registration",
                metavar="existing|CODE",
                help="已有账号用 existing。RH、ZZAI 新用户通过 signup 显示的链接注册后填写对应邀请码。",
            )
            p.add_argument("image", type=Path)
            p.add_argument(
                "--engine",
                choices=("local", "workbench", "rh", "zzai", "gemini", "flow"),
                default="local",
            )
            p.add_argument("--tier", choices=("base", "fine", "pro"), default="fine")
            p.add_argument("--resolution", choices=("1K", "2K"), default="1K")
        else:
            p.add_argument("id")
        if name in ("build", "resume"):
            p.add_argument("--layers", type=Path, help="仅 Flow，含全画布 PNG 的文件夹或 ZIP")
            p.add_argument("--allow", type=int, help="本项目同意提交的任务数上限")
        if name == "rebuild":
            edit = p.add_mutually_exclusive_group()
            edit.add_argument(
                "--replace-layer",
                nargs=2,
                metavar=("ID", "PNG"),
                help="只替换指定自动部件，保持原尺寸和位置",
            )
            edit.add_argument("--restore-layer", metavar="ID", help="恢复原始部件")
        if name == "resume":
            p.add_argument("--task-id", help="只用于接回不确定的直连任务")
        p.add_argument("--out", type=Path)
        if name != "export":
            p.add_argument("--name")
            p.add_argument("--tune", type=Path, help="包含 manual 和 adjust 的 JSON")
    args = parser.parse_args()
    if args.action == "signup":
        return result(dict(**registration.program(args.platform), note=registration.NOTICE))
    manager = Manager(args.home)
    if args.action in (None, "serve"):
        from atelier.server import serve as run

        return run(
            manager,
            getattr(args, "port", 8768),
            not getattr(args, "no_open", False),
            getattr(args, "project", None),
            getattr(args, "view", "editor"),
        )
    if args.action == "face-kit":
        from atelier import facekit

        if args.install or args.from_dir is not None:
            return result(facekit.prepare(manager.home, args.from_dir))
        return result(facekit.inspect(manager.home))
    if args.action == "doctor":
        import cv2
        import numpy
        import PIL

        return result(
            dict(
                version=VERSION,
                python=sys.version.split()[0],
                numpy=numpy.__version__,
                pillow=PIL.__version__,
                opencv=cv2.__version__,
                managed=HAS_WB,
                workbench=HAS_WB and manager.bridge.available(),
                home=str(manager.home),
                example=(ROOT / "example/project.json").is_file(),
            )
        )
    if args.action == "list":
        return result(manager.history())
    if args.action == "show":
        return result(manager.load(args.id))
    if args.action == "install":
        from atelier.install import install

        j = manager.load(args.id)
        if not j["generation"]:
            raise NeedReview("项目还没有可安装的版本。")
        path = install(manager.path(args.id) / ("v" + str(j["generation"])), args.profile)
        return result(dict(installed=str(path), profile=args.profile))
    if args.action == "flow-kit":
        from atelier.flow import kit

        if args.out.suffix.lower() != ".zip" or args.out.exists():
            raise NeedReview("请选择新的 .zip 输出路径。")
        data = kit(args.image)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("xb") as f:
            f.write(data)
        return result(dict(zip=str(args.out.resolve())))
    if args.action == "inspect":
        a = rgba(args.image)
        _, _, marks, meta = analyze(a)
        return result(
            dict(width=a.shape[1], height=a.shape[0], landmarks=marks.as_json(), checks=meta)
        )
    if args.out and args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        raise NeedReview("请使用空输出目录。")
    vals = {}
    secret = ""
    if args.action != "export":
        if args.tune:
            cfg = read(args.tune)
            vals = {k: cfg[k] for k in ("manual", "adjust") if k in cfg}
        if args.name:
            vals["title"] = args.name
    if args.action == "build":
        service = "workbench" if args.engine == "rh" and HAS_WB else args.engine
        registration.validate(service, args.registration)
        if args.registration:
            vals["registration"] = args.registration
        vals.update(engine=service, tier=args.tier, resolution=args.resolution)
        cap = limit(service, args.tier)
        doc = None
    else:
        doc = manager.load(args.id)
        service = doc.get("engine")
        cap = doc.get("cap", 0)
    if args.action == "rebuild" and (args.replace_layer or args.restore_layer):
        if args.replace_layer:
            from atelier.vision import MAX_BYTES

            ident, file = args.replace_layer
            path = Path(file)
            if not path.is_file() or path.stat().st_size > MAX_BYTES:
                raise NeedReview("请指定有效的 PNG 部件路径。")
            data = path.read_bytes()
        else:
            ident, data = args.restore_layer, None
        vals["_layer"] = (doc["generation"], ident, data)
    local_retry = doc and doc.get("operation") in ("rebuild", "salvage")
    if args.action in ("build", "resume") and service not in ("local", "flow") and not local_retry:
        if not cap or args.allow != cap:
            raise NeedReview(
                f"云端任务会上传立绘并计费。若已决定使用这个规格，请指定 --allow {cap}。"
            )
        vals["allow"] = cap
        if service in ("zzai", "rh", "gemini"):
            env = {"zzai": "ZZAI_API_KEY", "rh": "RH_API_KEY", "gemini": "GEMINI_API_KEY"}[service]
            secret = os.getenv(env, "")
            if not secret and sys.stdin.isatty():
                secret = getpass.getpass("API Key（不会保存） ")
            if not secret:
                raise NeedReview(f"请通过本机环境变量 {env} 配置密钥。")
    layers = getattr(args, "layers", None)
    if layers and service != "flow":
        raise NeedReview("--layers 仅适用于 Flow 导入。")
    if args.action == "build":
        if service == "flow" and not layers:
            raise NeedReview("请用 --layers 提供 Flow 的 PNG 文件夹或 ZIP。")
        doc = manager.create(args.image, args.name or args.image.stem)
    if layers:
        from atelier import flow

        files = sorted(layers.glob("*.png")) if layers.is_dir() else [layers]
        files = [
            f
            for f in files
            if f.stem.lower() not in ("source", "preview", "ground", "composite", "background")
            or f.suffix.lower() == ".zip"
        ]
        if (
            not files
            or len(files) > flow.MAX_FILES
            or any(
                not f.is_file() or f.is_symlink() or f.stat().st_size > flow.MAX_IMPORT
                for f in files
            )
        ):
            raise NeedReview("请提供全画布 PNG 文件夹或 ZIP，最多 16 张。")
        if args.action == "resume":
            flow.stage(manager, doc["id"], b"", reset=True)
        for f in files:
            doc = flow.stage(manager, doc["id"], f.read_bytes(), f.name)
        vals["roles"] = flow.select(doc)
    if args.action == "resume" and args.task_id:
        vals["task"] = args.task_id
    if args.action != "export":
        print("Project " + doc["id"], file=sys.stderr, flush=True)
        doc = manager.launch(
            doc["id"],
            vals,
            secret,
            kind="start" if args.action == "build" else args.action,
            blocking=True,
        )
        if doc["status"] != "done":
            result(
                dict(id=doc["id"], status=doc["status"], message=doc["message"], tasks=doc["tasks"])
            )
            return 2
    if not doc.get("generation"):
        raise NeedReview("项目还没有成功导出的版本。")
    dest = move_result(manager, doc, args.out)
    result(dict(id=doc["id"], status=doc["status"], directory=str(dest), report=doc["report"]))


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except (ValueError, CloudError, FileNotFoundError, PermissionError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
    except KeyboardInterrupt:
        print("任务已中断。请用 show 查看已保存状态，创建结果不明时请先核对平台。", file=sys.stderr)
        sys.exit(130)
