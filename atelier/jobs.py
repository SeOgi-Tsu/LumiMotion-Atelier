"""Recoverable local jobs. The browser, CLI and the Skill share this runner."""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2 as cv
import numpy as np

from . import google_nb3, registration
from .export import output, read, safe_title
from .layers import separate
from .locking import Lease
from .prompts import DETAIL, MULTI, NAMES, PROMPTS, TIERS
from .providers import (
    CloudError,
    Declined,
    Direct,
    Paused,
    Uncertain,
    limit,
    point,
    valid_id,
)
from .vision import (
    PALETTE,
    NeedReview,
    align_output,
    analyze,
    canvas,
    matte,
    rgba,
    save,
)
from .workbench import Bridge

ROOT = Path(__file__).resolve().parents[1]
WORKBENCH = ROOT.parent / "ersilia-workbench"
HAS_WB = (WORKBENCH / "studio.py").is_file() and (WORKBENCH / "engine.py").is_file()
LOCAL = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local" / "share")
DEFAULT_HOME = (
    ROOT.parent / "LumiMotion-Projects" if HAS_WB else LOCAL / "LumiMotionAtelier" / "projects"
)
ACTIVE = {"wait", "starting", "input", "cloud", "separate", "rig", "export", "verify"}
VISIBLE = {"local", "rh", "zzai", "workbench", "gemini", "flow"}
LIMITS = {
    "turn": (0.2, 1.15),
    "flow": (0, 1.42),
    "breath": (0, 1.35),
    "open": (0.45, 1.45),
    "gaze": (0.36, 1.34),
    "pace": (0.64, 1.32),
    "lag": (0.56, 1.42),
    "steady": (0.54, 1.69),
}


def atomic(path, data):
    path = Path(path)
    tmp = path.with_name("." + path.name + "." + uuid.uuid4().hex[:12] + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf8")
    os.replace(tmp, path)


def moment():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def settings(tune):
    if not isinstance(tune, dict):
        raise NeedReview("动作设置无效。")
    out = {}
    for k, (low, high) in LIMITS.items():
        v = tune.get(k, 1.0)
        if not isinstance(v, (int, float)) or not low <= v <= high:
            raise NeedReview("动作幅度超出范围。")
        out[k] = round(float(v), 3)
    return out


def state_for(data, code):
    return data["tasks"].setdefault(code, {"state": "waiting", "id": None, "cost": None})


def clean_keyed(a, plate=False):
    # ZZAI image editing does not accept a background field. The prompt requests
    # an explicit key colour when manufacturing a replacement lash or mouth.
    if np.mean(a[..., 3] < 60) > (0.018 if plate else 0.64):
        return a
    r, g, b = [q.astype("float32") for q in cv.split(a[:, :, :3])]
    chroma = g - np.maximum(r, b)
    m = np.clip((105 - chroma) / 94, 0, 1)
    if np.mean(m < 0.5) < (0.05 if plate else 0.65):
        raise NeedReview("表情部件没有透明区域，已保留可用素材。")
    a[..., 3] = np.uint8(m * 255)
    a[..., 1] = np.uint8(np.minimum(g, np.maximum(r, b) + 8))
    return a


class Manager:
    def __init__(self, home=None, bridge=None):
        location = home or os.environ.get("LUMIMOTION_HOME") or DEFAULT_HOME
        self.home = Path(location).expanduser().resolve()
        self.home.mkdir(exist_ok=True, parents=True)
        self.bridge = bridge or Bridge(WORKBENCH / "data")
        self.active = {}
        self.cancel = {}
        self.write = threading.RLock()
        self.slot = threading.BoundedSemaphore(1)
        self._client = Direct
        self._gemini = google_nb3.Gemini
        self.interval = 6.0

    def path(self, key):
        if (
            not isinstance(key, str)
            or len(key) != 32
            or any(x not in "0123456789abcdef" for x in key)
        ):
            raise NeedReview("项目号无效。")
        p = (self.home / key).resolve()
        if p.parent != self.home:
            raise NeedReview("项目目录错误。")
        return p

    def load(self, key, owned=False):
        with self.write:
            try:
                doc = read(self.path(key) / "project.json")
            except FileNotFoundError:
                raise NeedReview("项目不存在。") from None
        if doc.get("id") != key:
            raise NeedReview("项目文件不完整。")
        if (
            doc["status"] in ACTIVE
            and not self.busy(key)
            and (owned or not Lease.occupied(self.path(key)))
        ):
            doc.update(status="paused", message="程序上次结束时尚未完成，可继续原任务。")
        return doc

    def busy(self, key):
        t = self.active.get(key)
        return bool(t and t.is_alive())

    def save(self, doc):
        # Only first-party scalar fields are persisted. No auth, signed URL,
        # raw network response or absolute path is part of this state.
        with self.write:
            doc["updated"] = moment()
            atomic(self.path(doc["id"]) / "project.json", doc)

    def history(self):
        jobs = []
        for f in sorted(
            self.home.glob("*/project.json"), key=lambda k: k.stat().st_mtime, reverse=True
        )[:100]:
            try:
                j = self.load(f.parent.name)
                jobs.append(
                    {
                        k: j.get(k)
                        for k in (
                            "id",
                            "title",
                            "status",
                            "updated",
                            "engine",
                            "tier",
                            "phase",
                            "generation",
                        )
                    }
                )
            except (OSError, ValueError, KeyError):
                continue
        return jobs

    def create(self, source, name=""):
        try:
            a = rgba(source)
        except (OSError, SyntaxError):
            raise NeedReview("无法打开图片。请导入完整的 PNG、JPEG 或 WebP 静态立绘。") from None
        if min(a.shape[:2]) < 125:
            raise NeedReview("图像太小，请选择清晰立绘。")
        safe = safe_title(name or "新立绘")
        key = uuid.uuid4().hex
        directory = self.path(key)
        directory.mkdir(exist_ok=False)
        save(directory / "portrait.png", a)
        a0 = a.copy()
        alpha, kind = matte(a)
        a0[..., 3] = alpha
        h, w = alpha.shape
        if max(h, w) > 600:
            from PIL import Image

            thumb = Image.fromarray(a0)
            thumb.thumbnail((600, 600), Image.Resampling.LANCZOS)
            thumb.save(directory / "thumb.png")
        else:
            save(directory / "thumb.png", a0)
        try:
            _, _, marks, report = analyze(a)
        except NeedReview:
            marks = None
            report = {"warnings": ["本地未定位到双眼，可使用云端分区或手动校正。"]}
        record = dict(
            id=key,
            title=safe,
            width=w,
            height=h,
            matte=kind,
            created=moment(),
            status="ready",
            phase="ready",
            progress=0,
            message="立绘就绪",
            engine=None,
            tasks={},
            tier="fine",
            resolution="1K",
            generation=0,
            manual={},
            adjust=settings({}),
            landmarks=marks.as_json() if marks else None,
            warnings=report["warnings"],
            workbench=None,
            partial=False,
        )
        self.save(record)
        return record

    def launch(self, key, values, secret="", kind="start", blocking=False):
        lease = Lease(self.path(key))
        try:
            thread = self._start(key, values, secret, kind, lease)
        except BaseException:
            lease.close()
            raise
        if blocking:
            thread.join()
        return self.load(key)

    def _start(self, key, values, secret, kind, lease):
        if kind not in ("start", "resume", "rebuild", "salvage"):
            raise NeedReview("未知操作。")
        with self.write:
            job = self.load(key, owned=True)
            if self.busy(key):
                raise NeedReview("该项目正在制作。")
            if (
                kind == "resume"
                and job.get("operation") in ("rebuild", "salvage")
                and job["status"] not in ("done", "ready")
            ):
                kind = job["operation"]
            if job.get("authored"):
                if kind != "rebuild" or values.get("manual"):
                    raise NeedReview("专属工程已完成五官定位，可调整动作并在本地重绑。")
            if kind == "start":
                if job["engine"] is not None:
                    raise NeedReview("该立绘已经开始过。请使用继续任务，避免重复计费。")
                engine = values.get("engine", "local")
                if engine not in VISIBLE:
                    raise NeedReview("缺少服务选项。")
                tier = values.get("tier", "fine")
                if tier not in TIERS:
                    raise NeedReview("请检查制作规格。")
                res = values.get("resolution", "1K")
                if res not in ("1K", "2K"):
                    raise NeedReview("分辨率选项无效。")
                if engine == "rh" and HAS_WB:
                    raise NeedReview("本工作目录配置了 RH 工作台，请切换至本机工作台通道。")
                registration.validate(engine, values.get("registration"))
                job.update(engine=engine, tier=tier, resolution=res, cap=limit(engine, tier))
            elif kind == "resume":
                if job["engine"] is None or job["status"] in ("done", "ready"):
                    raise NeedReview("这个项目没有可恢复的任务。")
            elif kind == "rebuild" and not job.get("generation") and not job.get("authored"):
                raise NeedReview("请先完成一轮制作。")
            elif kind == "salvage" and job["status"] == "done":
                raise NeedReview("此项目已经完成，需要调整时请重新绑定。")
            elif kind == "salvage" and not (self.path(key) / "plates/map.png").is_file():
                raise NeedReview("目前还没有可用分区图。可以先用本地草稿。")
            if kind in ("start", "resume") and job["engine"] == "flow":
                from .flow import select

                job["flow"] = select(job, values.get("roles", job.get("flow")))
            if kind in ("start", "resume") and job["engine"] not in ("local", "flow"):
                if values.get("allow") != job["cap"]:
                    raise NeedReview("请确认本次最大付费任务数。")
                if job["engine"] in ("rh", "zzai"):
                    self._client(job["engine"], secret)
                elif job["engine"] == "gemini":
                    self._gemini(secret)
                elif not self.bridge.available():
                    raise CloudError("请先启动并配置本机 RH 工作台。")
            if kind == "salvage" and job.get("workbench"):
                self.bridge.pause(job["workbench"])
            job["title"] = safe_title(values.get("title") or job["title"])
            job["adjust"] = settings(values.get("adjust", job["adjust"]))
            if "manual" in values:
                points = values["manual"]
                if not isinstance(points, dict):
                    raise NeedReview("定位数据无效。")
                for name, xy in points.items():
                    if (
                        name not in ("left", "right", "mouth", "jaw")
                        or not isinstance(xy, list)
                        or len(xy) != 2
                        or not all(
                            type(v) in (int, float) and 0 <= v < dim
                            for v, dim in zip(xy, (job["width"], job["height"]))
                        )
                    ):
                        raise NeedReview("定位点超出画布。")
                job["manual"] = points
            if "_layer" in values:
                if kind != "rebuild" or job.get("authored"):
                    raise NeedReview("只有自动工程的本地重绑可替换图层。")
                from .retouch import stage

                stage(self.path(key), job, values["_layer"])
            if kind == "resume" and values.get("task"):
                if job["engine"] not in ("rh", "zzai"):
                    raise NeedReview("只有 RH 和 ZZAI 直连通道能用任务号接回。")
                item = next(
                    (
                        v
                        for v in job["tasks"].values()
                        if v.get("state") == "creating" and not v.get("id")
                    ),
                    None,
                )
                if item is None:
                    raise NeedReview("没有提交结果不明的任务。")
                item.update(id=valid_id(values["task"]), state="running")
            job.update(
                status="wait",
                phase="wait",
                message="等待本机制作",
                progress=0,
                operation=kind,
                run=uuid.uuid4().hex,
            )
            if kind == "salvage":
                job["partial"] = True
            self.save(job)
            stop = threading.Event()
            self.cancel[key] = stop

            def run():
                try:
                    self.worker(job, secret, kind, stop)
                finally:
                    lease.close()

            t = threading.Thread(target=run, daemon=True, name="atelier-" + key[:8])
            self.active[key] = t
            t.start()
        return t

    def pause(self, key):
        job = self.load(key)
        if job["status"] not in ACTIVE:
            return
        ev = self.cancel.get(key)
        if ev:
            ev.set()
        elif job.get("run"):
            atomic(self.path(key) / "pause.json", dict(run=job["run"]))
        if job.get("workbench"):
            self.bridge.pause(job["workbench"])

    def worker(self, j, secret, kind, stop):
        key = j["id"]
        folder = self.path(key)

        def cancelled():
            flag = folder / "pause.json"
            if flag.is_file() and read(flag).get("run") == j["run"]:
                stop.set()
            if stop.is_set():
                raise Paused("已暂停追加任务，已提交的云任务可能仍在计费。可继续原项目。")

        def emit(stage, note, fraction):
            j.update(phase=stage, status=stage, message=note, progress=round(float(fraction), 4))
            self.save(j)
            cancelled()

        try:
            with self.slot:
                cancelled()
                emit("input", "准备透明画稿与画布", 0.028)
                target = int(j["generation"]) + 1
                while (folder / f"v{target}").exists():
                    target += 1
                dest = folder / f"v{target}"
                if j.get("authored"):
                    from .calibrate import calibrate

                    report = calibrate(folder, j["title"], j["adjust"], dest, emit)
                else:
                    src = rgba(folder / "portrait.png")
                    aligned, ratio, rect = canvas(src)
                    source = folder / "upload.png"
                    if not source.is_file():
                        save(source, aligned)
                    plates = folder / "plates"
                    plates.mkdir(exist_ok=True)

                    def accept(name, data):
                        if name == "ground":
                            return
                        if name not in PROMPTS:
                            raise NeedReview("未知部件名。")
                        a = align_output(
                            rgba(data, limit=None, optional=name in DETAIL),
                            aligned.shape,
                            rect,
                            name in ("map", "fabric"),
                        )
                        if name == "map":
                            al, labels, lm, meta = analyze(src, {"map": a}, j["manual"], True)
                            j.update(
                                landmarks=lm.as_json(),
                                warnings=meta["warnings"],
                                agreement=meta["agreement"],
                            )
                            save(folder / "region.png", np.dstack((PALETTE[labels], al)))
                            if lm.certainty < 0.35 and not j["manual"]:
                                raise NeedReview(
                                    "没有定位到清晰双眼，已暂停余下请求。请手动校准后继续。"
                                )
                        elif (
                            name not in ("fabric", "map")
                            and name in ("mouth", "closed", *DETAIL)
                            and j["engine"] == "zzai"
                        ):
                            a = clean_keyed(a, name in DETAIL)
                        save(plates / (name + ".png"), a)

                    if kind in ("start", "resume") and j["engine"] != "local":
                        args = (j, source, ratio, plates, accept, emit, cancelled, stop)
                        if j["engine"] == "workbench":
                            self.from_workbench(*args)
                        elif j["engine"] == "gemini":
                            self.from_google(*args, self._gemini(secret))
                        elif j["engine"] == "flow":
                            from .flow import assemble

                            assemble(folder, j, src, aligned, rect, accept, emit)
                        else:
                            self.from_direct(*args, self._client(j["engine"], secret))
                    if j["engine"] == "local":
                        extra = {}
                    else:
                        extra = {
                            f.stem: rgba(f, limit=None, optional=f.stem in DETAIL)
                            for f in plates.glob("*.png")
                            if f.stem in PROMPTS
                        }
                        if "map" not in extra:
                            raise NeedReview("缺少分区图，不能把它标作云端模型。")
                    emit("separate", "重建遮挡区域，分离双眼、嘴唇与发束", 0.619)
                    stack = separate(src, extra, j["manual"], strict=bool(extra))
                    if j.get("corrections"):
                        from .retouch import apply

                        apply(folder, j, stack)
                    if j.get("flowMap") == "inferred":
                        stack.report["warnings"].append(
                            "Flow 图层已按透明度和原色估算分区。独立手指、耳朵与尾巴需额外的 map.png。"
                        )
                    j["warnings"] = stack.report["warnings"]
                    j["landmarks"] = stack.m.as_json()
                    report = output(stack, j["title"], key, j["adjust"], dest, emit)
                j.update(
                    status="done",
                    phase="done",
                    progress=1.0,
                    message="模型就绪",
                    generation=target,
                    report=report,
                )
                j.pop("run", None)
                j.pop("operation", None)
                self.save(j)
        except Paused as e:
            j.update(status="paused", message=str(e))
            self.save(j)
        except (Uncertain, CloudError, NeedReview) as e:
            j.update(
                status="uncertain" if isinstance(e, Uncertain) else "failed", message=str(e)[:220]
            )
            self.save(j)
        except Exception as e:
            # Deliberately keep even exception text out of logs and project data.
            j.update(
                status="failed",
                message="本次未完成。请检查图片与本机环境，现有素材已保留。错误类型 "
                + type(e).__name__,
            )
            self.save(j)
            if os.environ.get("ATELIER_DIAGNOSTICS") == "1":
                import traceback

                for frame in traceback.extract_tb(e.__traceback__):
                    print(Path(frame.filename).name, frame.lineno, frame.name, flush=True)
        finally:
            self.cancel.pop(key, None)

    def from_google(self, j, source, ratio, plates, accept, emit, check, stop, client):
        # A transport-level timeout must never turn into an automatic paid
        # retry. The step intent and the local reply are separate checkpoints.
        import hashlib

        path = source.parent / "gemini"
        names = google_nb3.STEPS[: j["cap"]]
        if len(names) != limit("gemini", j["tier"]):
            raise CloudError("Google 任务数与项目规格不符，已停止。")
        for n, name in enumerate(names):
            check()
            step = state_for(j, name)
            targets = google_nb3.targets(name)
            useful = [q for q in targets if q != "ground"]
            if step["state"] == "completed" and all(
                (plates / (k + ".png")).is_file() for k in useful
            ):
                continue
            label = google_nb3.LABELS[name]
            emit(
                "cloud",
                f"Google · {label} · 第 {n + 1}/{len(names)} 项",
                0.061 + 0.50 * n / len(names),
            )
            cache = path / name
            cache.mkdir(exist_ok=True, parents=True)
            stamp = cache / "receipt.json"
            if not stamp.exists():
                if step["state"] not in ("waiting", "rejected"):
                    raise Uncertain(
                        "Google 之前的请求没有完整回执。本项目禁止自动重发，请核对 Google 用量或用现有部件合成。"
                    )
                check()
                step.update(state="creating")
                self.save(j)
                try:
                    images, receipt = client.submit(
                        name, source.read_bytes(), ratio, j["resolution"]
                    )
                except Declined:
                    step.update(state="rejected")
                    self.save(j)
                    raise
                except Uncertain:
                    raise
                except CloudError:
                    step.update(state="invalid")
                    self.save(j)
                    raise
                except Exception:
                    raise Uncertain("没有收到完整 Google 图片，已保留进度且不会重发。") from None
                hashes = {}
                for k in targets:
                    data = images[k]
                    (cache / (k + ".png")).write_bytes(data)
                    hashes[k] = hashlib.sha256(data).hexdigest()
                atomic(stamp, {"blocks": hashes, "info": receipt})
            record = read(stamp)
            step.update(record["info"], state="received")
            self.save(j)
            for k in useful:
                check()
                file = cache / (k + ".png")
                if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != record[
                    "blocks"
                ].get(k):
                    raise CloudError("本机保存的 Google 图层不完整，已阻止再次扣费。")
                if k != "map":
                    im = rgba(file, limit=None, optional=k in DETAIL)
                    if k != "fabric" and np.mean(im[..., 3] < 64) < 0.018:
                        raise NeedReview("Google 返回的前景缺少透明通道，后续任务已停。")
                accept(k, file)
            step.update(state="completed")
            self.save(j)
            emit(
                "cloud",
                f"Google · 已完成 {n + 1}/{len(names)} 项",
                0.072 + 0.50 * (n + 1) / len(names),
            )

    def from_workbench(self, j, source, ratio, plates, accept, emit, check, stop):
        wb = self.bridge
        cap = j["cap"]
        expected = TIERS[j["tier"]]
        if not j["workbench"]:
            emit("cloud", "在本机工作台登记 NB3 项目", 0.042)
            j["workbench"] = wb.create(j, source, ratio)
            self.save(j)
        pid = j["workbench"]
        for mode, names in [("smoke", expected[:1]), ("full", expected)]:
            check()
            state = wb.detail(pid)
            case_list = state["project"]["cases"]
            if tuple(x["id"] for x in case_list) != tuple(expected):
                raise CloudError("工作台配置已改变，未发起新任务。")
            if any(x.get("state") == "uncertain" for x in state["jobs"]):
                raise Uncertain("提交结果待确认。请先在 RH 工作台接回原任务号。")
            if any(x.get("state") == "failed" for x in state["jobs"] if x["case_id"] in names):
                raise Declined("工作台有明确失败的任务。可使用已完成的部件，或在工作台处理失败项。")
            done = {x["case_id"] for x in state["jobs"] if x["state"] == "completed"}
            if not set(names) <= done and not state.get("engine", {}).get("enabled"):
                if mode == "full" and not state["summary"].get("smoke_verified"):
                    raise CloudError("首张分区未通过工作台验证，已停止追加请求。")
                emit(
                    "cloud",
                    "提交分区验证" if mode == "smoke" else "分区通过，工作台开始其余图层",
                    0.053 if mode == "smoke" else 0.1,
                )
                wb.start(pid, mode)
                if stop.is_set():
                    wb.pause(pid)
            started = time.monotonic()
            while True:
                check()
                state = wb.detail(pid)
                rows = state.get("jobs", [])
                statuses = [x for x in rows if x.get("case_id") in names]
                got = wb.outputs(state)
                if len(rows) > cap:
                    raise CloudError("任务数超过当前规格，停止追加。")
                for job in statuses:
                    name = job["case_id"]
                    tid = job.get("task_id")
                    fee = job.get("billing") or {}
                    charge = next(
                        (
                            point(q.get("chargedPoint"))
                            for q in fee.values()
                            if q.get("chargedPoint") is not None
                        ),
                        None,
                    )
                    state_for(j, name).update(
                        state=job["state"], id=valid_id(tid) if tid else None, cost=charge
                    )
                    if (
                        job["state"] == "completed"
                        and name in got
                        and not (plates / (name + ".png")).is_file()
                    ):
                        self.save(j)
                        accept(name, got[name])
                n = sum((plates / (name + ".png")).is_file() for name in expected)
                doing = [
                    NAMES[x["case_id"]]
                    for x in statuses
                    if x["state"] in ("running", "submitting", "downloading")
                ]
                heading = "、".join(doing[:2]) or (
                    "分区验证" if mode == "smoke" else "等待 NB3 返回"
                )
                emit("cloud", f"{heading} · 已完成 {n}/{cap}", 0.065 + 0.51 * n / cap)
                if any(x["state"] == "uncertain" for x in statuses):
                    raise Uncertain("工作台有提交结果不明的请求，未重发。请先在工作台核对。")
                if any(x["state"] == "failed" for x in statuses):
                    wb.pause(pid)
                    raise Declined("有部件生成失败，已暂停追加。可使用已下载的部件。")
                if all((plates / (k + ".png")).is_file() for k in names):
                    # Wait until the smoke gate has been committed before scheduling full.
                    if mode == "full" or state["summary"]["smoke_verified"]:
                        break
                if (
                    not state["engine"].get("enabled")
                    and not doing
                    and time.monotonic() - started > 24
                ):
                    raise Paused("本机工作台已暂停。请在原项目检查任务状态。")
                if time.monotonic() - started > 5400:
                    raise Paused("任务耗时较长。稍后可以用原任务号继续。")
                stop.wait(self.interval)

    def from_direct(self, j, source, ratio, plates, accept, emit, check, stop, client):
        from .providers import ZZ_PARTS

        names = TIERS[j["tier"]] if j["engine"] == "rh" else MULTI[: limit("zzai", j["tier"])]
        if len(names) != j["cap"]:
            raise CloudError("当前版本的任务计划有变化，请先检查项目。")
        token = None
        for idx, code in enumerate(names):
            check()
            unit = state_for(j, code)
            title = NAMES.get(code, "遮挡补全与图层拆分")
            targets = ZZ_PARTS[1:] if code == "decompose" else [code]
            if unit["state"] == "completed" and all(
                (plates / (k + ".png")).exists() for k in targets
            ):
                continue
            emit(
                "cloud", title + f" · 第 {idx + 1}/{len(names)} 项", 0.065 + 0.51 * idx / len(names)
            )
            if not unit.get("id"):
                if unit["state"] == "creating":
                    raise Uncertain("创建结果不明，已禁止重发。请先核对并填写原任务号。")
                if token is None:
                    client.check_slot()
                    token = client.upload(source.read_bytes())
                else:
                    client.check_slot()
                check()
                # Only this transition can incur a charge. Persist it first.
                unit["state"] = "creating"
                self.save(j)
                try:
                    tid = client.start(code, token, ratio, j["resolution"])
                except Declined:
                    unit["state"] = "rejected"
                    self.save(j)
                    raise
                except Exception:
                    raise Uncertain(
                        "未收到明确创建结果，未再次提交。请先到服务商确认任务号。"
                    ) from None
                unit.update(id=valid_id(tid), state="running")
                self.save(j)
            started = time.monotonic()
            errors = 0
            while True:
                check()
                if time.monotonic() - started > 3600:
                    raise Paused("任务仍在处理。可稍后按原任务号继续。")
                try:
                    result = client.poll(unit["id"], code)
                except Declined:
                    unit["state"] = "failed"
                    self.save(j)
                    raise
                except CloudError:
                    errors += 1
                    if errors >= 4:
                        raise
                    stop.wait(min(24, self.interval * errors))
                    continue
                if result is None:
                    stop.wait(self.interval)
                    continue
                files, cost = result
                unit.update(
                    state="downloading", cost=cost, currency=getattr(client, "currency", None)
                )
                self.save(j)
                for name, url in files.items():
                    if name == "ground":
                        continue
                    check()
                    if not (plates / (name + ".png")).is_file():
                        accept(name, client.download(url))
                if not all((plates / (name + ".png")).exists() for name in targets):
                    raise CloudError("服务返回的部件不足。已保留成功项。")
                unit.update(state="completed")
                self.save(j)
                break
