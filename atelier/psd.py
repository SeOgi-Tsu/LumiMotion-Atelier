"""Standalone 8-bit layered PSD writer for the automatic layer stack. Pillow + standard library. No network."""

import struct
from pathlib import Path

from PIL import Image, ImageChops


def be(fmt, *v):
    return struct.pack(">" + fmt, *v)


def block(data):
    return be("I", len(data)) + data


def padded(data, to):
    return data + bytes((-len(data)) % to)


def save_psd(stack, out):
    # Cubism clips by mesh index, PSD clips to the nearest unclipped
    # layer below it. Group children explicitly without changing model order.
    children = {}
    for layer in stack.data:
        if layer.mask:
            children.setdefault(layer.mask, []).append(layer)
    layers = []
    for layer in stack.data:
        if not layer.mask:
            layers.append(layer)
            layers.extend(children.pop(layer.id, []))
    if children:
        raise ValueError("Invalid or nested PSD clipping parent")
    size = (stack.w, stack.h)
    merged = Image.new("RGBA", size)
    rec = bytearray(be("h", -len(layers)))
    planes = bytearray()
    for index, layer in enumerate(layers, 1):
        item = layer.record()
        item["visible"] = layer.role not in ("mouth", "teeth", "tongue", "lid", "happy", "blush")
        opacity = 148 if layer.role == "shade" else 255
        item["clipBy"] = layer.mask
        code = item["id"]
        title = item["name"] + "  /  " + code
        l, t, w, h = item["bounds"]
        im = Image.fromarray(layer.pixels)
        if im.size != (w, h):
            raise ValueError(f"Resize {code} to {w}x{h} before rebuilding.")
        mask = bool(item["clipBy"])
        # Preserve hidden blink/mouth artwork as actual layers.
        rec += be("4iH", t, l, t + h, l + w, 4)
        for ch, plane in zip((-1, 0, 1, 2), "ARGB"):
            raw = im.getchannel(plane).tobytes()
            rec += be("hI", ch, len(raw) + 2)
            planes += be("H", 0) + raw
        rec += b"8BIMnorm" + be("4B", opacity, int(mask), 0 if item["visible"] else 2, 0)
        name = code.encode("ascii")
        utf = title.encode("utf-16-be")
        extra = (
            bytes(8)
            + padded(bytes([len(name)]) + name, 4)
            + b"8BIMluni"
            + block(be("I", len(utf) // 2) + utf)
            + b"8BIMlyid"
            + block(be("I", index))
        )
        rec += block(extra)
        if not mask:
            base = Image.new("L", size)
            base.paste(im.getchannel("A"), (l, t))
        if item["visible"]:
            if mask:
                im.putalpha(ImageChops.multiply(im.getchannel("A"), base.crop((l, t, l + w, t + h))))
            if opacity != 255:
                im.putalpha(im.getchannel("A").point(lambda a: round(a * opacity / 255)))
            merged.alpha_composite(im, (l, t))
    section = block(padded(rec + planes, 2)) + bytes(4)
    # The compatibility composite uses a white matte; layer pixels remain straight.
    matte = Image.new("RGB", size, "white")
    matte.paste(merged, (0, 0), merged.getchannel("A"))
    with Path(out).open("wb") as f:
        f.write(b"8BPS" + be("H6xHIIHH", 1, 4, size[1], size[0], 8, 3) + bytes(8))
        f.write(block(section))
        f.write(be("H", 0))
        for plane in matte.split() + (merged.getchannel("A"),):
            f.write(plane.tobytes())
