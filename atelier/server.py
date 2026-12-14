"""Loopback-only local editing server. The job workspace is never served as a tree."""

import hashlib
import hmac
import json
import re
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

from . import VERSION, facekit, registration
from .export import read
from .install import detect, install
from .jobs import HAS_WB, ROOT
from .providers import CloudError
from .vision import MAX_BYTES, NeedReview

WEB = ROOT / "ui"
SAMPLE = ROOT / "example"
BASE = "127.0.0.1"
DOWNLOADS = {
    "mic.zip": "_VTS_mic.zip",
    "camera.zip": "_VTS_face.zip",
    "parts.zip": "_layers.zip",
    "art.psd": "_layers.psd",
    "report.json": "_checks.json",
    "map.png": "_map.png",
}
PUBLIC = {"portrait.png", "thumb.png", "region.png"}
MIME = {
    ".mjs": "text/javascript; charset=utf-8",
    ".wasm": "application/wasm",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".webp": "image/webp",
    ".mp3": "audio/mpeg",
    ".woff2": "font/woff2",
    ".zip": "application/zip",
    ".psd": "image/vnd.adobe.photoshop",
    ".json": "application/json",
    ".html": "text/html; charset=utf-8",
    ".ico": "image/x-icon",
}


def app_hash(home):
    return hashlib.sha256((str(ROOT) + str(home) + VERSION).encode("utf8")).hexdigest()[:16]


class Service(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 32

    def __init__(self, manager, port=0):
        self.manager = manager
        self.token = secrets.token_urlsafe(32)
        self.instance = app_hash(manager.home)
        super().__init__((BASE, port), Handler)
        self.origin = "http://" + BASE + ":" + str(self.server_port)
        self.samples = (
            read(SAMPLE / "project.json") if (SAMPLE / "project.json").is_file() else None
        )


class Handler(BaseHTTPRequestHandler):
    server_version = "LumiMotion"
    sys_version = ""

    def log_message(self, *a):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(50)

    def reply(self, status, data=b"", mime="application/json; charset=utf-8", headers=None):
        # Some Windows TCP stacks reset a socket closed with unread POST data.
        # Discard only a small, bounded control body on an early refusal so
        # clients receive the actual error. Never parse it or start a job.
        if status >= 400 and self.command == "POST" and not getattr(self, "received", False):
            length = self.headers.get("Content-Length", "")
            if (
                not self.headers.get("Transfer-Encoding")
                and re.fullmatch(r"[0-9]{1,6}", length)
                and int(length) <= 100000
            ):
                self.connection.settimeout(1.5)
                try:
                    self.rfile.read(int(length))
                except (OSError, TimeoutError):
                    pass
        if isinstance(data, (dict, list)):
            data = json.dumps(
                data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode("utf8")
        elif isinstance(data, str):
            data = data.encode("utf8")
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        stage = getattr(self, "face_stage", False)
        devices = "camera=(self), microphone=(self)" if stage else "camera=(), microphone=()"
        self.send_header("Permissions-Policy", devices + ", geolocation=()")
        policy = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; connect-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'none'"
        if stage or getattr(self, "face_worker", False):
            policy = policy.replace("script-src 'self'", "script-src 'self' 'wasm-unsafe-eval'")
            policy += "; worker-src 'self'"
        self.send_header("Content-Security-Policy", policy)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        try:
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            # A tab can close mid-download, including during an error reply.
            # Retrying the response on this socket only yields another error.
            self.close_connection = True

    def file(self, f, root, filename=None, gzip=False):
        f = f.resolve()
        if not f.is_relative_to(root.resolve()) or not f.is_file():
            return self.reply(404, {"error": "找不到资源。"})
        h = {}
        if filename:
            if not re.fullmatch("[A-Za-z0-9_.-]{1,100}", filename):
                raise NeedReview("文件名无效。")
            h["Content-Disposition"] = 'attachment; filename="' + filename + '"'
        if gzip:
            h["Content-Encoding"] = "gzip"
        mime = (
            "application/json" if gzip else MIME.get(f.suffix.lower(), "application/octet-stream")
        )
        return self.reply(200, f.read_bytes(), mime, h)

    def content(self, maximum):
        if self.headers.get("Transfer-Encoding"):
            raise NeedReview("不支持流式请求。")
        n = int(self.headers.get("Content-Length", "-1"))
        if n < 0 or n > maximum:
            raise NeedReview("文件超过限制。")
        self.received = True
        data = self.rfile.read(n)
        if len(data) != n:
            raise NeedReview("没有收到完整文件。")
        return data

    def body(self):
        data = json.loads(self.content(100000))
        if not isinstance(data, dict):
            raise NeedReview("输入不是有效的配置。")
        return data

    def route(self):
        host = self.headers.get("Host", "")
        if host != self.server.origin[7:]:
            return self.reply(403, {"error": "仅支持本机访问。"})
        u = urlsplit(self.path)
        if u.scheme or u.netloc:
            return self.reply(400, {"error": "无效地址。"})
        path = unquote(u.path)
        parts = path.split("/")[1:]
        if any("\\" in p or ".." in p or ":" in p or "\x00" in p for p in parts):
            return self.reply(404, {"error": "无效路径。"})
        get = self.command in ("GET", "HEAD")
        m = self.server.manager
        self.face_stage = get and path == "/perform"
        self.face_worker = get and path == "/ui/face-worker.js"
        if get and (path == "/" or self.face_stage):
            page = "perform.html" if self.face_stage else "index.html"
            html = (WEB / page).read_text("utf8").replace("%%SESSION%%", self.server.token)
            return self.reply(200, html, MIME[".html"])
        if get and path == "/health":
            return self.reply(
                200, dict(app="lumimotion-atelier", instance=self.server.instance, version=VERSION)
            )
        if get and len(parts) == 2 and parts[0] == "face-runtime":
            data = facekit.valid_file(facekit.directory(m.home), parts[1])
            if data is None:
                return self.reply(404, {"error": "面捕组件不可用。"})
            suffix = "." + parts[1].rsplit(".", 1)[-1]
            return self.reply(200, data, MIME.get(suffix, "application/octet-stream"))
        if get and parts[0] == "ui":
            return self.file(WEB.joinpath(*parts[1:]), WEB)
        if not hmac.compare_digest(self.headers.get("X-Lumi-Session", ""), self.server.token):
            return self.reply(403, {"error": "页面需要重新加载。"})
        if not get and self.headers.get("Origin") != self.server.origin:
            return self.reply(403, {"error": "来源校验失败。"})
        if path == "/api/face-kit":
            if get:
                return self.reply(200, facekit.inspect(m.home))
            if self.body() != {"install": facekit.BUNDLE}:
                raise NeedReview("请在面捕台选择准备组件。")
            return self.reply(200, facekit.prepare(m.home))
        if get and path == "/api/install-target":
            return self.reply(200, dict(available=detect() is not None))
        if get and path == "/api/state":
            ready = HAS_WB and m.bridge.available()
            return self.reply(
                200,
                dict(
                    version=VERSION,
                    projects=m.history(),
                    workbench=ready,
                    managed=HAS_WB,
                    example=bool(self.server.samples),
                    registration=registration.PROGRAMS,
                    limits={
                        "rh": [4, 8, 14],
                        "zzai": [2, 4, 10],
                        "gemini": [2, 4, 10],
                        "flow": [0, 0, 0],
                    },
                ),
            )
        if not get and path == "/api/import":
            return self.reply(
                201,
                m.create(
                    self.content(MAX_BYTES), unquote(self.headers.get("X-File-Title", "新立绘"))
                ),
            )
        if not get and path == "/api/exit":
            self.body()
            if any(t.is_alive() for t in m.active.values()):
                raise NeedReview("还有任务在执行。请先暂停或等候导出。")
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return self.reply(200, {"ok": True})
        if len(parts) >= 3 and parts[:2] == ["api", "job"]:
            key = parts[2]
            if (
                key != "example"
                and len(parts) == 6
                and re.fullmatch(r"v[1-9][0-9]{0,4}", parts[3])
                and parts[4] in ("layer", "restore")
            ):
                from .retouch import locate

                number, ident = int(parts[3][1:]), parts[5]
                folder = m.path(key)
                if get:
                    if parts[4] != "layer":
                        raise NeedReview("图层操作无效。")
                    _, path = locate(folder, m.load(key), number, ident)
                    return self.file(path, folder, ident + ".png")
                if parts[4] == "restore":
                    if self.body().get("restore") is not True:
                        raise NeedReview("请选择需还原的部件。")
                    raw = None
                else:
                    raw = self.content(MAX_BYTES)
                return self.reply(
                    202, m.launch(key, {"_layer": (number, ident, raw)}, kind="rebuild")
                )
            if key != "example" and parts[3:4] == ["flow"]:
                from . import flow

                folder = m.path(key)
                if get and parts[4:] == ["kit"]:
                    m.load(key)
                    return self.reply(
                        200,
                        flow.kit(folder / "portrait.png"),
                        "application/zip",
                        {"Content-Disposition": 'attachment; filename="Flow-Handoff.zip"'},
                    )
                if get and len(parts) == 5 and re.fullmatch(r"[0-9a-f]{64}", parts[4]):
                    rows = m.load(key).get("flowFiles", [])
                    if any(x["id"] == parts[4] for x in rows):
                        return self.file(folder / "flow" / (parts[4] + "-thumb.png"), folder)
                if not get and parts[4:] == ["upload"]:
                    raw = self.content(flow.MAX_IMPORT)
                    name = unquote(self.headers.get("X-File-Title", ""))[:200]
                    return self.reply(201, flow.stage(m, key, raw, name))
                if not get and parts[4:] == ["reset"]:
                    self.body()
                    return self.reply(200, flow.stage(m, key, b"", reset=True))
                return self.reply(404, dict(error="未找到图层。"))
            if not get and parts[3:] == ["install"]:
                data = self.body()
                j = self.server.samples if key == "example" else m.load(key)
                n = data.get("generation")
                if (
                    not j
                    or data.get("confirm") != "install"
                    or type(n) is not int
                    or not 0 < n <= j["generation"]
                ):
                    raise NeedReview("需要明确选择已生成的模型和版本。")
                root = SAMPLE if key == "example" else m.path(key)
                source = (root / f"v{n}").resolve()
                if source.parent != root.resolve():
                    raise NeedReview("项目路径错误。")
                result = install(source, data.get("profile"))
                return self.reply(201, dict(installed=result.name))
            if not get:
                if len(parts) != 4 or key == "example":
                    raise NeedReview("示例工程为只读，请用自己的立绘试制。")
                data = self.body()
                if parts[3] == "pause":
                    m.pause(key)
                    return self.reply(200, m.load(key))
                secret = data.pop("secret", "")
                return self.reply(202, m.launch(key, data, secret, parts[3]))
            j = self.server.samples if key == "example" else m.load(key)
            if not j:
                return self.reply(404, {"error": "没有示例。"})
            if len(parts) == 3:
                return self.reply(200, j)
            root = SAMPLE if key == "example" else m.path(key)
            if len(parts) == 4 and parts[3] in PUBLIC:
                return self.file(root / parts[3], root)
            if len(parts) == 5 and parts[3] == "plate" and re.fullmatch(r"[a-z]+\.png", parts[4]):
                return self.file(root.joinpath("plates", parts[4]), root)
            if (
                len(parts) >= 5
                and re.fullmatch(r"v[1-9][0-9]{0,4}", parts[3])
                and int(parts[3][1:]) <= int(j["generation"])
            ):
                dst = root / parts[3]
                if len(parts) == 5 and parts[4] in DOWNLOADS:
                    title = read(dst / "report.json")["folder"]
                    return self.file(dst / parts[4], root, title + DOWNLOADS[parts[4]])
                if parts[4:] == ["scene"]:
                    return self.file(dst / "preview.json.gz", root, gzip=True)
                if (
                    len(parts) == 7
                    and parts[4] == "texture"
                    and re.fullmatch(r"[a-zA-Z0-9_-]+\.[0-9]+", parts[5])
                    and re.fullmatch(r"texture_[0-9]+\.png", parts[6])
                ):
                    return self.file(dst / "model" / parts[5] / parts[6], root)
        return self.reply(404, dict(error="入口不存在。"))

    def handle_one(self):
        try:
            self.route()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            self.close_connection = True
        except (NeedReview, CloudError) as e:
            self.reply(422, dict(error=str(e)[:200]))
        except (TypeError, KeyError, ValueError, UnicodeError, AttributeError):
            self.reply(400, dict(error="请求内容无效，请检查文件或选项。"))
        except Exception:
            self.reply(500, dict(error="读取或写入失败，请检查本机磁盘空间和图片格式。"))

    do_GET = do_POST = do_HEAD = handle_one


def studio_path(project=None, view="editor"):
    if view == "start":
        return "/#start"
    if project is None and view == "editor":
        return ""
    if view not in ("editor", "face", "live", "intro", "reel") or not re.fullmatch(
        r"(?:[a-f0-9]{32}|example)", project or ""
    ):
        raise NeedReview("请使用 list 中的本机项目 ID。")
    if view == "face":
        return "/perform#" + project
    return "/#" + project + ("" if view == "editor" else "/" + view)


def serve(manager, port=8768, launch=True, project=None, view="editor"):
    suffix = studio_path(project, view)
    try:
        server = Service(manager, port)
    except OSError:
        url = f"http://{BASE}:{port}"
        try:
            with urlopen(url + "/health", timeout=2) as r:
                info = json.load(r)
            if info.get("instance") == app_hash(manager.home):
                if launch:
                    webbrowser.open(url + suffix)
                print(url + suffix, flush=True)
                return
        except (OSError, ValueError):
            pass
        server = Service(manager, 0)
    print(server.origin + suffix, flush=True)
    if launch:
        webbrowser.open(server.origin + suffix)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
