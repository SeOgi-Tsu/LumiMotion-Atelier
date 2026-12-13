"""Reusable motion and tracking templates. Every output is filtered to the rig."""

from __future__ import annotations

import uuid

import numpy as np


def reduced(points, epsilon):
    x, y = points
    keep = [0, len(x) - 1]
    walk = [(0, len(x) - 1)]
    while walk:
        i, j = walk.pop()
        if j - i <= 1:
            continue
        r = slice(i + 1, j)
        err = np.abs(y[r] - (y[i] + (y[j] - y[i]) * (x[r] - x[i]) / (x[j] - x[i])))
        k = int(err.argmax())
        if err[k] > epsilon:
            q = k + i + 1
            keep.append(q)
            walk.extend([(i, q), (q, j)])
    return [(round(float(x[i]), 6), round(float(y[i]), 6)) for i in sorted(keep)]


def motion(axes, duration, seq, loop):
    curves = []
    n = 0
    for k, v in seq.items():
        key = "Param" + k
        if key not in axes:
            continue
        p = axes[key]
        v = np.clip(np.atleast_1d(v).astype("float64"), min(p.keys), max(p.keys))
        if not np.isfinite(v).all():
            raise ValueError("Non-finite motion")
        if loop:
            v[-1] = v[0]
        t = np.linspace(0, duration, len(v))
        pts = reduced((t, v), 0.027 if "Angle" in k else 0.0024)
        seg = list(pts[0])
        for time, value in pts[1:]:
            seg.extend([0, time, value])
        curves.append(dict(Target="Parameter", Id=key, Segments=seg))
        n += len(pts) - 1
    meta = dict(
        Duration=duration,
        Fps=60,
        Loop=loop,
        AreBeziersRestricted=True,
        CurveCount=len(curves),
        TotalSegmentCount=n,
        TotalPointCount=n + len(curves),
        UserDataCount=0,
        TotalUserDataSize=0,
        FadeInTime=0.18,
        FadeOutTime=0.24,
    )
    return dict(Version=3, Meta=meta, Curves=curves, UserData=[])


def blink(t, start, width=0.209):
    z = (t - start) / width
    k = np.clip(np.minimum(z / 0.41, (1 - z) / 0.49), 0, 1)
    return 1 - k * k * (3 - 2 * k)


def motions(axes):
    curves = {}
    for name, secs in [("Idle", 16), ("Breeze", 8)]:
        t = np.linspace(0, secs, secs * 60 + 1)
        q = t * (2 * np.pi / secs)
        beat = 2 * q if name == "Breeze" else 4 * q
        strong = 1.38 if name == "Breeze" else 0.82

        def sway(delay=0):
            dt = delay * 2 * np.pi / secs
            return strong * (
                0.78 * np.sin(beat - delay * np.pi / 2 - 0.22)
                + 0.18 * np.sin(q - dt + 1.38)
                + 0.05 * np.sin(3 * q - 3 * dt)
            )

        breath = 0.5 + 0.34 * np.sin(beat - 0.38) - 0.057 * np.cos(beat * 2 + 0.26) + 0.07 * np.sin(q)
        wind = strong * (
            0.55 * np.sin(beat - 0.78)
            + 0.171 * np.sin(1.36 + q * 3)
            + 0.081 * np.sin(beat * 3 + 0.88)
        )
        direction = 3.6 * np.sin(q + 0.54) + 4.5 * np.sin(beat - 0.74) + 1.28 * np.cos(3 * q - 0.23)
        opened = np.ones_like(t)
        for j, b in enumerate([1.19, 4.32, 4.61, 7.2, 10.18, 13.82, 15.35]):
            if b > secs - 0.29:
                continue
            opened *= blink(t, b, 0.173 if j == 2 else 0.214)
        sel = dict(
            WeightShift=0.87 * sway(),
            BodyAngleX=3.14 * sway(0.11),
            BodyAngleY=2.28 * (breath - 0.5),
            BodyAngleZ=3.1 * sway(0.19),
            Shoulder=0.24 * sway(0.17),
            AngleX=direction,
            AngleZ=4.66 * sway(0.29),
            AngleY=(breath - 0.5) * 6.74 + 1.25 * np.sin(3 * q - 0.6),
            EyeLOpen=opened,
            EyeROpen=opened,
            EyeBallX=-0.21 * np.tanh(np.sin(q * 2 + 0.21) * 2.7) + 0.043 * sway(),
            EyeBallY=0.072 * np.cos(q * 3 - 1),
            Breath=breath,
            Wind=wind,
            Hem=0.73 * sway(0.68) - 0.135 * np.sin(q * 3 + 0.34),
            TailSway=0.56 * np.sin(q * (2 if secs == 8 else 3) - 0.2) + 0.24 * sway(0.40),
            TailTip=0.52 * np.sin(q * (2 if secs == 8 else 3) - 0.94) + 0.28 * sway(0.73),
            BrowLY=0.07 * np.sin(q * 4),
            BrowRY=0.069 * np.sin(q * 4),
        )
        for side, sg in [("R", 1), ("L", -1)]:
            ear = 0.105 * sway(0.22 + 0.054 * sg)
            for when, amount in [
                (1.83, 0.62),
                (5.81, 0.78),
                (6.16, 0.32),
                (9.61, 0.47),
                (14.24, 0.76),
            ]:
                delay = 0.058 * sg * np.cos(when * 2.77)
                v = t - when - delay
                ear += (
                    amount
                    * (np.exp(-((v / 0.093) ** 2)) - 0.29 * np.exp(-(((v - 0.153) / 0.146) ** 2)))
                    * (0.77 + sg * 0.23 * np.sin(when))
                )
            sel["Ear" + side] = ear
            if "ParamWrist" + side not in axes:
                continue
            raised = "ParamFan" + side in axes
            sel["Wrist" + side] = sg * (0.23 if raised else 0.43) * sway(0.34)
            if raised:
                sel["Fan" + side] = 0.109 * np.sin(beat - 0.44)
                for i in range(1, 6):
                    sel["Digit" + side + str(i)] = 0.16 * np.sin(beat - 0.28 * (i + 1))
        curves[name] = motion(axes, secs, sel, True)
    t = np.linspace(0, 1.83, 111)
    shape = np.sin(t * np.pi / 1.83) ** 2
    curves["Nod"] = motion(
        axes,
        1.83,
        dict(
            AngleY=shape * (13 * np.cos(5.1 * t) - 4),
            BodyAngleY=-4 * shape,
            EyeLOpen=blink(t, 0.49),
            EyeROpen=blink(t, 0.49),
        ),
        False,
    )
    t = np.linspace(0, 4.8, 289)
    rise = np.sin(np.pi * t / 4.8) ** 2
    a = rise * np.tanh(2.5 * np.cos(np.pi * t / 4.8))
    curves["Turn"] = motion(
        axes,
        4.8,
        dict(
            AngleX=29 * a,
            AngleZ=-7 * a,
            BodyAngleX=6 * a,
            BodyAngleZ=3 * a,
            EyeBallX=0.64 * a,
            EyeLOpen=blink(t, 2.27),
            EyeROpen=blink(t, 2.27),
        ),
        False,
    )
    t = np.linspace(0, 1.8, 109)
    smile = np.sin(t * np.pi / 1.8) ** 2
    wink = 1 - np.clip(2.42 * smile - 0.67, 0, 1)
    curves["Wink"] = motion(
        axes,
        1.8,
        dict(
            AngleZ=6 * smile,
            EyeROpen=wink,
            EyeRSmile=smile,
            Cheek=0.37 * smile,
            MouthForm=0.85 * smile,
            EarR=0.67 * smile,
            EarL=-0.21 * smile,
            TailTip=0.62 * smile,
        ),
        False,
    )
    t = np.linspace(0, 3.6, 217)
    env = np.sin(np.pi * t / 3.6) ** 2
    tok = lambda k: sum(np.exp(-(((t - a) / 0.122) ** 2)) * b for a, b in k)
    jaw = tok(
        [
            (0.34, 0.42),
            (0.58, 0.72),
            (0.86, 0.46),
            (1.13, 0.78),
            (2.21, 0.47),
            (2.48, 0.73),
            (2.76, 0.61),
            (3.05, 0.5),
        ]
    )
    curves["Speak"] = motion(
        axes,
        3.6,
        dict(
            MouthOpenY=jaw,
            MouthForm=0.45 * env,
            MouthPucker=0.56 * jaw * (np.sin(t * 8) + 1) / 2,
            AngleY=3 * np.sin(3 * t) * env,
            EyeLOpen=blink(t, 1.42),
            EyeROpen=blink(t, 1.42),
        ),
        False,
    )
    if any("ParamWrist" + side in axes for side in ("R", "L")):
        t = np.linspace(0, 3.2, 193)
        a = t / 3.2
        env = np.sin(np.pi * a) ** 2
        step = 2 * np.pi * (2.9 * a - 0.066 * np.sin(2 * np.pi * a))
        seq = dict(
            BodyAngleZ=-1.4 * env,
            AngleZ=3.8 * env,
            AngleY=env * np.cos(3.5 * t) * 3.1,
            EyeLOpen=blink(t, 2.09),
            EyeROpen=blink(t, 2.09),
            MouthForm=0.65 * env,
            EarR=0.49 * env * np.cos(step - 0.57),
            EarL=0.33 * env * np.cos(step - 0.93),
            TailSway=0.9 * env * np.sin(step * 0.5),
            TailTip=0.83 * env * np.sin(step * 0.5 - 0.6),
        )
        full = False
        for side, sg in [("R", 1), ("L", -1)]:
            if "ParamWrist" + side not in axes:
                continue
            spread = "ParamFan" + side in axes
            full |= spread
            seq["Wrist" + side] = sg * env * ((0.93 if spread else 0.6) * np.sin(step - 0.16 * sg))
            if spread:
                seq["Fan" + side] = env * (0.27 + 0.48 * np.sin(step - 0.69))
                for i in range(1, 6):
                    seq["Digit" + side + str(i)] = env * (
                        0.16 + 0.75 * np.sin(step - 0.43 - 0.37 * i)
                    )
        curves["Wave" if full else "Wrist"] = motion(axes, 3.2, seq, False)
    return curves


def expressions(axes):
    presets = {
        "Smile": dict(EyeLOpen=0, EyeROpen=0, EyeLSmile=1, EyeRSmile=1, Cheek=0.54, MouthForm=0.86),
        "Blush": dict(Cheek=0.96, MouthForm=0.4, EyeLOpen=0.86, EyeROpen=0.86),
        "Curious": dict(EyeLOpen=1.145, EyeROpen=1.145, BrowRY=0.52, BrowLY=0.36, MouthForm=0.17),
        "Pout": dict(MouthForm=-0.89, BrowRForm=0.52, BrowLForm=0.52, MouthPucker=0.63),
    }
    return {
        name: dict(
            Type="Live2D Expression",
            FadeInTime=0.17,
            FadeOutTime=0.24,
            Parameters=[
                dict(Id="Param" + k, Value=v, Blend="Overwrite")
                for k, v in items.items()
                if "Param" + k in axes
            ],
        )
        for name, items in presets.items()
    }


def physics(axes):
    groups = []
    lookup = []

    def ref(p):
        return dict(Target="Parameter", Id="Param" + p)

    def norm(a):
        return dict(Minimum=-a, Default=0, Maximum=a)

    def group(label, ins, outs, span=6):
        inputs = [
            dict(Source=ref(k), Weight=weight, Type=t, Reflect=reflect)
            for k, t, weight, reflect in ins
            if "Param" + k in axes
        ]
        links = []
        nodes = [dict(Position={"X": 0, "Y": 0}, Radius=0, Delay=1, Acceleration=1, Mobility=1)]
        offset = 0
        for key, r, delay, scale, reflect in outs:
            if "Param" + key not in axes:
                continue
            offset += r
            links.append(
                dict(
                    Destination=ref(key),
                    VertexIndex=len(nodes),
                    Scale=scale,
                    Weight=100,
                    Type="Angle",
                    Reflect=reflect,
                )
            )
            nodes.append(
                dict(
                    Position={"X": 0, "Y": offset},
                    Radius=r,
                    Mobility=0.774,
                    Delay=delay,
                    Acceleration=1.09,
                )
            )
        if not links or not inputs:
            return
        ident = "PhysicsSetting" + str(1 + len(groups))
        groups.append(
            dict(
                Id=ident,
                Input=inputs,
                Output=links,
                Vertices=nodes,
                Normalization=dict(Position=norm(span), Angle=norm(10)),
            )
        )
        lookup.append(dict(Id=ident, Name=label))

    head = [
        ("AngleX", "X", 72, False),
        ("BodyAngleX", "X", 28, False),
        ("AngleZ", "Angle", 100, False),
    ]
    group("Fringe", head, [("HairFront", 6, 0.76, 2.26, False)])
    group(
        "Locks", head, [("HairSide", 8.3, 0.8, 2.12, False), ("HairSideTip", 10, 0.72, 2.71, False)]
    )
    group(
        "Back hair",
        head,
        [("HairBack", 9.1, 0.86, 2.23, False), ("HairBackTip", 12, 0.77, 2.6, False)],
        7.25,
    )
    group("Accessories", head, [("PinSwing", 6.5, 0.78, 2.01, True)])
    group(
        "Sleeves",
        [("BodyAngleX", "X", 100, False), ("BodyAngleZ", "Angle", 100, True)],
        [("Sleeve", 13, 0.73, 2.32, True)],
    )
    stats = dict(
        PhysicsSettingCount=len(groups),
        TotalInputCount=sum(len(t["Input"]) for t in groups),
        TotalOutputCount=sum(len(t["Output"]) for t in groups),
        VertexCount=sum(len(t["Vertices"]) for t in groups),
        Fps=60,
        EffectiveForces=dict(Gravity={"X": 0, "Y": -1}, Wind={"X": 0, "Y": 0}),
        PhysicsDictionary=lookup,
    )
    return dict(Version=3, Meta=stats, PhysicsSettings=groups)


def vtube(stem, title, uid, axes, camera):
    settings = []
    hotkeys = []

    def connect(label, source, target, lo, hi, outlo, outhi, smooth):
        if "Param" + target not in axes:
            return
        settings.append(
            dict(
                Folder="",
                Name=label,
                Input=source,
                InputRangeLower=lo,
                InputRangeUpper=hi,
                OutputRangeLower=outlo,
                OutputRangeUpper=outhi,
                ClampInput=True,
                ClampOutput=True,
                UseBlinking=False,
                UseBreathing=target == "Breath",
                OutputLive2D="Param" + target,
                Smoothing=smooth,
                Minimized=False,
            )
        )

    if camera:
        for a, s in zip("XYZ", [6.1, 4.3, 4.8]):
            connect("头部 " + a, "FaceAngle" + a, "Angle" + a, -30, 30, -30, 30, 13)
            connect("身体 " + a, "FaceAngle" + a, "BodyAngle" + a, -30, 30, -s, s, 24)
        connect("自动呼吸", "", "Breath", 0, 1, 0, 1, 14)
        for t, f in [("R", "Right"), ("L", "Left")]:
            connect("睁眼 " + t, "EyeOpen" + f, "Eye" + t + "Open", 0.084, 0.88, 0, 1.02, 6)
            connect("笑眼 " + t, "MouthSmile", "Eye" + t + "Smile", 0.65, 1, 0, 1, 9)
            connect("眉高 " + t, "Brow" + f + "Y", "Brow" + t + "Y", 0, 1, -0.79, 0.76, 12)
        for k in "XY":
            connect("视线 " + k, "EyeRight" + k, "EyeBall" + k, -1, 1, -0.85, 0.85, 9)
        connect("开口", "MouthOpen", "MouthOpenY", 0.025, 0.77, 0, 1, 6)
        connect("嘴角", "MouthSmile", "MouthForm", 0.08, 0.91, -0.6, 1, 9)
    else:
        connect("口播开合", "VoiceVolume", "MouthOpenY", 0.019, 0.79, 0, 0.935, 5)
        for k in "AIUEO":
            connect("元音 " + k, "Voice" + k, "Voice" + k, 0.02, 0.91, 0, 1, 5)
    namespace = uuid.uuid5(uuid.NAMESPACE_URL, "lumimotion/model/" + uid)
    for num, name, key in [
        (1, "点头", "Nod"),
        (2, "转头", "Turn"),
        (3, "单眨", "Wink"),
        (4, "微风", "Breeze"),
        (5, "笑眼", "Smile"),
        (6, "脸红", "Blush"),
        (7, "好奇", "Curious"),
        (8, "抿嘴", "Pout"),
        (0, "清空表情", ""),
    ]:
        action = (
            "TriggerAnimation"
            if 0 < num < 5
            else "ToggleExpression"
            if num
            else "RemoveAllExpressions"
        )
        path = stem + "_" + key + (".motion3.json" if num < 5 else ".exp3.json") if key else ""
        hotkeys.append(
            dict(
                HotkeyID=uuid.uuid5(namespace, "key/" + str(num)).hex,
                Name=name,
                Action=action,
                File=path,
                Folder="",
                Triggers=dict(Trigger1="N" + str(num), Trigger2="", Trigger3="", ScreenButton=num),
                IsGlobal=False,
                IsActive=True,
                Minimized=False,
                StopsOnLastFrame=False,
                DeactivateAfterKeyTypedAfterMillis=-1,
            )
        )
    if any("ParamWrist" + side in axes for side in ("R", "L")):
        open_hand = any("ParamFan" + side in axes for side in ("R", "L"))
        key = "Wave" if open_hand else "Wrist"
        hotkeys.append(
            dict(
                HotkeyID=uuid.uuid5(namespace, "key/9").hex,
                Name="挥手" if open_hand else "转腕",
                Action="TriggerAnimation",
                File=stem + "_" + key + ".motion3.json",
                Folder="",
                Triggers=dict(Trigger1="N9", Trigger2="", Trigger3="", ScreenButton=0),
                IsGlobal=False,
                IsActive=True,
                Minimized=False,
                StopsOnLastFrame=False,
                DeactivateAfterKeyTypedAfterMillis=-1,
            )
        )
    idle = stem + "_Idle.motion3.json"
    return dict(
        Version=1,
        Name=title,
        ModelID=namespace.hex,
        FileReferences=dict(
            Icon=stem + "_icon.png",
            Model=stem + ".model3.json",
            IdleAnimation="" if camera else idle,
            IdleAnimationWhenTrackingLost=idle,
        ),
        PhysicsSettings=dict(
            Use=True,
            UseLegacyPhysics=False,
            Live2DPhysicsFPS=3,
            PhysicsStrength=68,
            WindStrength=0,
            DraggingPhysicsStrength=33,
        ),
        HotkeySettings=dict(
            UseOnScreenHotkeys=True,
            UseKeyboardHotkeys=True,
            SendOnScreenHotkeysToPC=True,
            OnScreenHotkeyAlpha=88,
        ),
        ParameterSettings=settings,
        Hotkeys=hotkeys,
    )
