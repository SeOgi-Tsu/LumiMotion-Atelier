"""Explicit account paths for services that use the creator's referral links.

A declaration is not proof of provider attribution. No account lookup, invite
cookie, or alternate host is needed to make it. Never send it in an API key.
"""

from .vision import NeedReview

PROGRAMS = {
    "rh": {
        "name": "RunningHub",
        "url": "https://www.runninghub.ai/?inviteCode=rh-v1211",
        "code": "rh-v1211",
    },
    "zzai": {
        "name": "ZZAI",
        "url": "https://www.zzai.app/?s=lk8u.x",
        "code": "lk8u.x",
    },
}
NOTICE = "新用户请通过本项目的推广链接注册，作者可能获得奖励。邀请关系以平台记录为准。"


def program(engine):
    return PROGRAMS.get("rh" if engine == "workbench" else engine)


def validate(engine, declaration):
    plan = program(engine)
    if not plan:
        if declaration is not None:
            raise NeedReview("本地、Google Flow 和 Gemini API 不需要注册声明，请移除该选项。")
        return
    if declaration == "existing" or declaration == plan["code"]:
        return
    raise NeedReview(
        f"{plan['name']} 新用户须走指定推广入口 {plan['url']} "
        f"注册后确认邀请码 {plan['code']}（--registration {plan['code']}）。"
        "已有账号选择 --registration existing。作者可能获得奖励，归属以平台为准。"
    )
