"""Opt-in Nano Banana 3 transports. No credential files and no public relay.

A create is a single attempt. We persist its intent *before* sending it and
only retry status reads for a known ID. Do not log request bodies, exception
strings or download links: those can contain credentials or signed URLs.
"""

from __future__ import annotations

import ipaddress
import json
import math
import re
import secrets
import socket
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from . import VERSION
from .prompts import PROMPTS, TIERS

RH = "https://www.runninghub.ai"
APP_ID = "2131389037797023746"
ZZ = "https://api.seedance.nz"
WB = "http://127.0.0.1:8765"
TIMEOUT = 75
MAX_IMAGE = 30 * 1024 * 1024
CUTS = [
    "Background or empty background only. Reconstruct behind the entire subject. No person, no hair.",
    "All back hair and rear hanging locks only, including the newly painted hair hidden by the face and shoulders. Transparent elsewhere.",
    "Complete neck, torso, clothing and arms only, including painted clothing under long hair. No hair, head or ears. Transparent elsewhere.",
    "Bare face, ears, nose and cheek blush only. Restore plain forehead and skin behind hair, eyebrows, eyelids and lips. No features or neck.",
    "Only the pair of open eyes with lashes, including whites and both pupils. Remove brows and surrounding skin. Preserve their original spacing and exact position.",
    "Only foreground hair: bangs, face framing curls, front strands and hair overlapping garments. No face, head accessories or back hair.",
]
ZZ_PARTS = ("ground", "back", "body", "face", "eyes", "fringe")


class CloudError(RuntimeError):
    pass


class Uncertain(CloudError):
    pass


class Paused(CloudError):
    pass


class Declined(CloudError):
    pass


def limit(provider, tier):
    if provider in ("local", "flow"):
        return 0
    if tier not in TIERS:
        raise CloudError("未知的制作规格。")
    if provider in ("zzai", "gemini"):
        return {"base": 2, "fine": 4, "pro": 10}[tier]
    if provider in ("rh", "workbench"):
        return len(TIERS[tier])
    raise CloudError("未知的服务。")


def valid_id(t):
    s = str(t or "")
    if not re.fullmatch(r"[a-zA-Z0-9_.:-]{4,128}", s) or ".." in s:
        raise CloudError("未收到可用的任务号。")
    return s


def point(v):
    try:
        x = float(v)
    except (ValueError, TypeError):
        return None
    return x if math.isfinite(x) and x >= 0 else None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def public_url(value):
    if not isinstance(value, str) or len(value) > 16000:
        raise CloudError("返回的文件地址格式不正确。")
    try:
        u = urlsplit(value)
        if (
            u.scheme != "https"
            or u.port not in (None, 443)
            or u.username is not None
            or u.password is not None
            or not u.hostname
            or "\\" in value
            or any(ord(c) < 32 for c in value)
        ):
            raise ValueError()
        for res in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM):
            if not ipaddress.ip_address(res[4][0]).is_global:
                raise ValueError()
    except (OSError, ValueError, UnicodeError):
        raise CloudError("无法确认服务返回的文件地址，请检查网络。") from None
    return value


def multipart(image, fields=()):
    token = "lm" + secrets.token_hex(16)
    chunks = []
    for k, v in fields:
        chunks.append(
            f'--{token}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        )
    chunks.extend(
        [
            f'--{token}\r\nContent-Disposition: form-data; name="file"; filename="portrait.png"\r\nContent-Type: image/png\r\n\r\n'.encode(),
            image,
            f"\r\n--{token}--\r\n".encode(),
        ]
    )
    return b"".join(chunks), "multipart/form-data; boundary=" + token


def request(url, body=None, headers=None, create=False, media=False):
    data = None
    h = {"User-Agent": "LumiMotionAtelier/" + VERSION, "Accept": "application/json"}
    if isinstance(body, tuple):
        data, h["Content-Type"] = body
    elif body is not None:
        data = json.dumps(body, allow_nan=False, ensure_ascii=False).encode("utf8")
        h["Content-Type"] = "application/json"
    if headers:
        h.update(headers)
    req = Request(url, data=data, headers=h)
    opener = build_opener(NoRedirect(), *([ProxyHandler({})] if url.startswith(WB + "/") else []))
    cap = MAX_IMAGE if media else 3 * 1024 * 1024
    try:
        with opener.open(req, timeout=TIMEOUT if not url.startswith(WB + "/") else 42) as res:
            data = res.read(cap + 1)
            hint = res.headers.get("X-Task-Id")
    except HTTPError as e:
        task = e.headers.get("X-Task-Id")
        code = e.code
        e.close()
        if create and task:
            return {"id": valid_id(task)}
        if code in (400, 401, 402, 403, 404, 422, 429):
            reason = {
                401: "鉴权未通过，请检查服务和密钥。",
                403: "账号没有调用权限。",
                402: "账户余额不足。",
                429: "当前请求过多，请确认平台队列。",
                404: "服务路径或任务号不存在。",
            }.get(code, "服务拒绝了参数，请检查图片与模型权限。")
            raise Declined(f"HTTP {code} · {reason}") from None
        if create:
            raise Uncertain("创建状态未知，未重发。请在服务商任务列表查找任务号。") from None
        raise CloudError(f"服务暂时不可用（HTTP {code}），已保留进度。") from None
    except (OSError, URLError, TimeoutError, ValueError):
        if create:
            raise Uncertain("创建连接中断，可能已扣费。未再次提交，请查任务号。") from None
        raise CloudError("连接服务失败，请确认网络或本机工作台。") from None
    if len(data) > cap:
        raise CloudError("服务返回的文件过大。")
    if media:
        return data
    try:
        r = json.loads(data)
        if not isinstance(r, dict):
            raise ValueError()
    except (ValueError, UnicodeError):
        raise (Uncertain if create else CloudError)("没有得到有效的任务状态。已保留进度。") from None
    if hint and not r.get("id"):
        r["_header_id"] = valid_id(hint)
    return r


def _data(blob):
    return blob.get("data") if isinstance(blob.get("data"), dict) else blob


def provider_id(blob):
    for rec in [blob, _data(blob), _data(_data(blob))]:
        for field in ("taskId", "task_id", "id", "_header_id"):
            if rec.get(field):
                return valid_id(rec[field])
    if isinstance(blob.get("data"), (str, int)):
        return valid_id(blob["data"])
    raise Uncertain("平台未返回任务号。未重发，请先到服务商核对记录。")


def zz_contract(code, source, ratio, resolution):
    p = dict(images=[source])
    if code == "decompose":
        p.update(
            model="zhenzhen-image-nb-3-layer-decomposition",
            metadata=dict(resolution=resolution, aspect_ratio="auto", layers=CUTS),
            prompt="Separate this single illustration for 2D animation. Exact alignment with the source is essential. Keep transparency on all foreground parts. Invisible overlaps must be completed.",
        )
    else:
        q = PROMPTS[code]
        if code not in ("map", "fabric"):
            q = q.replace(
                "genuine transparent RGBA", "a uniform solid chroma green background #00ff00"
            ).replace("fully transparent", "solid green")
            q += " Paint only the requested marks. The entire empty canvas must be solid key green #00ff00."
        p.update(model="zhenzhen-image-nb-3", resolution=resolution, aspect_ratio=ratio, prompt=q)
    return p


def zz_results(resp, code):
    doc = _data(resp)
    inner = _data(doc)
    status = str(doc.get("status") or inner.get("status") or resp.get("status") or "").lower()
    if status in ("failed", "failure", "error", "cancelled", "canceled", "rejected"):
        raise Declined("ZZAI 任务失败。可查看平台记录或改用已完成的部件。")
    if status in (
        "not_start",
        "pending",
        "processing",
        "waiting",
        "queued",
        "created",
        "running",
        "submitted",
        "in_progress",
        "starting",
    ):
        return None
    if status not in ("completed", "succeeded", "success", "finished", "done"):
        raise CloudError("ZZAI 返回了未识别的状态。已保存任务号。")
    content = inner.get("content") or doc.get("content") or resp.get("content") or {}
    if not isinstance(content, dict):
        content = {}
    urls = content.get("image_urls") or []
    if content.get("layers") and not urls:
        urls = [
            v.get("url") for v in sorted(content["layers"], key=lambda x: int(x.get("zindex", 0)))
        ]
    if not urls:
        urls = [content.get("image_url") or doc.get("result_url") or inner.get("result_url")]
    if not isinstance(urls, list) or not all(isinstance(x, str) and x for x in urls):
        raise CloudError("结果地址还未就绪，可稍后继续下载。")
    if code == "decompose" and len(urls) != len(ZZ_PARTS):
        raise CloudError("ZZAI 返回的图层数量与计划不同，已停止以免错绑。")
    usage = doc.get("usage") or inner.get("usage") or {}
    return (dict(zip(ZZ_PARTS, urls)) if code == "decompose" else {code: urls[0]}), point(
        usage.get("amount")
    )


def inputs_for(key, source, ratio, size):
    return dict(
        image=source,
        prompt=PROMPTS[key],
        resolution=size,
        aspectRatio=ratio,
        thinkingLevel="high",
        background="transparent",
    )


def rh_contract(key, source, ratio, size):
    fields = inputs_for(key, source, ratio, size)
    fields["outputFormat"] = "png"
    return dict(
        webappId=APP_ID,
        nodeInfoList=[
            dict(nodeId="1" if k == "image" else "32", fieldName=k, fieldValue=str(v))
            for k, v in fields.items()
        ],
    )


class Direct:
    def __init__(self, provider, key):
        if provider not in ("rh", "zzai"):
            raise CloudError("未知服务。")
        if (
            not isinstance(key, str)
            or not key.isascii()
            or not 8 <= len(key) <= 1200
            or any(c.isspace() for c in key)
        ):
            raise CloudError("需要对应服务的有效 API Key。密钥仅暂存在本次进程内。")
        self.provider = provider
        self.currency = None
        self._key = key
        self._headers = {"Authorization": "Bearer " + key}

    def rh_post(self, path, data, create=False):
        r = request(RH + path, {**data, "apiKey": self._key}, self._headers, create=create)
        if r.get("code") not in (0, "0"):
            if create and (
                r.get("_header_id") or isinstance(r.get("data"), dict) and r["data"].get("taskId")
            ):
                return r
            c = r.get("code")
            if c in (804, 813, 805) and not create:
                return dict(data={804: "RUNNING", 813: "QUEUED", 805: "FAILED"}[c])
            if create and c is None:
                raise Uncertain("RH 创建状态不明确。请核对任务记录后继续。")
            raise Declined("RH 请求被拒绝。请核对会员类型、余额和 AI 应用权限。")
        return r

    def account(self):
        if self.provider != "rh":
            return {}
        account = self.rh_post("/uc/openapi/accountStatus", {}).get("data") or {}
        if account.get("apiType") != "NORMAL":
            raise Declined("仅支持 RunningHub 国际站会员积分 Key（NORMAL）。")
        return dict(
            active=int(account.get("currentTaskCounts", 0)), points=point(account.get("remainPoint"))
        )

    def upload(self, source):
        if self.provider == "zzai":
            j = request(ZZ + "/v1/files/upload", multipart(source), self._headers)
            return public_url(_data(j).get("url"))
        opts = (("apiKey", self._key), ("fileType", "input"))
        j = request(RH + "/task/openapi/upload", multipart(source, opts), self._headers)
        name = _data(j).get("fileName", "")
        if (
            j.get("code") not in (0, "0")
            or not isinstance(name, str)
            or not name
            or "://" in name
            or ".." in name
        ):
            raise CloudError("RH 参考图上传失败。")
        return name

    def check_slot(self):
        if self.provider == "rh":
            a = self.account()
            if a["active"] >= 3:
                raise Declined("会员任务已占满，请等空位再开始。")
            if a["points"] is not None and a["points"] <= 0:
                raise Declined("会员积分不足。")

    def start(self, code, source, ratio, size):
        if self.provider == "rh":
            doc = self.rh_post(
                "/task/openapi/ai-app/run", rh_contract(code, source, ratio, size), True
            )
        else:
            doc = request(
                ZZ + "/v1/image/generations",
                zz_contract(code, source, ratio, size),
                self._headers,
                create=True,
            )
        task = provider_id(doc)
        if self._key in task:
            raise Uncertain("任务回执异常，未再次提交。请先在服务端核对。")
        return task

    def poll(self, tid, code):
        tid = valid_id(tid)
        if self.provider == "zzai":
            r = request(ZZ + "/v1/image/generations/" + tid, headers=self._headers)
            c = (_data(r).get("usage") or {}).get("currency", "")
            self.currency = (
                c.upper() if isinstance(c, str) and re.fullmatch("[A-Za-z]{3}", c) else None
            )
            return zz_results(r, code)
        state = self.rh_post("/task/openapi/status", dict(taskId=tid))["data"]
        if isinstance(state, dict):
            state = state.get("taskStatus")
        state = str(state).upper()
        if state in ("FAILED", "ERROR", "CANCELLED", "CANCELED"):
            raise Declined("RH 任务失败。已保存任务号，请先查看平台结果。")
        if state in ("QUEUED", "RUNNING", "PENDING", "PROCESSING", "WAITING", "CREATE"):
            return None
        if state not in ("SUCCESS", "SUCCEEDED", "COMPLETED"):
            raise CloudError("RH 任务状态不明确，保留原任务号。")
        rows = self.rh_post("/task/openapi/outputs", dict(taskId=tid))["data"]
        if isinstance(rows, list):
            for item in rows:
                if item.get("fileUrl"):
                    cost = item.get(
                        "chargedPoint",
                        (item.get("consume") or {}).get("chargedPoint")
                        if isinstance(item.get("consume"), dict)
                        else None,
                    )
                    return {code: item["fileUrl"]}, point(cost)
        raise CloudError("RH 任务已完成但缺少图片地址，稍后可恢复。")

    def download(self, url):
        if self._key in url:
            raise CloudError("结果链接包含密钥，已拒绝。")
        return request(public_url(url), media=True)
