"""Issue #17834 e2e on the remote page: touch mode, virtual mouse shown, landscape.

  scenario.py <variant> <out dir> <dpr>

The Linux peer's screen is covered by e2e/server/clicks.py, which logs every button press with its
time. A tap "arrived" when a press was logged between that tap and the next touch.

  1. a control tap away from the mouse
  2. expand the shrunk virtual mouse (tap it) and drag it by its body: dragging the big mouse is
     what registers the area it blocks
  3. tap right of the big mouse
  4. shrink the mouse with its close button and drag the small mouse away
  5. tap a grid of points over the place the big mouse left
  6. expand the mouse where it is now, drag it, leave it alone until it shrinks by itself (7 s), and
     tap a row of points across the place it left

Layout of the mouse, from floating_mouse.dart at scale 1, in dp from the widget's top left corner:
the widget is 112 x 138, the body 80 x 120 at (14, 18), the close button's disc 14 across with its
centre at (103, 9), the drag area the lower 64 dp of the body. Shrinking moves the widget by (84, 12)
and scales it to 0.3: the small body is 24 x 36.
"""
import os
import subprocess
import sys
import time
import traceback

from PIL import Image, ImageChops, ImageDraw, ImageFilter

V, OUT, DPR = sys.argv[1], sys.argv[2], float(sys.argv[3])
PAUSE = 1.2
GREY = 158  # Colors.grey, the close button's disc
BLUE = (47, 109, 181)  # the background clicks.py paints on the peer
TOUCHES = []  # (label, x px, y px, time)


def run(*a):
    return subprocess.run(a, capture_output=True)


def result(k, v):
    line = f"RESULT {V}_{k} = {v}"
    print(line, flush=True)
    with open(os.path.join(OUT, "results.txt"), "a") as f:
        f.write(line + "\n")


def shot(name):
    p = os.path.join(OUT, "shots", f"{V}-{name}.png")
    with open(p, "wb") as f:
        f.write(run("adb", "exec-out", "screencap", "-p").stdout)
    return Image.open(p).convert("RGB")


def tap(label, x, y, pause=PAUSE):
    TOUCHES.append((label, round(x), round(y), time.time()))
    run("adb", "shell", "input", "tap", str(round(x)), str(round(y)))
    time.sleep(pause)


def drag(label, x, y, dx, dy, ms):
    TOUCHES.append((label, round(x), round(y), time.time()))
    run("adb", "shell", "input", "swipe", *(str(round(v)) for v in (x, y, x + dx, y + dy)), str(ms))
    time.sleep(0.4)


def clicks():
    out = run("docker", "exec", "srv", "cat", "/tmp/clicks.log").stdout.decode()
    rows = (line.split() for line in out.splitlines())
    return [(float(f[0]), int(f[1]), int(f[2]), int(f[3])) for f in rows if len(f) == 4]


def arrivals():
    """[(label, x, y, (peer x, peer y) or None)] for every touch so far."""
    cl = clicks()
    out = []
    for i, (label, x, y, t) in enumerate(TOUCHES):
        end = TOUCHES[i + 1][3] if i + 1 < len(TOUCHES) else t + 30
        hit = [c for c in cl if t <= c[0] < end and c[1] == 1]
        out.append((label, x, y, hit[0][2:] if hit else None))
    return out


def clear_dots():
    run("docker", "exec", "srv", "touch", "/tmp/clicks.log.clear")
    time.sleep(1.5)


def strips(im):
    """Widths of the black strips at the left, right and top: SafeArea's padding or the letterbox."""
    px, (w, h) = im.load(), im.size

    def black(p):
        return max(p) <= 3

    y = h // 5
    left = next((x for x in range(w) if not black(px[x, y])), w)
    right = next((x for x in range(w) if not black(px[w - 1 - x, y])), w)
    x = w // 5
    top = next((y for y in range(h) if not black(px[x, y])), h)
    return left, right, top


def clip(box, im):
    w, h = im.size
    return max(0, int(box[0])), max(0, int(box[1])), min(w, int(box[2])), min(h, int(box[3]))


def image_rect(im):
    """Bbox of the remote image, which is clicks.py's background colour."""
    m = None
    for ch, want in zip(im.split(), BLUE):
        n = ch.point(lambda v, want=want: 255 if abs(v - want) <= 25 else 0)
        m = n if m is None else ImageChops.multiply(m, n)
    return m.filter(ImageFilter.MinFilter(3)).getbbox()


def blob(im, box):
    """Bbox of what differs from the remote background (the most frequent colour) inside box."""
    box = clip(box, im)
    crop = im.crop(box)
    bg = max(crop.getcolors(crop.size[0] * crop.size[1]))[1]
    r, g, b = ImageChops.difference(crop, Image.new("RGB", crop.size, bg)).split()
    m = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 48 else 0)
    bb = m.filter(ImageFilter.MinFilter(3)).getbbox()
    return None if bb is None else (bb[0] + box[0], bb[1] + box[1], bb[2] + box[0], bb[3] + box[1])


def disc(im, box):
    """(x, y, width dp, height dp) of the close button, an opaque Colors.grey disc, inside box."""
    box = clip(box, im)
    crop = im.crop(box)

    def near(ch):
        return ch.point(lambda v: 255 if abs(v - GREY) <= 6 else 0)

    r, g, b = crop.split()
    m = ImageChops.multiply(ImageChops.multiply(near(r), near(g)), near(b))
    dens = m.filter(ImageFilter.BoxBlur(max(2, round(5 * DPR))))
    top = dens.getextrema()[1]
    if top < 110:
        return None
    bb = dens.point(lambda v: 255 if v >= top - 6 else 0).getbbox()
    cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
    r_ = round(11 * DPR)
    win = clip((cx - r_, cy - r_, cx + r_, cy + r_), crop)
    bb = m.crop(win).getbbox()
    return (box[0] + win[0] + (bb[0] + bb[2]) / 2, box[1] + win[1] + (bb[1] + bb[3]) / 2,
            (bb[2] - bb[0]) / DPR, (bb[3] - bb[1]) / DPR)


def frange(a, b, step):
    out = []
    while a <= b + 1e-6:
        out.append(a)
        a += step
    return out


def draw_map(base, body, pts, name):
    """pts: [(x px, y px, arrived)]; body: the place the big mouse's body left, px."""
    im = base.copy()
    d = ImageDraw.Draw(im)
    d.rectangle(body, outline=(255, 255, 255), width=3)
    r = round(3.4 * DPR)
    for x, y, ok in pts:
        if ok:
            d.ellipse((x - r, y - r, x + r, y + r), fill=(0, 200, 70), outline=(0, 0, 0))
        else:
            d.ellipse((x - r, y - r, x + r, y + r), fill=(230, 30, 30), outline=(255, 255, 255))
            d.line((x - r, y - r, x + r, y + r), fill=(255, 255, 255), width=3)
            d.line((x - r, y + r, x + r, y - r), fill=(255, 255, 255), width=3)
    im.save(os.path.join(OUT, "shots", f"{V}-{name}.png"))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    m = round(40 * DPR)
    im.crop(clip((min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m), im)).save(
        os.path.join(OUT, "shots", f"{V}-{name}-crop.png"))


def main():
    d = DPR
    os.makedirs(os.path.join(OUT, "shots"), exist_ok=True)
    im = shot("s0-landscape")
    w, h = im.size
    left, right, top = strips(im)
    cx, cy = w / 2, h / 2
    result("screen", f"{w}x{h}px, black strips left={left / d:.1f}dp right={right / d:.1f}dp top={top / d:.1f}dp")

    img = image_rect(im)
    if img is None:
        result("remote_image", "NOT FOUND")
        return 1
    result("remote_image", f"x {img[0] / d:.1f}..{img[2] / d:.1f} y {img[1] / d:.1f}..{img[3] / d:.1f}dp")

    # 1. control: also takes the remote cursor out of the way
    tap("control", img[0] + 40 * d, img[1] + 40 * d)
    got = arrivals()[-1][3]
    result("control_tap", f"arrived, at {got} on the peer" if got else "DID NOT ARRIVE")

    # 2. find the mouse; expand it when it is shrunk; drag it
    mid = (max(cx - 170 * d, img[0] + 70 * d), max(top + 6 * d, img[1] + 4 * d),
           min(cx + 215 * d, img[2] - 4 * d), min(h - 6 * d, img[3] - 4 * d))
    im = shot("s1-start")
    bb = blob(im, mid)
    if bb is None:
        result("mouse", "NOT FOUND")
        return 1
    bw, bh = (bb[2] - bb[0]) / d, (bb[3] - bb[1]) / d
    result("mouse_at_start", f"{bw:.1f}x{bh:.1f}dp at x {bb[0] / d:.1f}..{bb[2] / d:.1f} y {bb[1] / d:.1f}..{bb[3] / d:.1f}dp")
    if bw < 60:
        tap("expand", (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2, 0.5)
    im = shot("s2-expanded")
    c = disc(im, mid)
    if c is None:
        result("close_button", "NOT FOUND after expanding")
        return 1
    x1, y1 = c[0], c[1]
    result("expanded", f"close button at ({x1 / d:.1f},{y1 / d:.1f})dp, disc {c[2]:.1f}x{c[3]:.1f}dp")
    dx, dy = 50 * d, 24 * d
    drag("drag-big", x1 - 49 * d, y1 + 97 * d, dx, dy, 700)
    x2, y2 = x1 + dx, y1 + dy

    # 3. right of the big mouse, at the height of the middle of its body
    for off in (12, 30, 80):
        tap(f"beside {off}", x2 - 9 * d + off * d, y2 + 69 * d)
    im = shot("s3-beside-tapped")
    c = disc(im, mid)
    if c is not None:
        result("after_drag", f"mouse still big: yes; close button at ({c[0] / d:.1f},{c[1] / d:.1f})dp, "
                             f"off the planned place by ({(c[0] - x2) / d:.1f},{(c[1] - y2) / d:.1f})dp")
        x2, y2 = c[0], c[1]
    else:
        result("after_drag", "mouse still big: NO, it shrank before the taps beside it were done")
    body = (x2 - 89 * d, y2 + 9 * d, x2 - 9 * d, y2 + 129 * d)

    # 4. shrink it, move the small mouse away
    if c is not None:
        tap("close", x2, y2, 0.8)
    clear_dots()
    im = shot("s4-shrunk")
    if disc(im, mid) is not None:
        result("shrunk", "NO, the close button is still there")
        return 1
    sb = blob(im, (x2 - 30 * d, y2 - 4 * d, x2 + 16 * d, y2 + 52 * d))
    if sb is None:
        mx, my = x2 - 7 * d, y2 + 23.7 * d
        result("shrunk", "yes; small mouse not located, using the layout")
    else:
        mx, my = (sb[0] + sb[2]) / 2, (sb[1] + sb[3]) / 2
        result("shrunk", f"yes; small mouse {(sb[2] - sb[0]) / d:.1f}x{(sb[3] - sb[1]) / d:.1f}dp, centre "
                         f"({mx / d:.1f},{my / d:.1f})dp, the layout says ({(x2 - 7 * d) / d:.1f},{(y2 + 23.7 * d) / d:.1f})dp")
    drag("drag-small", mx, my, -230 * d, -75 * d, 900)
    base = shot("s5-small-moved")

    # 5. the grid over the place the big mouse left, in dp from the top left corner of its body
    inset = left / d
    xs = frange(-30, 80 + inset + 30, 20)
    ys = frange(-30, 150, 20)
    for gy in ys:
        for gx in xs:
            tap(f"grid {gx:.0f} {gy:.0f}", body[0] + gx * d, body[1] + gy * d)
    shot("s6-grid-tapped")
    grid = [a for a in arrivals() if a[0].startswith("grid ")]
    draw_map(base, body, [(a[1], a[2], a[3] is not None) for a in grid], "map")
    lost = [tuple(float(v) for v in a[0].split()[1:]) for a in grid if a[3] is None]
    lines = ["      " + "".join(f"{gx:5.0f}" for gx in xs)]
    for gy in ys:
        row = "".join("    o" if (gx, gy) not in lost else "    X" for gx in xs)
        lines.append(f"{gy:5.0f} {row}")
    with open(os.path.join(OUT, f"grid-{V}.txt"), "w") as f:
        f.write("o = the tap arrived on the peer, X = it did not; dp from the top left corner of the place\n"
                "the big mouse's body left (80 x 120)\n" + "\n".join(lines) + "\n")
    print("\n".join(lines), flush=True)
    if lost:
        lx, ly = [p[0] for p in lost], [p[1] for p in lost]
        inside = [(gx, gy) for gx in xs for gy in ys if min(lx) <= gx <= max(lx) and min(ly) <= gy <= max(ly)]
        result("grid", f"{len(grid)} taps, {len(grid) - len(lost)} arrived, {len(lost)} did not: x {min(lx):.0f}..{max(lx):.0f}, "
                       f"y {min(ly):.0f}..{max(ly):.0f} dp from the corner of the body's old place "
                       f"({'every' if len(inside) == len(lost) else 'not every'} tap in that rectangle)")
    else:
        result("grid", f"{len(grid)} taps, all arrived")

    # 6. shrinking by itself
    tx, ty = mx - 230 * d, my - 75 * d
    sb = blob(shot("s7-before-second"), (tx - 50 * d, ty - 50 * d, tx + 75 * d, ty + 60 * d))
    if sb is None:
        result("second", "small mouse NOT FOUND where it was dragged")
    else:
        sx, sy = (sb[0] + sb[2]) / 2, (sb[1] + sb[3]) / 2
        tap("expand-2", sx, sy, 0.5)
        c = disc(shot("s8-expanded-again"), (sx - 60 * d, sy - 90 * d, sx + 70 * d, sy + 60 * d))
        if c is None:
            result("second", "close button NOT FOUND after expanding again")
        else:
            x3, y3 = c[0], c[1]
            drag("drag-big-2", x3 - 49 * d, y3 + 97 * d, 0, 36 * d, 600)
            x4, y4 = x3, y3 + 36 * d
            time.sleep(9.5)
            im = shot("s9-shrunk-by-itself")
            alone = disc(im, (x4 - 60 * d, y4 - 60 * d, x4 + 60 * d, y4 + 60 * d)) is None
            offs = (-79, -59, -39, -19, 1, 21, 41, 61)
            for off in offs:
                tap(f"row {off}", x4 + off * d, y4 + 90 * d)
            shot("s10-row-tapped")
            row = [a for a in arrivals() if a[0].startswith("row ")]
            result("shrunk_by_itself", f"{'yes' if alone else 'NO'}; taps across the body's old place (it spans -89..-9 dp "
                                       "from the close button): "
                                       + " ".join(f"{a[0].split()[1]}:{'arrived' if a[3] else 'LOST'}" for a in row))

    arr = arrivals()
    with open(os.path.join(OUT, f"touches-{V}.tsv"), "w") as f:
        f.write("label\tx_px\ty_px\tpeer_x\tpeer_y\n")
        for label, x, y, got in arr:
            f.write(f"{label}\t{x}\t{y}\t{got[0] if got else ''}\t{got[1] if got else ''}\n")
    beside = [a for a in arr if a[0].startswith("beside ")]
    result("beside_big_mouse", "taps right of the body's edge by dp: "
           + " ".join(f"{a[0].split()[1]}:{'arrived' if a[3] else 'LOST'}" for a in beside))
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:
        traceback.print_exc()
        result("scenario", "FAILED with an exception")
        rc = 1
    sys.exit(rc)
