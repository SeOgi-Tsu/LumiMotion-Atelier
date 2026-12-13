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

from atelier import VERSION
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
            p.add_argument("image", type=Path)
            p.add_argument("--engine", choices=("local", "workbench", "rh", "zzai"), default="local")
            p.add_argument("--tier", choices=("base", "fine"), default="fine")
            p.add_argument("--resolution", choices=("1K", "2K"), default="1K")
        else:
            p.add_argument("id")
        if name in ("build", "resume"):
            p.add_argument("--allow", type=int, help="本项目同意提交的任务数上限")
        if name == "resume":
            p.add_argument("--task-id", help="只用于接回不确定的直连任务")
        p.add_argument("--out", type=Path)
        if name != "export":
            p.add_argument("--name")
            p.add_argument("--tune", type=Path, help="包含 manual 和 adjust 的 JSON")
    args = parser.parse_args()
    manager = Manager(args.home)
    if args.action in (None, "serve"):
        from atelier.server import serve as run

        return run(manager, getattr(args, "port", 8768), not getattr(args, "no_open", False))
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
        vals.update(engine=service, tier=args.tier, resolution=args.resolution)
        cap = limit(service, args.tier)
        doc = None
    else:
        doc = manager.load(args.id)
        service = doc.get("engine")
        cap = doc.get("cap", 0)
    local_retry = doc and doc.get("operation") in ("rebuild", "salvage")
    if args.action in ("build", "resume") and service != "local" and not local_retry:
        if not cap or args.allow != cap:
            raise NeedReview(
                f"云端任务会上传立绘并计费。若已决定使用这个规格，请指定 --allow {cap}。"
            )
        vals["allow"] = cap
        if service in ("zzai", "rh"):
            env = "ZZAI_API_KEY" if service == "zzai" else "RH_API_KEY"
            secret = os.getenv(env, "")
            if not secret and sys.stdin.isatty():
                secret = getpass.getpass("API Key（不会保存） ")
            if not secret:
                raise NeedReview(f"请通过本机环境变量 {env} 配置密钥。")
    if args.action == "build":
        doc = manager.create(args.image, args.name or args.image.stem)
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
