#!/usr/bin/env python3
"""차트 작업대의 종목 로고를 한 장으로 모아요. 종목이 새로 들어왔을 때만 손으로 돌려요.

쓰는 법
  mkdir -p /tmp/logo && cd /tmp/logo && npm pack us-stock-logos@1.0.1 && tar xzf us-stock-logos-*.tgz
  python3 scripts/bench_logos.py /tmp/logo/package          (Pillow가 필요해요)

- 어디서: npm의 us-stock-logos (MIT). 로고와 상표의 권리는 각 회사에 있고, 여기서는 어느 종목인지 알아보는 데만 써요.
- 무엇을: app/bench/logo/logos.webp(48픽셀 칸을 가로 COLS개씩 이은 그림), app/bench/logo/list.js(칸 순서대로 적은 티커), app/bench/logo/LICENSE.txt
- 지수, 금리, 원자재의 그림과 로고가 없는 종목의 글자 표시는 app/bench/app/list.js가 그려요.
"""
import json
import math
import os
import shutil
import sys

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "bench")
CELL, COLS, BIG = 48, 24, 192
# 같은 회사의 다른 주식과, 운용사 로고를 쓰는 ETF
SAME = {"GOOGL": "GOOG", "FOXA": "FOX", "NWSA": "NWS", "QQQ": "IVZ", "RSP": "IVZ", **{t: "BLK" for t in ("IWM", "IGV", "HYG", "IEF")},
        **{t: "STT" for t in ("SPY", "KRE", "XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY")}}


def coin(path):
    """로고 하나를 동그라미에 맞춰요. 네 귀가 칠해진 네모는 그 색으로 채우고, 나머지는 흰 바탕(로고가 희면 어두운 바탕)에 넣어요"""
    im = Image.open(path).convert("RGBA")
    box = im.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
    if not box:
        return None
    im = im.crop(box)
    w, h = im.size
    px = im.load()
    pts = [(x, y, px[x, y]) for y in range(h) for x in range(w)]
    solid = [q for q in pts if q[2][3] > 200]
    if not solid:
        return None
    ear = [px[x, y] for x, y in ((1, 1), (w - 2, 1), (1, h - 2), (w - 2, h - 2))] if min(w, h) > 4 else []
    square = ear and all(c[3] > 240 for c in ear) and max(max(abs(a[k] - b[k]) for k in range(3)) for a in ear for b in ear) < 26 and .8 < w / h < 1.25
    R, cx, cy = BIG / 2, (w - 1) / 2, (h - 1) / 2
    if square:
        bg, r = tuple(ear[0][:3]), max(w, h) / 2 * 1.1
    else:
        far = max(math.hypot(x - cx, y - cy) for x, y, c in pts if c[3] > 60)
        disc = sum(1 for x, y, c in solid if math.hypot(x - cx, y - cy) <= min(w, h) / 2) / max(1, math.pi * min(w, h) ** 2 / 4)
        round_ = disc > .97 and .94 < w / h < 1.06 and far < max(w, h) / 2 * 1.06
        dim = sum(1 for _, _, c in solid if min(c[:3]) < 205) / len(solid)
        bg = (255, 255, 255) if dim > .02 else (24, 29, 40)      # 온통 흰 로고만 어두운 바탕에 놓아요
        r = far if round_ else far / .9
    k = R / r
    im = im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
    if square:                              # 무늬가 뚫려 있는 네모는 뒤가 희어야 보여요
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
    out = Image.new("RGBA", (BIG, BIG), bg + (255,))
    x, y = (BIG - im.width) // 2, (BIG - im.height) // 2
    if x < 0 or y < 0:                      # 동그라미 밖으로 나간 귀는 잘라요
        a, b = max(0, -x), max(0, -y)
        im = im.crop((a, b, a + min(BIG, im.width), b + min(BIG, im.height)))
        x, y = max(0, x), max(0, y)
    out.alpha_composite(im, (x, y))
    if bg[0] < 30 and not square:
        print("  어두운 바탕:", os.path.basename(path))
    return out.convert("RGB").resize((CELL, CELL), Image.LANCZOS)


def main(src):
    stocks = json.load(open(os.path.join(ROOT, "data", "stocks.json"), encoding="utf-8"))
    names, cells, none = [], [], []
    for s in stocks:
        t = s["t"]
        if s.get("x"):                      # 살 수 없는 지표는 같은 이름의 회사 로고가 붙지 않게 건너뛰어요
            continue
        p = os.path.join(src, "dist", "png", SAME.get(t, t) + ".png")
        c = coin(p) if os.path.exists(p) else None
        if c:
            names.append(t)
            cells.append(c)
        else:
            none.append(t)
    rows = -(-len(cells) // COLS)
    sheet = Image.new("RGB", (COLS * CELL, rows * CELL), "white")
    for k, c in enumerate(cells):
        sheet.paste(c, (k % COLS * CELL, k // COLS * CELL))
    out = os.path.join(ROOT, "logo")
    os.makedirs(out, exist_ok=True)
    sheet.save(os.path.join(out, "logos.webp"), quality=82, method=6)
    with open(os.path.join(out, "list.js"), "w", encoding="utf-8", newline="\n") as f:
        f.write("// scripts/bench_logos.py가 만든 파일이에요. logos.webp의 칸 순서대로 적은 티커예요.\nconst LOGO = { cols: %d, rows: %d, t: '%s'.split(' ') };\n" % (COLS, rows, " ".join(names)))
    shutil.copyfile(os.path.join(src, "LICENSE"), os.path.join(out, "LICENSE.txt"))
    print(f"로고 {len(names)}개, 없는 종목 {len(none)}개: {' '.join(none)}")


if __name__ == "__main__":
    main(sys.argv[1])
