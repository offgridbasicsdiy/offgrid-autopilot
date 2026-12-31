"""1280x720 thumbnail in the channel's look: three photos side by side, big white headline with black
stroke, amber badges (same design as the hand-made Series 1/2 thumbnails)."""
import os

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

from .config import font_path

W, H = 1280, 720


def _panel(path, w, h, fallback_color):
    if path and os.path.exists(path):
        im = Image.open(path).convert("RGB"); s = max(w / im.width, h / im.height)
        im = im.resize((round(im.width * s) + 1, round(im.height * s) + 1), Image.LANCZOS)
        l = (im.width - w) // 2; t = (im.height - h) // 2
        im = im.crop((l, t, l + w, t + h))
        return ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.15)).enhance(1.08)
    return Image.new("RGB", (w, h), fallback_color)


def make_thumbnail(script, photos, out_path):
    B = font_path(True)
    ways = []
    for sc in script["scenes"]:
        if sc["template"] == "three_ways_map":
            ways = sc["params"]["ways"]; break
    cw = W // 3
    im = Image.new("RGB", (W, H))
    fills = [(70, 90, 110), (90, 70, 60), (60, 90, 70)]
    for k in range(3):
        q = ways[k]["photo_query"] if k < len(ways) else None
        info = photos.get(q) if q else None
        im.paste(_panel(info["path"] if info else None, cw, H, fills[k]), (k * cw, 0))
    im = im.convert("RGBA"); g = Image.new("RGBA", (W, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(g)
    for y in range(260): gd.line([(0, y), (W, y)], fill=(0, 0, 0, int(200 * (1 - y / 260))))
    for y in range(420, H): gd.line([(0, y), (W, y)], fill=(0, 0, 0, int(180 * (y - 420) / 300)))
    im = Image.alpha_composite(im, g); d = ImageDraw.Draw(im)
    for k in (1, 2): d.rectangle((k * cw - 4, 0, k * cw + 4, H), fill=(20, 20, 20))
    head = script.get("thumbnail_text") or "WHICH ONE?"
    size = 132
    while d.textlength(head, font=ImageFont.truetype(B, size)) > W - 80 and size > 60: size -= 4
    d.text((640, 100), head, font=ImageFont.truetype(B, size), fill=(255, 255, 255), stroke_width=11, stroke_fill=(0, 0, 0), anchor="mm")
    topic = (script.get("thumb_topic") or script.get("title", "")).split(":")[0].upper()[:34]
    tsz = 44
    while d.textlength(topic, font=ImageFont.truetype(B, tsz)) > W - 80 and tsz > 24: tsz -= 2
    d.text((640, 210), topic, font=ImageFont.truetype(B, tsz), fill=(244, 185, 66), stroke_width=6, stroke_fill=(0, 0, 0), anchor="mm")

    def badge(x, y, s, size, fill=(244, 185, 66), tc=(20, 20, 20)):
        ft = ImageFont.truetype(B, size)
        while d.textlength(s, font=ft) > cw - 70 and size > 20: size -= 2; ft = ImageFont.truetype(B, size)
        l, t, r, b = d.textbbox((x, y), s, font=ft, anchor="mm")
        d.rounded_rectangle((l - 22, t - 16, r + 22, b + 16), 20, fill=fill, outline=(0, 0, 0), width=6)
        d.text((x, y), s, font=ft, fill=tc, anchor="mm")
    badges = script.get("thumbnail_badges") or [w.get("cost", "") for w in ways]
    for k in range(3):
        cx = k * cw + cw // 2
        if k < len(ways): badge(cx, 532, ways[k]["name"].upper(), 34, fill=(255, 255, 255))
        if k < len(badges) and badges[k]: badge(cx, 630, badges[k], 66)
    im.convert("RGB").save(out_path, quality=92)
    return out_path
