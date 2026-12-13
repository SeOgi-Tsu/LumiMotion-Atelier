"""Optional local RunningHub bridge. The existing workbench owns its queue.
Only public inputs of the verified international NB3 AI App are bound here.
"""

import json
import urllib.error
import urllib.request
from pathlib import Path

from .prompts import NAMES, TIERS
from .providers import (
    APP_ID,
    WB,
    CloudError,
    Declined,
    Paused,
    inputs_for,
    point,
    valid_id,
)


class Bridge:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def api(self, path, obj=None, timeout=40, method=None):
        if not path.startswith("/api/"):
            raise ValueError("Invalid local endpoint")
        headers = {"Content-Type": "application/json", "Origin": WB}
        if obj is not None:
            state = self.api("/api/bootstrap", timeout=5)
            if state.get("app") != "ersilia-workbench" or not state.get("token"):
                raise CloudError("没有找到兼容工作台。")
            headers["X-Studio-Token"] = state["token"]
        data = (
            None
            if obj is None
            else json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf8")
        )
        try:
            req = urllib.request.Request(WB + path, data=data, headers=headers, method=method)
            with self.opener.open(req, timeout=timeout) as f:
                return json.load(f)
        except urllib.error.HTTPError as e:
            code = e.code
            e.close()
            raise CloudError(f"本机工作台返回 HTTP {code}。请在工作台检查任务，未重发。") from None
        except (OSError, ValueError, TimeoutError):
            raise CloudError("工作台连接中断，请恢复本机工作台后继续原项目。") from None

    def available(self):
        try:
            info = self.api("/api/bootstrap", timeout=1.4)
            return info.get("app") == "ersilia-workbench" and bool(info.get("key_configured"))
        except CloudError:
            return False

    def account(self):
        a = self.api("/api/account", {})
        if a.get("apiType") != "NORMAL":
            raise Declined("请在工作台配置 RH 会员积分 Key。")
        return dict(points=point(a.get("remainPoint")), active=int(a.get("currentTaskCounts", 0)))

    def create(self, job, source, ratio):
        draft = self.api(
            "/api/projects",
            {
                "title": "风笺 · " + job["title"] + " · " + job["id"][:6],
                "brief": "单人立绘自动拆层与遮挡补画。NB3 国际站会员积分模式，先验证分区，再执行所选规格。",
            },
        )
        draft = draft.get("project", draft)
        pid = valid_id(draft["id"])
        defaults = dict(
            resolution=job["resolution"],
            background="transparent",
            thinkingLevel="high",
            aspectRatio=ratio,
        )
        fields = {
            key: [{"field": key, "node": "1" if key == "image" else "32"}]
            for key in ("aspectRatio", "background", "image", "prompt", "resolution", "thinkingLevel")
        }
        workflow = dict(
            key="nb3edit",
            label="Nano Banana 3 · 立绘拆分",
            url="https://www.runninghub.ai/ai-detail/" + APP_ID,
            workflow_id=APP_ID,
            transport="ai_app",
            binding_verified=True,
            bindings=fields,
            defaults=defaults,
            overrides=[dict(field="outputFormat", node="32", value="png")],
            outputs={"32": dict(kind="result", model="NB3", label="NB3 分区与补绘")},
            graph={
                "1": {"class_type": "LoadImage", "inputs": {"image": "None"}},
                "32": {
                    "class_type": "RH_GoogleNanoBanana3Edit",
                    "inputs": dict(prompt="", outputFormat="png", **defaults),
                },
            },
        )
        cases = [
            dict(
                id=key,
                mode="edit",
                workflow="nb3edit",
                title=NAMES[key],
                seeds=[0],
                inputs=inputs_for(key, str(source.resolve()), ratio, job["resolution"]),
            )
            for key in TIERS[job["tier"]]
        ]
        draft.update(
            cases=cases,
            seeds=[0],
            workflows=[workflow],
            notes="App 没有种子参数，0 仅为内部编号。",
            video={"enabled": False},
        )
        self.api("/api/projects/" + pid + "/manifest", draft)
        return pid

    def detail(self, pid):
        return self.api("/api/projects/" + valid_id(pid))

    def pause(self, pid):
        return self.api("/api/projects/" + valid_id(pid) + "/pause", {})

    def start(self, pid, mode):
        a = self.account()
        if a["active"] >= 3:
            raise Paused("RH 会员任务占满，已有记录保留，待空闲后继续。")
        if a["points"] is not None and a["points"] <= 0:
            raise Declined("工作台账户积分不足。")
        base = "/api/projects/" + valid_id(pid)
        self.api(base + "/plan", dict(mode=mode))
        self.api(base + "/run", dict(mode=mode, concurrency=1 if mode == "smoke" else 3))

    def outputs(self, doc):
        outputs = {}
        for a in doc["artifacts"]:
            if a.get("kind") != "result" or not a.get("case_id") in NAMES:
                continue
            path = Path(a["path"]).resolve()
            if (
                not path.is_relative_to(self.root)
                or not path.is_file()
                or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")
            ):
                raise CloudError("工作台素材需要位于本机工作台数据目录。")
            outputs[a["case_id"]] = path
        return outputs

    def mark(self, doc, used):
        for a in doc["artifacts"]:
            if a.get("kind") != "result" or a.get("case_id") not in used:
                continue
            self.api(
                "/api/artifacts/" + valid_id(a["id"]),
                {"selected": True, "note": "已通过风笺图像与尺寸检查，进入本次模型组装。"},
                method="PATCH",
            )
