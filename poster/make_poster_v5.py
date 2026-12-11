#!/usr/bin/env python3
"""
小红书酒店海报生成器 v5（1080x1440 竖版）
= v3 的字体+版式（站酷快乐体、金色价格、标签套餐、日期胶囊、品牌条）
+ 参考「星野旅行」：照片明亮不压黑、彩色信息面板（非黑色）

用法:
    python3 make_poster_v5.py --bg 背景图 --out 输出图 --data data.json --theme blue

data.json 字段同 v3:
{
  "city": "佛山", "hotel": "顺德碧桂园度假村", "price": 658,
  "price_suffix": "起", "nights": "2天1晚",
  "points": ["双人自助早餐", "长鹿门票"],
  "package": [["住宿", "高级双床房1晚"], ["早餐", "2大1小自助早餐"]],
  "buy_date": "即日起-10.05", "use_date": "10.01-10.05"
}
theme: blue / deepblue / green / purple，或 #RRGGBB
"""
import argparse
import os
import json
import sys
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1440
THEMES = {
    "blue": (49, 69, 110),       # 参考图1 深蓝
    "deepblue": (46, 90, 172),   # 参考图2 亮蓝
    "green": (47, 107, 79),      # 参考图3 森林绿
    "purple": (90, 70, 130),
}
NAVY = (10, 23, 43)          # 兼容旧字段，实际用 THEME
GOLD = (233, 196, 92)        # 价格/标签金色
WHITE = (255, 255, 255)
MUTED = (178, 186, 199)      # 次要文字灰白
THEME = THEMES["blue"]       # 默认，会被 --theme 覆盖

ZCOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "ZCOOLKuaiLe-Regular.ttf")
NOTO_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def F(path, size, index=0):
    return ImageFont.truetype(path, size, index=index)


def fit_font(path, text, max_width, start, minimum=18, index=0):
    """按最大宽度自动缩小字号，返回字体对象。"""
    size = start
    while size > minimum:
        f = F(path, size, index)
        bb = f.getbbox(text)
        if bb[2] - bb[0] <= max_width:
            return f, size
        size -= 2
    f = F(path, minimum, index)
    return f, minimum


def text_w(f, text):
    bb = f.getbbox(text)
    return bb[2] - bb[0]


def text_h(f, text):
    bb = f.getbbox(text)
    return bb[3] - bb[1]


def draw_center(draw, cx, y, text, font, fill):
    bb = font.getbbox(text)
    w = bb[2] - bb[0]
    draw.text((cx - w / 2 - bb[0], y), text, font=font, fill=fill)


def load_bg(path):
    """背景图：铺满上半部(1080x720)，轻微渐隐到主题色（保持照片明亮）。"""
    img = Image.open(path).convert("RGB")
    # cover 1080x720，居中裁剪
    target_ratio = 1080 / 720
    r = img.width / img.height
    if r > target_ratio:
        nh = 720
        nw = int(720 * r)
    else:
        nw = 1080
        nh = int(1080 / r)
    img = img.resize((nw, nh), Image.LANCZOS)
    x0 = (nw - 1080) // 2
    y0 = max(0, (nh - 720) // 2)
    img = img.crop((x0, y0, x0 + 1080, y0 + 720))

    canvas = Image.new("RGB", (W, H), THEME)
    canvas.paste(img, (0, 0))

    # 轻渐隐：y=560 -> 720 从透明到主题色（比 v3 更靠下、更轻，照片保持明亮）
    overlay = Image.new("RGB", (W, H), THEME)
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    fade_top, fade_bottom = 560, 720
    for y in range(fade_top, fade_bottom):
        a = int(255 * (y - fade_top) / (fade_bottom - fade_top))
        md.line([(0, y), (W, y)], fill=a)
    md.rectangle([0, fade_bottom, W, H], fill=255)
    canvas = Image.composite(overlay, canvas, mask)
    return canvas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bg", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--theme", default="blue")
    a = ap.parse_args()
    d = json.load(open(a.data, encoding="utf-8"))
    global THEME
    th = a.theme
    if th.startswith("#"):
        THEME = tuple(int(th[i:i+2], 16) for i in (1, 3, 5))
    else:
        THEME = THEMES.get(th, THEMES["blue"])

    city = d.get("city", "")
    hotel = d.get("hotel", "")
    price = d.get("price", "")
    price_suffix = d.get("price_suffix", "起")
    nights = d.get("nights", "")
    points = d.get("points", [])
    package = d.get("package", [])
    buy_date = d.get("buy_date", "")
    use_date = d.get("use_date", "")

    img = load_bg(a.bg)
    dr = ImageDraw.Draw(img, "RGBA")

    M = 60                      # 左右边距
    content_w = W - 2 * M       # 960

    # ---------- 1. 酒店名（含城市前缀）超大白字 ----------
    name_text = f"{city}·{hotel}" if city else hotel
    name_font, _ = fit_font(ZCOOL, name_text, content_w, 112, 54)
    name_y = 745
    draw_center(dr, W / 2, name_y, name_text, name_font, WHITE)
    name_bottom = name_y + text_h(name_font, name_text)

    # ---------- 2. 细分隔线 ----------
    line_y = name_bottom + 22
    dr.line([(M, line_y), (W - M, line_y)], fill=(255, 255, 255, 110), width=2)

    # ---------- 3. 卖点一行（+ 连接）----------
    pts_text = "+".join(points)
    pts_font, pts_size = fit_font(ZCOOL, pts_text, content_w, 46, 30)
    pts_lines = [pts_text]
    if pts_size <= 30 and text_w(pts_font, pts_text) > content_w:
        # 兜底：按 + 切成两行
        parts = points
        mid = (len(parts) + 1) // 2
        pts_lines = ["+".join(parts[:mid]), "+".join(parts[mid:])]
        pts_font, _ = fit_font(ZCOOL, pts_lines[0], content_w, 46, 30)
    pts_y = line_y + 26
    for ln in pts_lines:
        draw_center(dr, W / 2, pts_y, ln, pts_font, WHITE)
        pts_y += text_h(pts_font, ln) + 10

    # ---------- 4/5/6. 下半区：左列 + 右列面板 ----------
    # 左下区域（价格→品牌条）整体上移 LIFT px，右面板同步上移保持底部对齐
    LIFT = 36
    zone_top = 985 - LIFT
    zone_bottom = H - 36          # 1404
    left_x0, left_x1 = M, 500
    panel_x0, panel_x1 = 548, W - M

    # ----- 左列：价格区 -----
    y = zone_top
    # ¥价格金色大字（Noto Sans CJK Bold）+ 起
    price_text = f"¥{price}"
    pf, _ = fit_font(NOTO_BOLD, price_text, 330, 100, 60)
    suf_f = F(ZCOOL, 48)
    pw = text_w(pf, price_text)
    sw = text_w(suf_f, price_suffix)
    total_pw = pw + 12 + sw
    px = left_x0 + (left_x1 - left_x0 - total_pw) / 2
    # 基线对齐：大字基线 y+ascent
    asc = pf.getmetrics()[0]
    dr.text((px, y), price_text, font=pf, fill=GOLD)
    dr.text((px + pw + 12, y + asc - suf_f.getmetrics()[0] - 6),
            price_suffix, font=suf_f, fill=WHITE)
    y += asc + 8

    # RMB 元/套 小字
    rmb_f = F(ZCOOL, 24)
    dr.text((left_x0 + 8, y), "RMB 元/套", font=rmb_f, fill=MUTED)
    y += text_h(rmb_f, "RMB 元/套") + 10

    # 分隔线
    dr.line([(left_x0, y), (left_x1, y)], fill=(255, 255, 255, 90), width=2)
    y += 14

    # 2天1晚 大字
    nn_f, _ = fit_font(ZCOOL, nights, left_x1 - left_x0, 56, 36)
    dr.text((left_x0 + 4, y), nights, font=nn_f, fill=WHITE)
    y += text_h(nn_f, nights) + 18
    price_block_bottom = y

    # ----- 双段式胶囊 x2 -----
    cap_h = 50
    cap_gap = 10
    for label, value in (("抢购日期", buy_date), ("使用日期", use_date)):
        lab_f = F(ZCOOL, 28)
        lw = text_w(lab_f, label) + 36
        # 白底标签
        dr.rounded_rectangle([left_x0, y, left_x0 + lw, y + cap_h],
                             radius=cap_h // 2, fill=WHITE)
        bb = lab_f.getbbox(label)
        dr.text((left_x0 + 20 - bb[0], y + (cap_h - (bb[3] - bb[1])) / 2 - bb[1]),
                label, font=lab_f, fill=THEME)
        # 描边值胶囊
        vx0 = left_x0 + lw + 12
        val_f, _ = fit_font(ZCOOL, value, left_x1 - vx0 - 28, 28, 18)
        vw = text_w(val_f, value) + 32
        vw = min(vw, left_x1 - vx0)
        dr.rounded_rectangle([vx0, y, vx0 + vw, y + cap_h],
                             radius=cap_h // 2, outline=WHITE, width=2)
        vbb = val_f.getbbox(value)
        dr.text((vx0 + (vw - (vbb[2] - vbb[0])) / 2 - vbb[0],
                 y + (cap_h - (vbb[3] - vbb[1])) / 2 - vbb[1]),
                value, font=val_f, fill=WHITE)
        y += cap_h + cap_gap

    # ----- 品牌条（描边胶囊，三角符号）：与使用日期胶囊留出呼吸感 -----
    brand_h = 50
    brand_y = y + 18 - cap_gap  # y已含最后一份cap_gap，补到18px间距
    brand_text = "GoGo周边游"
    bf = F(ZCOOL, 32)
    btw = text_w(bf, brand_text)
    tri_n, tri_s, tri_gap = 3, 16, 10
    tris_w = tri_n * (tri_s + tri_gap)
    inner_w = tris_w + 24 + btw + 24 + tris_w
    bx0 = left_x0 + (left_x1 - left_x0 - inner_w) / 2 - 28
    bx1 = bx0 + inner_w + 56
    dr.rounded_rectangle([bx0, brand_y, bx1, brand_y + brand_h],
                         radius=brand_h // 2, outline=WHITE, width=2)
    # 左三角 ▷▷▷
    tx = bx0 + 28
    tcy = brand_y + brand_h / 2
    for _ in range(tri_n):
        dr.polygon([(tx, tcy - 11), (tx, tcy + 11), (tx + tri_s, tcy)],
                   fill=WHITE)
        tx += tri_s + tri_gap
    # 文字
    bbb = bf.getbbox(brand_text)
    dr.text((tx + 14 - bbb[0],
             brand_y + (brand_h - (bbb[3] - bbb[1])) / 2 - bbb[1]),
            brand_text, font=bf, fill=WHITE)
    # 右三角 ◁◁◁
    tx = tx + 14 + btw + 14
    for _ in range(tri_n):
        dr.polygon([(tx + tri_s, tcy - 11), (tx + tri_s, tcy + 11), (tx, tcy)],
                   fill=WHITE)
        tx += tri_s + tri_gap

    # ----- 右列：深色半透明面板（底部与品牌条底部对齐） -----
    panel_top = zone_top - 6
    panel_bottom = brand_y + brand_h
    dr.rounded_rectangle([panel_x0, panel_top, panel_x1, panel_bottom],
                         radius=26, fill=(THEME[0]//2, THEME[1]//2, THEME[2]//2, 200))
    # 描边
    dr.rounded_rectangle([panel_x0, panel_top, panel_x1, panel_bottom],
                         radius=26, outline=(255, 255, 255, 70), width=2)

    n = max(1, len(package))
    inner_pad = 28
    row_h = (panel_bottom - panel_top - 2 * inner_pad) / n
    for i, (lab, val) in enumerate(package):
        ry = panel_top + inner_pad + i * row_h
        # 金色标签
        tag_f = F(ZCOOL, 30)
        tw = text_w(tag_f, lab) + 30
        th = 46
        tx0 = panel_x0 + 26
        tcy2 = ry + row_h / 2
        dr.rounded_rectangle([tx0, tcy2 - th / 2, tx0 + tw, tcy2 + th / 2],
                             radius=th // 2, fill=GOLD)
        tbb = tag_f.getbbox(lab)
        dr.text((tx0 + 15 - tbb[0], tcy2 - (tbb[3] - tbb[1]) / 2 - tbb[1]),
                lab, font=tag_f, fill=THEME)
        # 值（白色，可换行）
        val_x = tx0 + tw + 16
        val_w = panel_x1 - 26 - val_x
        vf, _ = fit_font(ZCOOL, val, val_w, 32, 20)
        vbb = vf.getbbox(val)
        vlines = [val]
        if vbb[2] - vbb[0] > val_w:
            # 简单按字数折行
            chars = len(val)
            per = max(1, int(chars * val_w / (vbb[2] - vbb[0])))
            vlines = [val[j:j + per] for j in range(0, chars, per)][:2]
        lh = (vbb[3] - vbb[1]) + 8
        vy = tcy2 - len(vlines) * lh / 2
        for ln in vlines:
            lbb = vf.getbbox(ln)
            dr.text((val_x - lbb[0], vy - lbb[1]), ln, font=vf, fill=WHITE)
            vy += lh
        # 行分隔线（最后一行除外）
        if i < n - 1:
            sy = ry + row_h
            dr.line([(panel_x0 + 26, sy), (panel_x1 - 26, sy)],
                    fill=(255, 255, 255, 45), width=1)

    img.save(a.out, quality=92)
    print("saved:", a.out)


if __name__ == "__main__":
    main()
