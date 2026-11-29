"""Acortube 트레일러 만들기

    python trailer/make_trailer.py                  → videos/acortube-trailer.mp4, images/trailer-poster.jpg
    python trailer/make_trailer.py --preview DIR 1.0 8.5 ...   → 그 시각의 프레임만 DIR에 PNG로 저장

필요한 것: Pillow (pip install pillow), ffmpeg, Galmuri11 글꼴 (Galmuri11.ttf, Galmuri11-Bold.ttf).
화면은 Pillow로 한 장씩 그리고, 음악과 효과음은 사각파·삼각파로 직접 합성해요.
"""
import array
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import wave

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H, FPS, DUR = 1920, 1080, 30, 32.0

# 사이트와 같은 색 (Acortube 앱 테마 + FORMAT_hyun 캐릭터 색)
BG = (20, 21, 24); PANEL = (29, 31, 36); PANEL2 = (39, 42, 49); LINE = (59, 64, 75)
TEXT = (232, 233, 236); MUTED = (154, 160, 170); SHADOW = (6, 6, 8)
RED = (255, 77, 79); RED_DARK = (106, 28, 30); RED_TEXT = (255, 123, 125); RED_SOFT = (58, 34, 37)
MINT = (0, 255, 198); YELLOW = (242, 245, 110); GREEN = (43, 255, 0); GREEN_DARK = (26, 153, 0)
WHITE = (255, 255, 255); BLACK = (0, 0, 0)


# ───────── 글꼴 ─────────
def find_font(name):
    for d in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"),
              r"C:\Windows\Fonts", os.path.expanduser("~/.fonts"), "/usr/share/fonts/truetype"):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    sys.exit(f"{name} 글꼴이 없어요. https://github.com/quiple/galmuri 에서 설치해 주세요.")


FONT_R, FONT_B = find_font("Galmuri11.ttf"), find_font("Galmuri11-Bold.ttf")
_fonts = {}


def font(size, bold=False):
    if (size, bold) not in _fonts:
        _fonts[size, bold] = ImageFont.truetype(FONT_B if bold else FONT_R, size)
    return _fonts[size, bold]


def tlen(s, size, bold=False):
    return font(size, bold).getlength(s)


# ───────── 움직임 ─────────
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def prog(t, t0, t1): return clamp((t - t0) / (t1 - t0))
def lerp(a, b, x): return a + (b - a) * x
def ease_out(x): return 1 - (1 - x) ** 3
def ease_in_out(x): return x * x * (3 - 2 * x)


def ease_back(x):
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def bounce(x):
    n, d = 7.5625, 2.75
    if x < 1 / d: return n * x * x
    if x < 2 / d: x -= 1.5 / d; return n * x * x + .75
    if x < 2.5 / d: x -= 2.25 / d; return n * x * x + .9375
    x -= 2.625 / d; return n * x * x + .984375


# ───────── 그리기 도구 ─────────
def text(d, xy, s, size, fill, anchor="mm", bold=False, shadow=None, off=0):
    f = font(size, bold)
    if shadow:
        d.text((xy[0] + off, xy[1] + off), s, font=f, fill=shadow, anchor=anchor)
    d.text(xy, s, font=f, fill=fill, anchor=anchor)


def rich(d, x, y, parts, size, bold=False, center=True):
    """여러 색이 섞인 한 줄. parts = [(글, 색), ...]"""
    if center:
        x -= sum(tlen(s, size, bold) for s, _ in parts) / 2
    for s, c in parts:
        text(d, (x, y), s, size, c, "lm", bold)
        x += tlen(s, size, bold)


def box(d, x0, y0, x1, y1, fill=PANEL, outline=LINE, w=6, shadow=10, shcol=SHADOW):
    if shadow:
        d.rectangle([x0 + shadow, y0 + shadow, x1 + shadow, y1 + shadow], fill=shcol)
    d.rectangle([x0, y0, x1, y1], fill=fill, outline=outline, width=w)


def pixels(d, rows, x, y, p, colors):
    for j, row in enumerate(rows):
        for i, c in enumerate(row):
            col = colors.get(c)
            if col:
                d.rectangle([x + i * p, y + j * p, x + (i + 1) * p - 1, y + (j + 1) * p - 1], fill=col)


def pix_size(rows, p):
    return max(len(r) for r in rows) * p, len(rows) * p


def pixels_c(d, rows, cx, cy, p, colors):
    w, h = pix_size(rows, p)
    pixels(d, rows, cx - w / 2, cy - h / 2, p, colors)


# 사이트와 같은 픽셀 아이콘 ('#' = 아이콘 색, 'o' = 배경 색)
ICONS = {
    "video": ["#o######o#", "##########", "#o#....#o#", "###....###", "#o#....#o#", "###....###", "#o#....#o#", "##########", "#o######o#"],
    "music": ["...#######", "...#######", "...#.....#", "...#.....#", "...#.....#", ".###...###", "####..####", "####..####", ".##....##."],
    "list": ["##.#######", "##.#######", "..........", "##.#######", "##.#######", "..........", "##.#######", "##.#######"],
    "cc": ["##########", "#........#", "#.##..##.#", "#.#...#..#", "#.##..##.#", "#........#", "##########"],
    "tag": ["#######...", "########..", "#oo######.", "#oo#######", "#########.", "########..", "#######..."],
    "queue": ["##########", "#####....#", "##########", "..........", "##########", "#######..#", "##########", "..........", "##########", "###......#", "##########"],
    "bolt": [".....###..", "....###...", "...###....", "..#######.", "....###...", "...###....", "..##......", ".#........"],
    "install": ["....##....", "....##....", "....##....", "..######..", "...####...", "....##....", "#........#", "#........#", "##########"],
    "pc": ["##########", "#oooooooo#", "#oooooooo#", "#oooooooo#", "#oooooooo#", "##########", "....##....", "..######.."],
    "mac": [".########.", ".#oooooo#.", ".#oooooo#.", ".#oooooo#.", ".#oooooo#.", ".########.", "##########", "##########"],
    "bell": ["....##....", "...####...", "..######..", "..######..", "..######..", ".########.", "##########", "..........", "....##...."],
    "phone": [".######.", "########", "#oooooo#", "#oooooo#", "#oooooo#", "#oooooo#", "#oooooo#", "########", "###..###", ".######."],
}
X_MARK = ["##....##", "###..###", ".######.", "..####..", "..####..", ".######.", "###..###", "##....##"]
CHECK = [".......##", "......###", "#....###.", "##..###..", "######...", ".####....", "..##....."]
UP = ["...##...", "..####..", ".######.", "########", "...##...", "...##..."]
DOWN = ["..##..", "..##..", "######", ".####.", "..##..", "......", "######"]
CURSOR = ["#.........", "##........", "#w#.......", "#ww#......", "#www#.....", "#wwww#....", "#wwwww#...",
          "#wwwwww#..", "#wwwwwww#.", "#wwww#####", "#ww#w#....", "#w#.#w#...", "##..#w#...", "#....#w#..", ".....###.."]


# ───────── 그림 ─────────
def load(name):
    return Image.open(os.path.join(ROOT, "images", name)).convert("RGBA")


ICON, RUN = load("acortube.png"), load("character-run-cutout.png")
_sized = {}


def paste(frame, img, cx, cy, w=None, h=None):
    if w is None: w = img.width * h / img.height
    if h is None: h = img.height * w / img.width
    key = (id(img), int(w), int(h))
    if key not in _sized:
        _sized[key] = img.resize((max(1, int(w)), max(1, int(h))), Image.LANCZOS)
    im = _sized[key]
    frame.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)


def make_base():
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for x in range(0, W, 64): d.line([(x, 0), (x, H)], fill=(32, 25, 28), width=2)
    for y in range(0, H, 64): d.line([(0, y), (W, y)], fill=(32, 25, 28), width=2)
    return im


BASE = make_base()
BLACK_IMG, WHITE_IMG = Image.new("RGB", (W, H), BLACK), Image.new("RGB", (W, H), WHITE)


# ───────── 장면 1: 질문 (0 – 3.5초) ─────────
LINE1 = "유튜브 영상, 받아 두고 싶은데..."
TYPE0, TYPE1 = 0.5, 2.3


def scene_intro(f, d, t):
    size = 72
    x0 = W / 2 - tlen(LINE1, size) / 2
    n = int(len(LINE1) * prog(t, TYPE0, TYPE1))
    s = LINE1[:n]
    text(d, (x0, 500), s, size, TEXT, "lm")
    cx = x0 + tlen(s, size) + 10
    if n < len(LINE1) or int(t * 2.5) % 2 == 0:
        d.rectangle([cx, 466, cx + 36, 534], fill=RED)
    if t >= 2.6:
        text(d, (W / 2, 630), "어디서, 어떻게 받지?", 48, MUTED)


# ───────── 장면 2: 불편한 것들 (3.5 – 7초) ─────────
PROBLEMS = ["광고 가득한 사이트", "회원 가입하라는 창", "복잡한 명령어"]
PROBLEM_T = [3.8 + 0.6 * i for i in range(3)]


def scene_problem(f, d, t):
    if t >= 3.6:
        text(d, (W / 2, 180), "이런 거, 지겹지 않나요?", 48, MUTED)
    for i, s in enumerate(PROBLEMS):
        t0 = PROBLEM_T[i]
        if t < t0:
            continue
        y = 330 + 150 * i - 40 * (1 - ease_out(prog(t, t0, t0 + 0.15)))
        box(d, 510, y - 58, 1410, y + 58)
        text(d, (570, y), s, 60, TEXT, "lm")
        if t >= t0 + 0.25:
            pixels_c(d, X_MARK, 1320, y, 16 if t < t0 + 0.32 else 11, {"#": RED})
    if t >= 6.1:
        text(d, (W / 2, 850), "이제 그만!", 96, YELLOW, bold=True, shadow=(90, 80, 0), off=8)


# ───────── 장면 3: 로고 (7 – 10.5초) ─────────
def scene_logo(f, d, t):
    paste(f, ICON, W / 2, lerp(-200, 330, bounce(prog(t, 7.0, 7.8))), 280, 280)
    if t >= 7.8:
        y = lerp(660, 610, ease_out(prog(t, 7.8, 8.0)))
        text(d, (W / 2, y), "Acortube", 192, TEXT, bold=True, shadow=RED_DARK, off=12)
    if t >= 8.5:
        rich(d, W / 2, 790, [("링크 붙여 넣고, 고르고, ", TEXT), ("받기 끝.", RED_TEXT)], 60)
    if t >= 9.1:
        text(d, (W / 2, 890), "무료 · 오픈 소스 · Windows · macOS · Android", 36, MUTED)


# ───────── 장면 4: 앱 시연 (10.5 – 18.5초) ─────────
WX0, WY0, WX1, WY1 = 360, 200, 1560, 900
T_PASTE, T_CARD, T_CHIP, T_DROP, T_PICK, T_DL, T_PROG0, T_PROG1, T_DONE, T_TAGS = \
    12.0, 12.2, 12.95, 13.0, 13.5, 14.25, 14.35, 16.9, 17.0, 17.2
CUR_KEYS = [(10.9, 1500, 1000), (11.8, 565, 326), (12.15, 565, 326), (12.75, 975, 326), (13.05, 975, 326),
            (13.35, 985, 446), (13.6, 985, 446), (14.0, 1370, 597), (14.4, 1370, 597), (14.9, 1640, 820), (18.5, 1640, 820)]
CLICKS = [T_PASTE, T_CHIP, T_PICK, T_DL]
QUALITIES = ["최고 화질", "4K", "1440p", "1080p", "720p"]


def cursor_pos(t):
    for (ta, xa, ya), (tb, xb, yb) in zip(CUR_KEYS, CUR_KEYS[1:]):
        if ta <= t <= tb:
            e = ease_in_out(prog(t, ta, tb))
            return lerp(xa, xb, e), lerp(ya, yb, e)
    return CUR_KEYS[-1][1:]


def pressed(t, t_click):
    return t_click <= t < t_click + 0.12


def press_btn(d, x0, y0, x1, y1, label, size, t_click, t, fill=RED, outline=RED_DARK, color=WHITE):
    o = 5 if pressed(t, t_click) else 0
    box(d, x0 + o, y0 + o, x1 + o, y1 + o, fill, outline, 5, 0 if o else 6)
    text(d, ((x0 + x1) / 2 + o, (y0 + y1) / 2 + o), label, size, color, bold=True)


def scene_demo(f, d, t):
    text(d, (W / 2, 70), "HOW TO", 30, MUTED)
    text(d, (W / 2, 135), "쓰는 법은 세 단계", 60, RED_TEXT, bold=True)

    oy = 90 * (1 - ease_out(prog(t, 10.5, 10.9)))
    x0, y0, x1, y1 = WX0, WY0 + oy, WX1, WY1 + oy
    box(d, x0, y0, x1, y1, PANEL, LINE, 6, 16, RED_DARK)
    # 제목 막대
    d.rectangle([x0 + 6, y0 + 6, x1 - 6, y0 + 64], fill=PANEL2)
    d.line([(x0, y0 + 64), (x1, y0 + 64)], fill=LINE, width=5)
    paste(f, ICON, x0 + 44, y0 + 35, 34, 34)
    text(d, (x0 + 74, y0 + 35), "Acortube", 30, TEXT, "lm")
    for k in range(3):
        d.rectangle([x1 - 110 + k * 30, y0 + 27, x1 - 92 + k * 30, y0 + 45], fill=LINE)
    # 툴바
    quality = "4K" if t >= T_PICK else "1080p"
    press_btn(d, x0 + 40, y0 + 84, x0 + 370, y0 + 164, "링크 붙여넣기", 36, T_PASTE, t)
    chips = [("영상", 400, 520), (quality, 540, 700), ("MP4", 720, 840)]
    for i, (label, a, b) in enumerate(chips):
        hot = i == 1 and T_CHIP <= t < T_PICK + 0.1
        o = 4 if i == 1 and (pressed(t, T_CHIP)) else 0
        box(d, x0 + a + o, y0 + 90 + o, x0 + b + o, y0 + 158 + o, RED_SOFT if hot else BG, RED if hot else LINE, 4, 0)
        text(d, (x0 + (a + b) / 2 + o, y0 + 124 + o), label, 30, TEXT)
    d.line([(x0, y0 + 184), (x1, y0 + 184)], fill=LINE, width=4)

    if t < T_CARD:
        pixels_c(d, UP, W / 2, y0 + 380 + 10 * math.sin(t * 6), 8, {"#": RED_TEXT})
        text(d, (W / 2, y0 + 460), "링크를 붙여 넣어 보세요", 36, MUTED)
    else:
        cy = y0 + 210 + 30 * (1 - ease_out(prog(t, T_CARD, T_CARD + 0.15)))
        box(d, x0 + 40, cy, x1 - 40, cy + 320, PANEL2, LINE, 5, 0)
        # 썸네일
        tx0, ty0 = int(x0 + 70), int(cy + 30)
        tw, th = 256, 144
        d.rectangle([tx0, ty0, tx0 + tw, ty0 + th], fill=(58, 28, 31), outline=LINE, width=5)
        for gx in range(tx0 + 16, tx0 + tw, 16): d.line([(gx, ty0 + 5), (gx, ty0 + th - 5)], fill=(74, 36, 40))
        for gy in range(ty0 + 16, ty0 + th, 16): d.line([(tx0 + 5, gy), (tx0 + tw - 5, gy)], fill=(74, 36, 40))
        paste(f, ICON, tx0 + tw / 2, ty0 + th / 2, 96, 96)
        d.rectangle([tx0 + tw - 70, ty0 + th - 40, tx0 + tw - 8, ty0 + th - 8], fill=BLACK)
        text(d, (tx0 + tw - 39, ty0 + th - 24), "1:00", 24, WHITE)
        # 제목, 정보
        text(d, (x0 + 356, cy + 70), "Acortube - 공식 홍보 영상 (Official Video)", 36, TEXT, "lm")
        size_txt = "약 92.4MB" if t >= T_PICK else "약 48.2MB"
        text(d, (x0 + 356, cy + 125), f"{quality} · MP4 · {size_txt}", 30, MUTED, "lm")
        if t < T_DL + 0.1:
            press_btn(d, x1 - 330, cy + 170, x1 - 80, cy + 240, "다운로드", 36, T_DL, t)
        else:
            p = prog(t, T_PROG0, T_PROG1)
            pct = int(100 * p ** 0.85)
            done = t >= T_DONE
            bx0, bx1, by = x0 + 70, x1 - 70, cy + 250
            if done:
                pixels(d, CHECK, bx0, by - 46, 4, {"#": MINT})
                text(d, (bx0 + 50, by - 30), "완료!", 30, MINT, "lm", bold=True)
            else:
                speed = 11.8 + 2.6 * math.sin(t * 7)
                text(d, (bx0, by - 30), f"받는 중... {speed:.1f}MB/s", 30, MUTED, "lm")
            text(d, (bx1, by - 30), f"{100 if done else pct}%", 30, MINT if done else MUTED, "rm")
            d.rectangle([bx0, by, bx1, by + 36], fill=PANEL, outline=LINE, width=5)
            fill_to = bx0 + 8 + (bx1 - bx0 - 16) * (1 if done else pct / 100)
            col = MINT if done else RED
            for sx in range(int(bx0 + 8), int(fill_to), 26):
                d.rectangle([sx, by + 8, min(sx + 19, fill_to), by + 28], fill=col)
        if t >= T_TAGS:
            ty = cy + 380
            d.rectangle([x0 + 40, ty - 34, x1 - 40, ty + 34], fill=BG, outline=LINE, width=4)
            rich(d, x0 + 70, ty, [("태그 자동 정리:  아티스트 ", MUTED), ("Acortube", MINT),
                                   ("  ·  제목 ", MUTED), ("공식 홍보 영상", MINT)], 30, center=False)

    # 화질 고르는 목록
    if T_DROP <= t < T_PICK + 0.05:
        lx0, ly0 = x0 + 540, y0 + 162
        box(d, lx0, ly0, lx0 + 240, ly0 + 56 * len(QUALITIES) + 12, PANEL, RED, 4, 8)
        for i, q in enumerate(QUALITIES):
            iy = ly0 + 6 + 56 * i
            if q == "4K" and t >= 13.35:
                d.rectangle([lx0 + 6, iy, lx0 + 234, iy + 54], fill=RED_SOFT)
            text(d, (lx0 + 26, iy + 28), q, 30, RED_TEXT if q == "1080p" else TEXT, "lm")

    # 단계 표시
    step = 0 if t < 12.4 else 1 if t < 14.2 else 2
    labels = ["① 링크 붙여 넣기", "② 고르기", "③ 받기"]
    widths = [tlen(s, 36) + 60 for s in labels]
    sx = W / 2 - (sum(widths) + 30 * 2) / 2
    for i, (s, w) in enumerate(zip(labels, widths)):
        on = i == step
        box(d, sx, 950, sx + w, 1020, RED if on else PANEL, RED_DARK if on else LINE, 5, 6)
        text(d, (sx + w / 2, 985), s, 36, WHITE if on else MUTED, bold=on)
        sx += w + 30

    # 마우스
    if t >= 10.9:
        cx, cyy = cursor_pos(t)
        if any(pressed(t, c) for c in CLICKS):
            cx, cyy = cx + 3, cyy + 3
        pixels(d, CURSOR, cx, cyy, 5, {"#": BLACK, "w": WHITE})


# ───────── 장면 5: 기능 (18.5 – 24초) ─────────
FEATS = [("video", "영상 받기", "최고 화질, 4K, 1080p", "MP4 · MKV · WebM"),
         ("music", "음원만 받기", "MP3, M4A, Opus,", "FLAC, WAV"),
         ("list", "재생목록", "체크하거나 범위로", "1-10, 15, 20-"),
         ("cc", "자막 · 더빙", "영상에 넣거나", "SRT 파일로 따로"),
         ("tag", "태그 자동 정리", "아티스트, 제목,", "표지까지 알아서"),
         ("queue", "다운로드 큐", "여러 개 동시에,", "끊겨도 이어받기"),
         ("bolt", "바로 받기", "붙여 넣자마자", "바로 시작"),
         ("bell", "채널 구독", "새 영상 자동 백업,", "3시간마다 확인")]
FEAT_T = [18.8 + 0.45 * i for i in range(len(FEATS))]


def scene_features(f, d, t):
    text(d, (W / 2, 95), "FEATURES", 30, MUTED)
    text(d, (W / 2, 165), "이런 것도 돼요", 72, RED_TEXT, bold=True)
    sw, sh, gap = 410, 300, 25
    gx0 = (W - (4 * sw + 3 * gap)) / 2
    for i, (ic, name, l1, l2) in enumerate(FEATS):
        t0 = FEAT_T[i]
        if t < t0:
            continue
        x = gx0 + (i % 4) * (sw + gap)
        y = 260 + (i // 4) * (sh + 32) + 30 * (1 - ease_out(prog(t, t0, t0 + 0.12)))
        box(d, x, y, x + sw, y + sh, PANEL, RED if t < t0 + 0.35 else LINE, 6, 10)
        pixels(d, ICONS[ic], x + 34, y + 34, 8, {"#": RED, "o": PANEL})
        text(d, (x + 34, y + 160), name, 48, TEXT, "lm", bold=True)
        if ic == "bell":  # v0.3.0 새 기능
            d.rectangle([x + sw - 128, y + 30, x + sw - 30, y + 74], fill=YELLOW)
            text(d, (x + sw - 79, y + 52), "NEW", 30, BG, bold=True)
        text(d, (x + 34, y + 222), l1, 30, MUTED, "lm")
        text(d, (x + 34, y + 262), l2, 30, MUTED, "lm")
    if t >= 22.6:
        text(d, (W / 2, 990), "그 밖에  편집 호환 (H.264) · 어두운 테마 · 이어받기 · 한국어 / English", 30, MUTED)


# ───────── 장면 6: 어디서든 (24 – 27.5초) ─────────
# (나오는 시각, 날아오는 방향, x, 아이콘, 이름, 줄1, 줄2)
PLATS = [(24.0, "left", 120, "pc", "Windows", "Windows 10 / 11", "설치 버전 · 포터블"),
         (24.2, "up", 690, "mac", "macOS", "macOS 12 이상  NEW!", "Apple Silicon · Intel"),
         (24.4, "right", 1260, "phone", "Android", "안드로이드 7.0 이상", "공유 → Acortube 한 번")]
CHIPS = ["무료", "광고 없음", "회원 가입 없음", "오픈 소스 (MIT)"]
CHIP_T = [25.0 + 0.3 * i for i in range(len(CHIPS))]


def scene_platforms(f, d, t):
    text(d, (W / 2, 95), "DOWNLOAD", 30, MUTED)
    text(d, (W / 2, 165), "어디서든, 무료로", 72, RED_TEXT, bold=True)
    for t0, came, px, ic, name, l1, l2 in PLATS:
        if t < t0:
            continue
        away = 1 - ease_back(prog(t, t0, t0 + 0.45))
        X0 = px + {"left": -1300, "right": 1300}.get(came, 0) * away
        Y0 = 270 + (900 * away if came == "up" else 0)
        box(d, X0, Y0, X0 + 540, Y0 + 420)
        box(d, X0 + 40, Y0 + 40, X0 + 190, Y0 + 190, PANEL2, LINE, 6, 0)
        pixels_c(d, ICONS[ic], X0 + 115, Y0 + 115, 10, {"#": RED, "o": PANEL2})
        text(d, (X0 + 40, Y0 + 255), name, 72, TEXT, "lm", bold=True)
        text(d, (X0 + 40, Y0 + 325), l1, 30, MUTED, "lm")
        text(d, (X0 + 40, Y0 + 370), l2, 30, TEXT, "lm")
    widths = [tlen(s, 36) + 56 for s in CHIPS]
    sx = W / 2 - (sum(widths) + 24 * (len(CHIPS) - 1)) / 2
    for s, w, t0 in zip(CHIPS, widths, CHIP_T):
        if t >= t0:
            o = 12 * (1 - ease_out(prog(t, t0, t0 + 0.1)))
            box(d, sx, 790 - o, sx + w, 864 - o, RED_SOFT, RED, 4, 6)
            text(d, (sx + w / 2, 827 - o), s, 36, RED_TEXT)
        sx += w + 24


# ───────── 장면 7: 마무리 (27.5 – 32초) ─────────
def scene_end(f, d, t):
    s = ease_back(prog(t, 27.6, 27.95))
    if s > 0.02:
        paste(f, ICON, W / 2, 270, 210 * s, 210 * s)
    if t >= 27.9:
        text(d, (W / 2, 470), "Acortube", 144, TEXT, bold=True, shadow=RED_DARK, off=10)
    if t >= 28.3:
        bw, bx, by = 640, W / 2 - 320, 575
        if int(t * 2.5) % 2 == 0:
            d.rectangle([bx - 16, by - 16, bx + bw + 16, by + 106], outline=(120, 40, 42), width=6)
        box(d, bx, by, bx + bw, by + 90, RED, RED_DARK, 6, 10)
        pixels(d, DOWN, bx + 70, by + 24, 6, {"#": WHITE})
        text(d, (W / 2 + 30, by + 45), "지금 무료로 받기", 48, WHITE, bold=True)
    if t >= 28.7:
        text(d, (W / 2, 740), "acortube.github.io", 48, TEXT)
    if t >= 29.0:
        text(d, (W / 2, 800), "made by FORMAT_hyun", 30, MINT)
    # 잔디와 달리는 캐릭터 (사이트 맨 아래와 같아요)
    gy = 1032
    d.rectangle([0, gy, W, H], fill=GREEN)
    d.rectangle([0, gy, W, gy + 8], fill=GREEN_DARK)
    for x in range(0, W, 48):
        d.rectangle([x, gy + 26, x + 15, gy + 33], fill=GREEN_DARK)
    x = lerp(-240, W + 240, prog(t, 27.5, 31.6))
    hop = abs(math.sin(t * math.pi / 0.3)) * 16
    paste(f, RUN, x, gy - 90 - hop, h=180)
    hop2 = abs(math.cos(t * math.pi / 0.3)) * 14
    paste(f, ICON, x - 190, gy - 70 - hop2, 76, 76)


# ───────── 한 프레임 ─────────
BLOCKS = [(x, y) for y in range(0, H, 120) for x in range(0, W, 120)]
random.Random(7).shuffle(BLOCKS)
CUTS = [3.5, 10.5, 18.5, 24.0, 27.5]


def render(t):
    f = BASE.copy()
    d = ImageDraw.Draw(f)
    d.fontmode = "1"  # 픽셀 글꼴이 번지지 않게
    if t < 3.5: scene_intro(f, d, t)
    elif t < 7.0: scene_problem(f, d, t)
    elif t < 10.5: scene_logo(f, d, t)
    elif t < 18.5: scene_demo(f, d, t)
    elif t < 24.0: scene_features(f, d, t)
    elif t < 27.5: scene_platforms(f, d, t)
    else: scene_end(f, d, t)
    # 장면 사이: 픽셀 블록으로 덮었다 걷기
    for c in CUTS:
        if abs(t - c) < 0.2:
            n = int(len(BLOCKS) * (1 - abs(t - c) / 0.2))
            for bx, by in BLOCKS[:n]:
                d.rectangle([bx, by, bx + 119, by + 119], fill=(10, 10, 12))
    if t < 0.6:
        f = Image.blend(BLACK_IMG, f, t / 0.6)
    if 7.0 <= t < 7.25:
        f = Image.blend(f, WHITE_IMG, 0.85 * (1 - prog(t, 7.0, 7.25)))
    if t > 31.3:
        f = Image.blend(f, BLACK_IMG, prog(t, 31.3, DUR))
    return f


# ───────── 소리 ─────────
SR = 44100


def midi(m):
    return 440 * 2 ** ((m - 69) / 12)


class Mix:
    def __init__(self):
        self.buf = array.array("f", [0.0]) * int(SR * DUR)

    def tone(self, t0, dur, freq, vol, kind="sq", duty=0.5, att=0.004, rel=0.04, decay=0.0, slide=1.0, seed=0):
        buf, n, i0 = self.buf, int(dur * SR), int(t0 * SR)
        rnd, ph = random.Random(seed), 0.0
        for k in range(min(n, len(buf) - i0)):
            tt = k / SR
            fr = freq * slide ** (tt / dur) if slide != 1.0 else freq
            ph = (ph + fr / SR) % 1.0
            if kind == "sq": v = 1.0 if ph < duty else -1.0
            elif kind == "tri": v = 4 * abs(ph - 0.5) - 1
            else: v = rnd.uniform(-1, 1)
            env = min(1.0, tt / att) * min(1.0, (dur - tt) / rel)
            if decay: env *= math.exp(-tt * decay)
            buf[i0 + k] += v * vol * env

    def blip(self, t0, note, vol=0.1, dur=0.07):
        self.tone(t0, dur, midi(note), vol, "sq", 0.5, rel=0.02)

    def click(self, t0):
        self.tone(t0, 0.018, 0, 0.25, "noise", rel=0.01, seed=int(t0 * 100))
        self.tone(t0, 0.025, 2200, 0.05, "sq", rel=0.01)

    def thud(self, t0, vol=0.6):
        self.tone(t0, 0.22, 130, vol, "tri", slide=0.35, rel=0.05, decay=10)
        self.tone(t0, 0.08, 0, 0.18, "noise", rel=0.03, decay=30, seed=int(t0 * 100))


def make_audio(path):
    m = Mix()
    # 장면 1: 글자 치는 소리
    for k in range(1, len(LINE1) + 1):
        if LINE1[k - 1] != " ":
            m.tone(TYPE0 + (TYPE1 - TYPE0) * k / len(LINE1), 0.025, 1500, 0.07, "sq", rel=0.01)
    # 장면 2: 낮은 베이스 + 쾅
    for e in range(14):
        m.tone(3.5 + e * 0.25, 0.2, midi(45 if e < 8 else 41), 0.16, "tri", rel=0.02)
    for t0 in PROBLEM_T:
        m.thud(t0 + 0.25)
    m.blip(6.1, 72, 0.12); m.blip(6.18, 79, 0.12, 0.14)
    # 장면 3: 휙 + 통통 + 짠
    m.tone(6.95, 0.3, 0, 0.1, "noise", att=0.1, rel=0.15, seed=1)
    m.tone(6.95, 0.3, 220, 0.05, "sq", slide=8.0, rel=0.05)
    for x in (0.364, 0.727, 0.909):
        m.thud(7.0 + 0.8 * x, 0.35)
    for i, note in enumerate((72, 76, 79, 84)):
        m.blip(7.8 + 0.06 * i, note, 0.09, 0.12)

    # 음악: C – G – Am – F, 120 BPM, 7초부터
    beat, start, bars = 0.5, 7.0, 12
    roots = [48, 43, 45, 41]
    melody = [
        [(0, 1, 76), (1, 1, 79), (2, 1.5, 84), (3.5, 0.5, 83)],
        [(0, 1, 86), (1, 1, 83), (2, 2, 79)],
        [(0, 1, 84), (1, 1, 81), (2, 1, 76), (3, 1, 81)],
        [(0, 1, 77), (1, 1, 81), (2, 1, 84), (3, 1, 79)],
        [(0, 1, 76), (1, 1, 79), (2, 1, 84), (3, 1, 88)],
        [(0, 1.5, 86), (1.5, 0.5, 84), (2, 1, 83), (3, 1, 79)],
        [(0, 1, 81), (1, 1, 84), (2, 1, 88), (3, 1, 86)],
        [(0, 3, 84)],
    ]
    for b in range(bars):
        t0, root = start + b * 4 * beat, roots[b % 4]
        for e in range(8):
            m.tone(t0 + e * beat / 2, beat / 2 * 0.9, midi(root + (12 if e % 2 else 0)), 0.2, "tri", rel=0.02)
            if e % 2:
                m.tone(t0 + e * beat / 2, 0.03, 0, 0.05, "noise", rel=0.02, seed=b * 8 + e)
        for q in (0, 2):
            m.tone(t0 + q * beat, 0.12, 150, 0.45, "tri", slide=0.3, rel=0.03, decay=10)
        for bt, ln, note in melody[b % 8]:
            m.tone(t0 + bt * beat, ln * beat * 0.92, midi(note), 0.09, "sq", 0.25, rel=0.04)
    for note in (60, 64, 67, 72):
        m.tone(start + bars * 4 * beat, 1.0, midi(note), 0.07, "sq", 0.25, rel=0.6)

    # 장면 4: 클릭, 카드, 진행, 완료
    for c in CLICKS:
        m.click(c)
    m.blip(T_CARD, 81, 0.08)
    tt = T_PROG0
    while tt < T_PROG1:
        m.tone(tt, 0.012, 1300, 0.03, "sq", rel=0.005)
        tt += 0.2
    m.blip(T_DONE, 83, 0.12, 0.08); m.tone(T_DONE + 0.08, 0.4, midi(88), 0.12, "sq", rel=0.25)
    # 장면 5, 6, 7
    for i, t0 in enumerate(FEAT_T):
        m.blip(t0, 72 + [0, 2, 4, 5, 7, 9, 11, 12][i], 0.09)
    for t0, *_ in PLATS:
        m.tone(t0, 0.25, 0, 0.08, "noise", att=0.05, rel=0.1, decay=6, seed=int(t0))
    for i, t0 in enumerate(CHIP_T):
        m.blip(t0, 79 + 2 * i, 0.07, 0.05)
    m.blip(27.6, 84, 0.08); m.blip(28.3, 88, 0.07)

    buf = m.buf
    fade0 = int((DUR - 0.8) * SR)
    for i in range(fade0, len(buf)):
        buf[i] *= (len(buf) - i) / (len(buf) - fade0)
    peak = max(max(buf), -min(buf)) or 1.0
    g = 0.89 * 32767 / peak
    pcm = array.array("h", (int(v * g) for v in buf))
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.tobytes())


# ───────── 만들기 ─────────
def find_ffmpeg():
    p = shutil.which("ffmpeg")
    if p:
        return p
    p = os.path.join(os.environ.get("APPDATA", ""), "Acortube", "bin", "ffmpeg.exe")  # Acortube가 설치해 둔 것
    if os.path.exists(p):
        return p
    sys.exit("ffmpeg를 찾을 수 없어요.")


def main():
    args = sys.argv[1:]
    if args[:1] == ["--preview"]:
        out = args[1]
        os.makedirs(out, exist_ok=True)
        for a in args[2:]:
            render(float(a)).save(os.path.join(out, f"t{float(a):05.2f}.png"))
        return

    video = os.path.join(ROOT, "videos", "acortube-trailer.mp4")
    os.makedirs(os.path.dirname(video), exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "audio.wav")
        print("소리 만드는 중...")
        make_audio(wav)
        cmd = [find_ffmpeg(), "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", wav,
               "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-tune", "animation", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", video]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        total = int(DUR * FPS)
        for i in range(total):
            proc.stdin.write(render(i / FPS).tobytes())
            if i % FPS == 0:
                print(f"\r화면 그리는 중... {i * 100 // total}%", end="", flush=True)
        proc.stdin.close()
        if proc.wait() != 0:
            sys.exit("ffmpeg가 실패했어요.")
    print("\r화면 그리는 중... 100%")
    render(9.8).save(os.path.join(ROOT, "images", "trailer-poster.jpg"), quality=88)
    print("완료:", video)


if __name__ == "__main__":
    main()
