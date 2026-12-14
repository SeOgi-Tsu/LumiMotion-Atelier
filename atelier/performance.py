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
        pts = reduced(
            (t, v),
            0.0017
            if "Angle" in k
            else 0.000012
            if k.startswith(("Arm", "Wrist", "Digit"))
            else 0.00025,
        )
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


def ease(v):
    z = np.clip(v, 0.0, 1.0)
    return z * z * z * (10 + z * (-15 + 6 * z))


def glide(t, beats):
    """Timed move, hold and settle. Both velocity and acceleration are
    zero where a move meets a hold, including at the repeat boundary."""
    return sum(amount * ease((t - start) / length) for start, length, amount in beats)


def follow(t, signal, lag, loop=True):
    if loop:
        return np.interp((t - lag) % t[-1], t, signal)
    return np.interp(t - lag, t, signal)


def loose_tracks(t, series, lag=1.0, loop=True):
    """Secondary movement follows the root with a damped recovery.
    Delays are in seconds and remain independent of renderer frame rate."""

    def sample(k, delay):
        return follow(t, series[k], delay * lag, loop)

    def swing(k, delay):
        back = sample(k, delay)
        return 1.44 * back - 0.44 * sample(k, delay * 2.1) - 0.74 * series[k]

    wind = series["Wind"]
    lock = 0.048 * swing("AngleX", 0.156) + 0.021 * swing("AngleZ", 0.12)
    cloth = 0.087 * swing("BodyAngleZ", 0.164) + 0.032 * swing("BodyAngleX", 0.233)
    series.update(
        HairFront=0.042 * swing("AngleX", 0.102) + 0.25 * wind,
        HairSide=lock + 0.32 * sample("Wind", 0.135),
        HairSideTip=0.052 * swing("AngleX", 0.294) + 0.53 * sample("Wind", 0.315),
        HairBack=0.034 * swing("AngleX", 0.22) + 0.32 * sample("Wind", 0.204),
        HairBackTip=0.047 * swing("AngleX", 0.382) + 0.48 * sample("Wind", 0.41),
        Ribbon=cloth + 0.19 * sample("Wind", 0.13),
        RibbonTip=0.127 * swing("BodyAngleZ", 0.29) + 0.45 * sample("Wind", 0.296),
        Veil=0.076 * swing("BodyAngleX", 0.32) + 0.55 * sample("Wind", 0.36),
        PinSwing=0.041 * swing("AngleZ", 0.15) + 0.038 * swing("AngleX", 0.18) + 0.29 * wind,
        Pendant=0.137 * swing("BodyAngleZ", 0.204) + 0.034 * swing("AngleX", 0.101),
        Wing=0.019 * swing("AngleY", 0.11) + 0.256 * sample("Wind", 0.091),
        Sleeve=0.47 * cloth + 0.173 * sample("Wind", 0.244),
    )


def motions(axes, tune=None):
    tune = tune or {}
    lag = tune.get("lag", 1.0)
    pace = tune.get("pace", 1.0)
    curves = {}
    for name, secs in [("Idle", 16), ("Breeze", 8)]:
        t = np.linspace(0, secs, secs * 60 + 1)
        q = t * (2 * np.pi / secs)
        beat = 2 * q if name == "Breeze" else 4 * q
        strong = 1.23 if name == "Breeze" else 0.84
        # Phrases are asymmetric. The gaze finds its mark before the head,
        # the torso follows, then the locks and light cloth settle last.
        if name == "Idle":
            shifts = [
                (0.86, 0.94, 7.28),
                (2.49, 1.12, -8.71),
                (4.175, 1.24, -7.03),
                (6.6, 1.37, 10.37),
                (9.18, 1.03, 3.36),
                (11.84, 1.42, -10.21),
                (14.05, 1.24, 4.94),
            ]
        else:
            shifts = [
                (0.41, 1.29, 11.4),
                (2.34, 1.55, -20.1),
                (5.11, 1.06, 12.55),
                (6.84, 0.94, -3.85),
            ]
        intent = glide(t, shifts)
        eyes = glide(t, [(a - 0.124, max(0.192, b * 0.242), z * 0.0378) for a, b, z in shifts])
        # Soft release toward the lens. The short saccade and the return
        # have different speeds without introducing a high-frequency tremor.
        eyes -= 0.0376 * follow(t, intent, 0.062)

        def sway(delay=0):
            dt = delay * 2 * np.pi / secs
            return strong * (
                0.74 * np.sin(beat - delay * np.pi / 2 - 0.22)
                + 0.19 * np.sin(q - dt + 1.38)
                + 0.07 * np.sin(3 * q - 3 * dt)
            )

        cycle = beat - 0.39 + 0.156 * np.sin(q + 0.3) + 0.083 * np.sin(2 * q - 0.5)
        breath = (
            0.482
            + 0.332 * np.sin(cycle)
            - 0.073 * np.cos(2 * cycle - 0.49)
            + 0.059 * np.sin(q - 0.23)
        )
        wind = strong * (
            0.372 * np.sin(cycle - 0.49)
            + 0.204 * np.cos(q * 3 + 0.041)
            + 0.098 * np.sin(beat * 2 - 0.822)
        )
        wind += (0.095 if name == "Idle" else 0.32) * (
            np.exp(-(((t - 2.41) / 0.81) ** 2)) - np.exp(-(((t - 5.76) / 0.713) ** 2))
        )
        direction = (
            intent
            + 2.24 * np.sin(q + 0.54)
            + 1.955 * np.sin(cycle - 0.68)
            + 0.49 * np.cos(3 * q - 0.21)
        )
        opened = np.ones_like(t)
        other = np.ones_like(t)
        for j, b in enumerate([0.975, 4.19, 4.503, 6.85, 10.49, 13.66, 15.3]):
            if b > secs - 0.29:
                continue
            span = [0.221, 0.17, 0.194, 0.235, 0.211, 0.242, 0.183][j]
            opened *= blink(t, b, span)
            other *= blink(t, b + 0.004 * np.cos(b), span * 0.991)
        lift = (breath - 0.5) * 6.5 + 1.72 * np.sin(q * 3 - 0.71) - 1.46 * np.cos(beat + 0.36)
        body = follow(t, direction, 0.169 * lag)
        sel = dict(
            WeightShift=0.52 * sway(0.31) + 0.021 * body,
            BodySlide=0.26 * sway(0.23),
            BodyAngleX=0.236 * body + 0.75 * sway(0.091),
            BodyAngleY=2.91 * (breath - 0.5) + 0.163 * follow(t, lift, 0.18 * lag),
            BodyAngleZ=1.74 * sway(0.223) - 0.114 * body,
            Shoulder=0.224 * sway(0.171) - 0.014 * body,
            AngleX=direction,
            AngleZ=3.63 * sway(0.278) - 0.248 * follow(t, intent, 0.21 * lag),
            AngleY=lift,
            EyeLOpen=opened * (0.994 + 0.022 * np.sin(beat - 0.2)),
            EyeROpen=other * (0.994 + 0.023 * np.sin(beat - 0.213)),
            EyeBallX=eyes - 0.015 * direction + 0.035 * sway(),
            EyeBallY=-0.021 * lift + 0.079 * np.cos(q * 3 - 1),
            EyeShine=0.143 * np.sin(cycle - 0.124) + 0.32 * eyes,
            IrisSize=0.094 * np.sin(cycle + 0.39) + 0.031 * np.cos(q * 5 + 0.7),
            Breath=breath,
            Rib=0.71 * np.sin(cycle - 0.115),
            Collar=0.39 * np.sin(cycle - 0.269),
            Wind=wind,
            Hem=0.51 * sway(0.687) - 0.124 * np.sin(q * 3 + 0.34),
            TailSway=0.56 * np.sin(q * (2 if secs == 8 else 3) - 0.2) + 0.24 * sway(0.40),
            TailTip=0.52 * np.sin(q * (2 if secs == 8 else 3) - 0.94) + 0.28 * sway(0.73),
            BrowLY=0.085 * np.sin(q * 4) + 0.128 * eyes,
            BrowRY=0.062 * np.sin(q * 4 - 0.27) - 0.18 * eyes,
        )
        loose_tracks(t, sel, lag)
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
            elif "ParamRelax" + side in axes:
                sel["Relax" + side] = 0.18 * sway(0.49) + sg * 0.041 * np.sin(q * 3 - 0.39)
                for i in range(1, 6):
                    sel["Digit" + side + str(i)] = 0.13 * sway(
                        0.409 + 0.074 * i
                    ) + sg * 0.051 * np.cos(q * 3 - 0.186 * i)
        # Resample the loop on the final native 60 Hz clock.
        length = round(secs * 60 / pace)
        scaled = {k: np.interp(np.linspace(0, secs, length + 1), t, v) for k, v in sel.items()}
        curves[name] = motion(axes, length / 60, scaled, True)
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
    beats = [
        (0.18, 0.96, 24.4),
        (1.31, 0.52, -2.36),
        (1.92, 1.28, -46.1),
        (3.34, 0.43, 2.86),
        (3.825, 0.942, 21.2),
    ]
    look = glide(t, beats)
    target = glide(t, [(a - 0.122, b * 0.46, c * 0.026) for a, b, c in beats])
    torso = follow(t, look, 0.14 * lag, False)
    turn = dict(
        AngleX=look,
        AngleZ=-0.213 * follow(t, look, 0.083 * lag, False),
        AngleY=glide(t, [(0.19, 1, 4.4), (1.49, 1.06, -9.22), (3.87, 0.91, 4.82)]),
        BodyAngleX=0.21 * torso,
        BodyAngleZ=0.121 * torso,
        WeightShift=0.0176 * torso,
        Shoulder=0.012 * torso,
        EyeBallX=target - 0.016 * look,
        EyeBallY=-0.003 * look,
        EyeLOpen=blink(t, 2.068, 0.215),
        EyeROpen=blink(t, 2.062, 0.212),
        EyeShine=-0.006 * look,
        Wind=0.117 * np.sin(3 * t) * np.sin(np.pi * t / 4.8) ** 2,
    )
    loose_tracks(t, turn, lag, False)
    for k, y in turn.items():
        if k not in ["EyeROpen", "EyeLOpen"]:
            turn[k] = y * ease((4.8 - t) / 0.614)
    curves["Turn"] = motion(axes, 4.8, turn, False)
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
            MouthWidth=jaw * (0.28 * np.cos(t * 7.97 + 0.15) + 0.061),
            Tongue=jaw * 0.437 * np.sin(14.52 * t),
            MouthX=env * 0.151 * np.sin(2.28 * t - 0.141),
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
            else:
                seq["Relax" + side] = env * (0.18 + 0.51 * np.sin(0.74 * step - 0.821 * sg))
                for i in range(1, 6):
                    seq["Digit" + side + str(i)] = env * (
                        0.092 + 0.441 * np.sin(0.76 * step - 0.583 - 0.234 * i - 0.56 * sg)
                    )
        curves["Wave" if full else "Wrist"] = motion(axes, 3.2, seq, False)
    return curves


def expressions(axes):
    presets = {
        "Smile": dict(EyeLOpen=0, EyeROpen=0, EyeLSmile=1, EyeRSmile=1, Cheek=0.54, MouthForm=0.86),
        "Blush": dict(Cheek=0.96, MouthForm=0.4, EyeLOpen=0.86, EyeROpen=0.86),
        "Curious": dict(EyeLOpen=1.145, EyeROpen=1.145, BrowRY=0.52, BrowLY=0.36, MouthForm=0.17),
        "Focus": dict(
            EyeLOpen=0.81,
            EyeROpen=0.84,
            BrowLY=-0.157,
            BrowRY=-0.096,
            IrisSize=0.156,
            MouthForm=0.226,
        ),
        "Surprise": dict(
            EyeLOpen=1.16,
            EyeROpen=1.16,
            BrowLY=0.692,
            BrowRY=0.67,
            IrisSize=-0.554,
            MouthPucker=0.72,
            MouthForm=-0.079,
        ),
        "Winking": dict(
            EyeROpen=0, EyeRSmile=1, Cheek=0.33, MouthForm=0.59, MouthX=0.238, EyeLOpen=0.967
        ),
        "Smirk": dict(
            EyeLOpen=0.817, EyeROpen=0.924, BrowRY=0.32, MouthForm=0.594, MouthX=-0.41, EyeShine=0.179
        ),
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


def physics(axes, tune=None):
    lag = (tune or {}).get("lag", 1.0)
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
                    Delay=round(float(np.clip(delay * lag**0.42, 0.46, 0.99)), 4),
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
    fabric = [
        ("BodyAngleX", "X", 63, False),
        ("AngleX", "X", 37, False),
        ("BodyAngleZ", "Angle", 100, True),
    ]
    group(
        "Ribbons",
        fabric,
        [("Ribbon", 6.9, 0.789, 1.93, False), ("RibbonTip", 9.2, 0.73, 2.51, False)],
    )
    group("Veil", fabric, [("Veil", 13.36, 0.762, 2.36, False)])
    group("Pendant", fabric, [("Pendant", 5.4, 0.776, 2.21, True)])
    group("Wings", head, [("Wing", 5.6, 0.81, 1.27, False)])
    group("Skirt", fabric, [("Hem", 10.4, 0.734, 1.82, True)])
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


def vtube(stem, title, uid, axes, camera, tune=None):
    steady = (tune or {}).get("steady", 1.0)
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
                Smoothing=max(1, round(smooth * steady)),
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
        connect("笑意", "MouthSmile", "MouthWidth", 0.18, 0.94, -0.023, 0.29, 11)
        connect("嘴角", "MouthSmile", "MouthForm", 0.08, 0.91, -0.6, 1, 9)
    else:
        connect("抬舌", "VoiceI", "Tongue", 0.07, 0.93, -0.049, 0.53, 7)
        connect("元音展唇", "VoiceE", "MouthWidth", 0.05, 0.95, 0, 0.298, 8)
        connect("口播开合", "VoiceVolume", "MouthOpenY", 0.019, 0.79, 0, 0.935, 5)
        for k in "AIUEO":
            connect("元音 " + k, "Voice" + k, "Voice" + k, 0.02, 0.91, 0, 1, 5)
    namespace = uuid.uuid5(uuid.NAMESPACE_URL, "lumimotion/model/" + uid)
    # Keyboard N0 and N9 have no on-screen button. VTS uses -1 for unassigned slots.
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
                Triggers=dict(Trigger1="N" + str(num), Trigger2="", Trigger3="", ScreenButton=num if num else -1),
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
                Triggers=dict(Trigger1="N9", Trigger2="", Trigger3="", ScreenButton=-1),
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
            UseOnScreenHotkeys=False,
            UseKeyboardHotkeys=True,
            SendOnScreenHotkeysToPC=True,
            OnScreenHotkeyAlpha=88,
        ),
        ParameterSettings=settings,
        Hotkeys=hotkeys,
    )


def opening(axes):
    """Eight seconds, one continuous shot. Source plate, spread, rejoin
    and settle into the corner. The camera and layer offsets are separate."""
    t = np.arange(481) / 60.0
    hold = ease((t - 1.21) / 0.317) * (1 - ease((t - 3.952) / 0.392))
    start = ease((t - 0.904) / 0.651)
    land = ease((t - 6.48) / 1.48)
    live = start * (1 - land)
    q = 2 * np.pi * (t - 1.22) / 4.36
    y = glide(
        t,
        [
            (1.27, 0.954, -5.7),
            (3.29, 1.14, -11.2),
            (4.541, 1.068, 30.94),
            (5.809, 0.985, -16.78),
            (6.963, 0.872, 2.74),
        ],
    )
    seq = dict(
        AngleX=y,
        AngleY=glide(
            t,
            [
                (1.18, 0.79, -4.3),
                (3.607, 0.866, 9.2),
                (4.82, 1.04, -8.81),
                (5.77, 0.739, 7.7),
                (6.45, 1.461, -3.79),
            ],
        ),
        AngleZ=glide(
            t, [(1.89, 0.94, -3.42), (3.3, 0.941, 8.07), (4.911, 1.204, -12.46), (6.281, 1.484, 7.81)]
        ),
        EyeBallX=glide(
            t,
            [
                (3.826, 0.414, -0.323),
                (4.294, 0.412, 0.854),
                (4.829, 0.77, -0.741),
                (5.724, 0.431, 0.238),
                (6.744, 0.711, -0.028),
            ],
        ),
        EyeBallY=live * (0.071 * np.sin(q - 0.941) - 0.039 * np.sin(q * 2 - 0.171)),
        EyeShine=0.237 * live * np.cos(q * 1.3 + 0.07),
        EyeLOpen=(1 - hold) * (1 - 0.049 * np.exp(-(((t - 5.97) / 0.272) ** 2))),
        EyeROpen=(1 - hold) * (1 - ease((t - 5.682) / 0.139) * (1 - ease((t - 6.123) / 0.271))),
        EyeRSmile=ease((t - 5.56) / 0.253) * (1 - ease((t - 6.14) / 0.402)),
        BrowRY=0.263 * live * np.sin(q * 0.92 + 0.317),
        BrowLY=0.193 * live * np.sin(q * 0.92 + 0.456),
        Cheek=live * (0.206 + 0.274 * np.exp(-(((t - 5.971) / 0.551) ** 2))),
        IrisSize=0.127 * live * np.cos(q + 0.171),
        Catchlight=1 - 0.083 * live * np.cos(q) ** 2,
        MouthForm=live * (0.31 + 0.535 * np.exp(-(((t - 6.093) / 0.63) ** 2))),
        MouthWidth=live * 0.092 * np.sin(q - 0.3),
        MouthX=0.092 * live * np.cos(q * 1.03),
        WeightShift=0.37 * live * np.sin(q - 0.81),
        BodySlide=0.137 * live * np.cos(q - 0.821),
        BodyAngleX=follow(t, y, 0.167, False) * 0.177,
        BodyAngleZ=2.149 * live * np.sin(q - 0.432),
        BodyAngleY=1.04 * live * np.cos(q - 0.319),
        Shoulder=0.171 * live * np.cos(q - 0.146),
        Rib=0.579 * live * np.sin(q - 0.116),
        Collar=0.342 * live * np.sin(q - 0.286),
        Wind=live * (0.368 * np.sin(q - 0.389) + 0.133 * np.sin(2 * q - 0.662)),
        Hem=0.39 * live * np.sin(q - 0.69),
    )
    loose_tracks(t, seq, 1.0, False)
    seq.update(
        Butterfly=seq["Wing"],
        HairLooseR=0.764 * seq["HairSideTip"],
        HairLooseL=0.724 * seq["HairSideTip"],
        Flutter=live * (0.163 + 0.129 * np.cos(q * 2 - 0.31)),
        Strays=0.56 * seq["HairSide"],
        Loose=0.67 * seq["HairBack"],
        Halo=0.47 * seq["Wind"],
        WindTip=follow(t, seq["Wind"], 0.32, False),
        Chiffon=0.77 * seq["Veil"],
        Tassel=0.65 * seq["RibbonTip"],
    )
    rest = axes["ParamBreath"].initial if "ParamBreath" in axes else 0.0
    seq["Breath"] = rest + (0.492 + 0.344 * np.sin(q) - 0.047 * np.cos(2 * q) - rest) * live
    # The last frame is exactly at rest for the following presentation.
    final = ease((8 - t) / 0.317)
    for key, vals in list(seq.items()):
        if "Param" + key in axes:
            neutral = axes["Param" + key].initial
            seq[key] = neutral + (vals - neutral) * final
    return motion(axes, 8, seq, False)
