"""Google Gemini Interactions REST adapter for registered PNG layers.

The request is synchronous and stateless. Never treat it as a URL-based job.
After receiving a response, cache the image blocks in the local project so a
later alignment failure can be fixed without another paid request.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from . import VERSION
from .prompts import MULTI, NAMES, PROMPTS
from .providers import CUTS, ZZ_PARTS, CloudError, Declined, NoRedirect, Uncertain
from .vision import MAX_BYTES, RATIOS

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = "gemini-nano-banana-3"
REVISION = "2026-05-20"
LIMIT = 128 * 1024 * 1024
STEPS = MULTI
LABELS = {
    **NAMES,
    "map": "部件分区",
    "decompose": "六层分离与遮挡补绘",
    "closed": "闭眼线",
    "mouth": "说话口型",
}


def targets(code):
    return ZZ_PARTS if code == "decompose" else (code,)


def description(code):
    if code == "decompose":
        return (
            "Decompose this image into exactly SIX separate, full-canvas PNG layers in the following bottom-to-top order. "
            "Keep all dimensions, poses, strokes, position and scale fixed. One image per layer. No contact sheets. "
            "Restore the paint where upper objects hide a lower layer. Keep transparent holes and silhouettes. "
            "The base should be opaque, layers two through six must be transparent outside the specified paint. "
            + " ".join(f"({n}) {text}" for n, text in enumerate(CUTS, 1))
        )
    if code not in STEPS:
        raise CloudError("未知 Google 绘图步骤。")
    return PROMPTS[code]


def contract(code, image, ratio, size):
    if size not in {"1K", "2K"} or ratio not in {f"{x}:{y}" for x, y in RATIOS}:
        raise CloudError("Gemini 画布规格不支持。")
    if not image.startswith(b"\x89PNG\r\n\x1a\n") or len(image) > 14 * 1024 * 1024:
        raise CloudError("供 Gemini 使用的工作图过大或损坏，请缩小原图。")
    fmt = {"type": "image", "mime_type": "image/png", "aspect_ratio": ratio, "image_size": size}
    # For layer decomposition, forcing transparency on *all* blocks also
    # affects the base. The documented default is auto for this request.
    if code != "decompose":
        fmt["background"] = "transparent"
    return {
        "model": MODEL,
        "store": False,
        "input": [
            {
                "type": "image",
                "mime_type": "image/png",
                "data": base64.b64encode(image).decode("ascii"),
            },
            {"type": "text", "text": description(code)},
        ],
        "generation_config": {"thinking_level": "high"},
        "response_format": fmt,
    }


def unpack(reply, code):
    if not isinstance(reply, dict):
        raise Uncertain("Google 回执不完整，已禁止自动重发。")
    state = reply.get("status")
    if state and state not in ("completed", "succeeded"):
        if state in ("in_progress", "requires_action", "queued"):
            raise Uncertain("Google 尚未返回最终图像，请先核对用量。本次不会重发。")
        raise CloudError("Google 本次未提供可用结果，请核对服务记录。")
    images = []
    for step in reply.get("steps", []) or []:
        if not isinstance(step, dict) or step.get("type") != "model_output":
            continue
        for block in step.get("content", []) or []:
            if not isinstance(block, dict) or block.get("type") != "image":
                continue
            if not isinstance(block.get("data"), str) or len(block["data"]) > MAX_BYTES * 4 // 3 + 8:
                raise CloudError("Google 回传了非内联图像或超大图像。")
            try:
                raw = base64.b64decode(block["data"], validate=True)
            except (ValueError, binascii.Error):
                raise CloudError("Google 返回的图片编码无效。") from None
            if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) > MAX_BYTES:
                raise CloudError("Google 未返回请求的 PNG 文件。")
            images.append(raw)
    keys = targets(code)
    if len(images) != len(keys):
        raise CloudError(
            f"Google 回传 {len(images)} 张，需要 {len(keys)} 张。图层数量不符，已停止，未再次扣费提交。"
        )
    if code == "decompose" and len({hashlib.sha256(i).digest() for i in images}) != len(keys):
        raise CloudError("Google 返回了重复图层，已停止以免错绑。")
    return dict(zip(keys, images))


class Gemini:
    def __init__(self, key):
        if not isinstance(key, str) or not re.fullmatch(r"[!-~]{8,1200}", key):
            raise CloudError("请输入自己的 Gemini API Key。Flow 网页额度不能在这里使用。")
        self._key = key

    def submit(self, code, image, ratio, size):
        body = json.dumps(contract(code, image, ratio, size), separators=(",", ":")).encode("utf8")
        req = Request(
            ENDPOINT,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Api-Revision": REVISION,
                "x-goog-api-key": self._key,
                "User-Agent": "LumiMotion-Atelier/" + VERSION,
            },
        )
        try:
            with build_opener(NoRedirect()).open(req, timeout=480) as response:
                raw = response.read(LIMIT + 1)
        except HTTPError as exc:
            status = exc.code
            exc.close()
            if status in (400, 401, 402, 403, 404, 413, 422, 429):
                reason = {
                    401: "请检查 Gemini 密钥。",
                    403: "请检查模型权限和项目结算。",
                    404: "此项目没有可用的 Nano Banana 3。",
                    429: "当前项目超出配额或请求频率。",
                    413: "参考图过大。",
                }.get(status, "请在 Google AI Studio 核对模型、画布参数及结算设置。")
                raise Declined(f"Google 拒绝此请求（HTTP {status}）。" + reason) from None
            raise Uncertain(f"Google 返回 HTTP {status}，结果未知，未重发。请先核对平台。") from None
        except (OSError, URLError, TimeoutError, HTTPException, ValueError):
            raise Uncertain("Google 请求中断，可能已产生用量。没有重新发送，请先查看平台。") from None
        if len(raw) > LIMIT:
            raise Uncertain("Google 回执过大，已停止且未重发。")
        try:
            reply = json.loads(raw)
        except (ValueError, UnicodeError):
            raise Uncertain("Google 回执无法解析，已停止且未重发。") from None
        images = unpack(reply, code)
        uid = reply.get("id")
        if (
            not isinstance(uid, str)
            or not re.fullmatch(r"[A-Za-z0-9_.:-]{3,240}", uid)
            or self._key in uid
        ):
            uid = None
        usage = reply.get("usage") or {}
        receipt = {"id": uid, "imageCount": len(images)}
        if isinstance(usage, dict):
            for k in (
                "total_tokens",
                "total_input_tokens",
                "total_output_tokens",
                "total_thought_tokens",
            ):
                n = usage.get(k)
                if type(n) is int and 0 <= n < 10**9:
                    receipt[k] = n
        return images, receipt
