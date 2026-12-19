#!/usr/bin/env python3
"""Frames with a labelled coordinate grid (full-resolution pixel coordinates), side by side.

  grid.py <video> <t> [<t> ...] [--out grid.jpg] [--scale 0.5] [--step 100] [--crop x,y,w,h]
"""
import argparse, subprocess, io
from PIL import Image, ImageDraw, ImageFont

from _font import label_font

FONT = label_font(18)


def frame(video, t):
    png = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", video, "-frames:v", "1", "-f", "image2pipe",
                          "-vcodec", "png", "-"], capture_output=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("times", nargs="+", type=float)
    ap.add_argument("--out", default="grid.jpg"); ap.add_argument("--scale", type=float, default=0.5)
    ap.add_argument("--step", type=int, default=100); ap.add_argument("--crop")
    a = ap.parse_args()
    tiles = []
    for t in a.times:
        im = frame(a.video, t)
        ox = oy = 0
        if a.crop:
            x, y, w, h = map(int, a.crop.split(","))
            im = im.crop((x, y, x + w, y + h)); ox, oy = x, y
        W, H = im.size
        im = im.resize((int(W * a.scale), int(H * a.scale)), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        for gx in range((ox // a.step + 1) * a.step, ox + W, a.step):
            X = (gx - ox) * a.scale
            d.line([(X, 0), (X, im.height)], fill=(0, 255, 255) if gx % 500 else (255, 0, 255), width=1)
            d.text((X + 2, 2), str(gx), fill=(255, 255, 0), font=FONT, stroke_width=2, stroke_fill=(0, 0, 0))
        for gy in range((oy // a.step + 1) * a.step, oy + H, a.step):
            Y = (gy - oy) * a.scale
            d.line([(0, Y), (im.width, Y)], fill=(0, 255, 255) if gy % 500 else (255, 0, 255), width=1)
            d.text((2, Y + 2), str(gy), fill=(255, 255, 0), font=FONT, stroke_width=2, stroke_fill=(0, 0, 0))
        d.rectangle([0, im.height - 26, 110, im.height], fill=(0, 0, 0))
        d.text((4, im.height - 24), f"t={t:.2f}s", fill=(255, 255, 255), font=FONT)
        tiles.append(im)
    out = Image.new("RGB", (sum(t.width for t in tiles) + 6 * (len(tiles) - 1), max(t.height for t in tiles)), "white")
    x = 0
    for t in tiles:
        out.paste(t, (x, 0)); x += t.width + 6
    out.save(a.out, quality=90)
    print(a.out, out.size)


if __name__ == "__main__":
    main()
