#!/usr/bin/env python3
"""Draws the README banners (needs Pillow and Arial)."""
import pathlib

from PIL import Image, ImageDraw, ImageFont

OUT = pathlib.Path(__file__).resolve().parent.parent / 'docs' / 'brand'
RED, SLATE, WHITE = '#e4002b', '#1f2229', '#ffffff'


def icon(size):
    s, k = 1024, 23
    im = Image.new('RGBA', (s, s))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), 230, fill=SLATE)

    def p(x, y):  # icon.svg (32 units) -> centred on the tile
        return 512 + (x - 16) * k, 512 + (y - 16.5) * k
    w = 2 * k
    d.rounded_rectangle((*p(2, 5), *p(30, 24)), 3.5 * k, outline=WHITE, width=w)
    d.line((*p(16, 23.5), *p(16, 27)), fill=WHITE, width=w)
    d.line((*p(11, 27), *p(21, 27)), fill=WHITE, width=w)
    for x in (11, 21):
        cx, cy = p(x, 27)
        d.ellipse((cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2), fill=WHITE)
    d.ellipse((*p(11.8, 10.3), *p(20.2, 18.7)), fill=RED)
    box = (*p(7.5, 6), *p(24.5, 23))
    for a, b in ((140, 220), (-40, 40)):
        d.arc(box, a, b, fill=WHITE, width=w)
    return im.resize((size, size), Image.LANCZOS)


def banner(name, bg, fg, muted):
    im = Image.new('RGB', (1280, 320), bg)
    ic = icon(156)
    im.paste(ic, (82, 82), ic)
    d = ImageDraw.Draw(im)
    d.text((286, 86), 'OBS-Web', fill=fg, font=ImageFont.truetype('arialbd.ttf', 64))
    d.text((288, 172), 'The full OBS Studio in your browser. NDI® routing in a Proxmox container.',
           fill=muted, font=ImageFont.truetype('arial.ttf', 23))
    im.save(OUT / name)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    banner('banner-dark-1280x320.png', '#16181d', '#f3f4f6', '#9aa0a9')
    banner('banner-light-1280x320.png', '#f5f5f6', '#16181d', '#5f656f')
