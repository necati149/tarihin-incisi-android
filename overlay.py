import json, math, os, sys, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

D = os.path.dirname(os.path.abspath(__file__))
FPS, NF = 24, 1440
Wd, Ht = 1080, 1920
F = lambda w, s: ImageFont.truetype(os.path.join(D, 'fonts', f'Montserrat-{w}.ttf'), s)
GOLD = (255, 201, 74)
CYAN = (60, 220, 255)
WHITE = (255, 255, 255)
LABELS = json.load(open(os.path.join(D, 'labels.json')))

def ease(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)

def fade(t, a, b, fi=0.35, fo=0.35):
    if t < a or t > b: return 0.0
    return min(ease((t - a) / fi), ease((b - t) / fo))

CAPS = [
    (5.3, 9.6, "Bugün burası *Türkiye'nin*\n*buğday ambarı:* Konya Ovası"),
    (9.8, 13.0, "Peki *20 bin yıl önce*\nburası nasıldı?"),
    (13.2, 16.8, "Zamanı geri saralım…"),
    (17.0, 22.8, "*Son buzul çağı.*\nİklim soğuk ve yağışlı,\ndağların tepesi buzul."),
    (23.0, 28.8, "Akarsular ovayı doldurdu,\n*dev bir göl* oluştu."),
    (29.0, 33.8, "Göl *4.000 km²'den büyüktü:*\nbugünkü Tuz Gölü'nün\niki katından fazla."),
    (34.0, 37.8, "Bugünkü *Konya* şehrinin\nolduğu yer göl kıyısıydı."),
    (38.0, 42.8, "Buzul çağı sona erdi.\nİklim *ısındı ve kurudu.*"),
    (43.0, 47.8, "Göl yavaş yavaş\n*buharlaştı ve çekildi.*"),
    (48.0, 53.2, "Yaklaşık *9.000 yıl önce*\neski göl tabanında\n*Çatalhöyük* kuruldu."),
    (53.4, 60.5, "Gölün bıraktığı *verimli tortular*\nbugün ovayı Türkiye'nin\nbuğday ambarı yapıyor."),
]

LAB_T = {
    'Konya': [(5.3, 61)],
    'Çumra': [(6.0, 13.0)], 'Karapınar': [(6.2, 13.0)], 'Ereğli': [(6.4, 13.0)],
    'Tuz Gölü': [(6.6, 13.0), (29.3, 34.0)], 'Beyşehir Gölü': [(6.8, 13.0)],
    'Hasan Dağı': [(17.5, 23.0)],
    'Çatalhöyük': [(48.3, 61)],
}

def years_ago(t):
    if t < 13.2: return 0
    if t < 16.8: return 20000 * ease((t - 13.2) / 3.6)
    if t < 38.0: return 20000
    if t < 47.8: return 20000 - 10000 * ease((t - 38.0) / 9.8)
    if t < 53.0: return 10000 - 1000 * ease((t - 48.0) / 5.0)
    if t < 57.0: return 9000 * (1 - ease((t - 53.4) / 3.6))
    return 0

def fmt(n):
    n = int(round(n / 100.0) * 100)
    return f"{n:,}".replace(',', '.')

def rich_lines(text):
    out = []
    for line in text.split('\n'):
        segs = []; bold = False
        for part in re.split(r'(\*)', line):
            if part == '*': bold = not bold; continue
            if part: segs.append((part, bold))
        out.append(segs)
    return out

def shadow_layer(size, drawfn, blur=6, alpha=170):
    m = Image.new('L', size, 0); drawfn(ImageDraw.Draw(m))
    m = m.filter(ImageFilter.GaussianBlur(blur))
    return m.point(lambda v: v * alpha // 255)

def draw_caption(base, text, a, y0, size=54):
    if a <= 0: return
    font = F('ExtraBold', size)
    lines = rich_lines(text)
    lh = int(size * 1.28)
    lay = Image.new('RGBA', base.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay)
    dy = int((1 - a) * 18)
    items = []
    for i, segs in enumerate(lines):
        wsum = sum(dr.textlength(s, font=font) for s, _ in segs)
        x = (Wd - wsum) / 2; y = y0 + i * lh + dy
        for s, b in segs:
            items.append((x, y, s, GOLD if b else WHITE)); x += dr.textlength(s, font=font)
    def sh(d):
        for x, y, s, _ in items: d.text((x + 2, y + 4), s, font=font, fill=255)
    m = shadow_layer(base.size, sh, 7, int(200 * a))
    base.paste(Image.new('RGBA', base.size, (0, 0, 0, 255)), (0, 0), m)
    for x, y, s, c in items:
        dr.text((x, y), s, font=font, fill=c + (int(255 * a),), stroke_width=2, stroke_fill=(0, 0, 0, int(90 * a)))
    base.alpha_composite(lay)

def draw_title(base, t):
    a = fade(t, 0.25, 5.0, 0.6, 0.45)
    if a <= 0: return
    lines = [("KONYA OVASI", F('ExtraBold', 92), GOLD), ("bir zamanlar", F('SemiBold', 58), WHITE), ("DEV BİR GÖLDÜ", F('ExtraBold', 100), WHITE)]
    lay = Image.new('RGBA', base.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay)
    y = 250; items = []
    for i, (s, f, c) in enumerate(lines):
        ai = fade(t, 0.25 + i * 0.35, 5.0, 0.5, 0.45)
        w = dr.textlength(s, font=f)
        items.append(((Wd - w) / 2, y + int((1 - ai) * 25), s, f, c, ai)); y += int(f.size * 1.18)
    def sh(d):
        for x, y, s, f, c, ai in items: d.text((x + 3, y + 5), s, font=f, fill=int(255 * ai))
    m = shadow_layer(base.size, sh, 10, 210)
    base.paste(Image.new('RGBA', base.size, (0, 0, 0, 255)), (0, 0), m)
    for x, y, s, f, c, ai in items:
        dr.text((x, y), s, font=f, fill=c + (int(255 * ai),))
    base.alpha_composite(lay)

def draw_counter(base, t):
    ya = years_ago(t)
    txt = "GÜNÜMÜZ" if ya < 50 else f"{fmt(ya)} YIL ÖNCE"
    a = fade(t, 5.3, 60.5, 0.5, 0.3)
    if a <= 0: return
    f = F('ExtraBold', 40)
    lay = Image.new('RGBA', base.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay)
    w = dr.textlength(txt, font=f); pw = w + 64; ph = 70
    x0 = (Wd - pw) / 2; y0 = 120
    dr.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), radius=35, fill=(12, 20, 32, int(175 * a)), outline=GOLD + (int(230 * a),), width=3)
    dr.text((x0 + 32, y0 + 13), txt, font=f, fill=(GOLD if ya >= 50 else WHITE) + (int(255 * a),))
    base.alpha_composite(lay)

def draw_timeline(base, t):
    a = fade(t, 13.2, 60.5, 0.6, 0.3)
    if a <= 0: return
    ya = years_ago(t)
    lay = Image.new('RGBA', base.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay)
    x0, x1, y = 150, 930, 1500
    dr.rounded_rectangle((x0, y - 4, x1, y + 4), radius=4, fill=(255, 255, 255, int(110 * a)))
    px = x1 - (x1 - x0) * ya / 20000
    dr.rounded_rectangle((px, y - 4, x1, y + 4), radius=4, fill=GOLD + (int(220 * a),))
    for xx in (x0, x1):
        dr.ellipse((xx - 7, y - 7, xx + 7, y + 7), fill=(255, 255, 255, int(200 * a)))
    dr.ellipse((px - 15, y - 15, px + 15, y + 15), fill=GOLD + (int(255 * a),), outline=(20, 20, 20, int(200 * a)), width=3)
    f = F('Bold', 28)
    def lab(s, x, anchor):
        dr.text((x + 2, y + 30), s, font=f, fill=(0, 0, 0, int(150 * a)), anchor=anchor)
        dr.text((x, y + 28), s, font=f, fill=(255, 255, 255, int(235 * a)), anchor=anchor)
    lab("20.000 yıl önce", x0 - 10, 'la'); lab("Bugün", x1 + 10, 'ra')
    base.alpha_composite(lay)

def draw_labels(base, fi, t):
    fr = LABELS[str(fi)]
    lay = Image.new('RGBA', base.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay)
    shad = Image.new('L', base.size, 0); ds = ImageDraw.Draw(shad)
    items = []
    for name, spans in LAB_T.items():
        a = max(fade(t, s, e, 0.5, 0.4) for s, e in spans)
        if a <= 0: continue
        x, y, z = fr[name]
        if z <= 0: continue
        px, py = x * Wd, y * Ht
        edge = min(px / 60, (Wd - px) / 60, (py - 470) / 60, (1420 - py) / 60, 1)
        a *= max(0, min(1, edge))
        if a <= 0: continue
        hl = name == 'Konya' and 34.0 <= t <= 38.0
        hla = fade(t, 34.0, 38.0, 0.4, 0.4) if name == 'Konya' else 0
        size = int(40 + 12 * hla)
        f = F('Bold', size)
        col = tuple(int(WHITE[i] + (GOLD[i] - WHITE[i]) * hla) for i in range(3))
        if name == 'Çatalhöyük': col = GOLD
        r = 9 + 5 * hla
        tw = dr.textlength(name, font=f)
        tx = px + 18 if px + 18 + tw < Wd - 20 else px - 18 - tw
        ty = py - size * 0.62
        items.append((px, py, r, tx, ty, name, f, col, a, hla))
        ds.text((tx + 2, ty + 3), name, font=f, fill=int(255 * a)); ds.ellipse((px - r - 2, py - r - 1, px + r + 2, py + r + 3), fill=int(255 * a))
    if not items: return
    shad = shad.filter(ImageFilter.GaussianBlur(4)).point(lambda v: v * 200 // 255)
    base.paste(Image.new('RGBA', base.size, (0, 0, 0, 255)), (0, 0), shad)
    for px, py, r, tx, ty, name, f, col, a, hla in items:
        if hla > 0:
            rr = r + 14 + 10 * math.sin(t * 6)
            dr.ellipse((px - rr, py - rr, px + rr, py + rr), outline=GOLD + (int(200 * hla * a),), width=4)
        dr.ellipse((px - r, py - r, px + r, py + r), fill=col + (int(255 * a),), outline=(20, 20, 20, int(230 * a)), width=3)
        dr.text((tx, ty), name, font=f, fill=col + (int(255 * a),), stroke_width=2, stroke_fill=(0, 0, 0, int(120 * a)))
    base.alpha_composite(lay)

def draw_legend(base, t):
    a = fade(t, 54.5, 60.5, 0.6, 0.3)
    if a <= 0: return
    lay = Image.new('RGBA', base.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay)
    f = F('Bold', 32); s = "Antik göl kıyısı"
    tw = dr.textlength(s, font=f); w = 70 + 20 + tw
    x0 = (Wd - w) / 2; y = 1415
    dr.rounded_rectangle((x0 - 24, y - 30, x0 + w + 24, y + 30), radius=30, fill=(12, 20, 32, int(170 * a)))
    dr.line((x0, y, x0 + 70, y), fill=CYAN + (int(255 * a),), width=6)
    dr.text((x0 + 90, y), s, font=f, fill=(255, 255, 255, int(255 * a)), anchor='lm')
    base.alpha_composite(lay)

def draw_credit(base, t):
    a = fade(t, 55.0, 60.5, 0.6, 0.3)
    if a <= 0: return
    lay = Image.new('RGBA', base.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(lay)
    f = F('Medium', 21)
    s = "Uydu: Copernicus Sentinel-2 (2024) · Yükselti: Copernicus DEM · Dikey abartı ×4"
    dr.text((Wd / 2 + 1, 1567), s, font=f, fill=(0, 0, 0, int(160 * a)), anchor='ma')
    dr.text((Wd / 2, 1566), s, font=f, fill=(255, 255, 255, int(200 * a)), anchor='ma')
    base.alpha_composite(lay)

# static grading layers
yy = np.linspace(0, 1, Ht)[:, None]
top = np.clip(1 - yy / 0.36, 0, 1) ** 1.6 * 0.62
bot = np.clip((yy - 0.70) / 0.30, 0, 1) ** 1.5 * 0.55
xx = np.linspace(-1, 1, Wd)[None, :]; y2 = np.linspace(-1, 1, Ht)[:, None]
vig = np.clip((np.sqrt(xx ** 2 * 1.0 + y2 ** 2 * 0.55) - 0.55) / 0.7, 0, 1) ** 1.4 * 0.45
GRADE = Image.fromarray((np.clip(np.maximum(np.maximum(top, bot), vig), 0, 1) * 255).astype(np.uint8)).convert('L')
BLACK = Image.new('RGBA', (Wd, Ht), (0, 0, 0, 255))

def compose(fi, src):
    t = fi / FPS
    im = Image.open(src).convert('RGBA')
    im.paste(BLACK, (0, 0), GRADE)
    draw_labels(im, fi, t)
    draw_title(im, t)
    for a_, b_, txt in CAPS:
        draw_caption(im, txt, fade(t, a_, b_), 230)
    draw_counter(im, t)
    draw_timeline(im, t)
    draw_legend(im, t)
    draw_credit(im, t)
    return im.convert('RGB')

if __name__ == '__main__':
    # usage: overlay.py srcdir dstdir frames...
    src, dst = sys.argv[1], sys.argv[2]
    os.makedirs(dst, exist_ok=True)
    for f in [int(x) for x in sys.argv[3].split(',')]:
        compose(f, os.path.join(src, '%04d.png' % f)).save(os.path.join(dst, '%04d.jpg' % f), quality=92)
