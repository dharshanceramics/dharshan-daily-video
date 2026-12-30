import asyncio, datetime, functools, os, random, subprocess, textwrap
from pathlib import Path
import edge_tts, requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 15
VOICE = "en-IN-NeerjaNeural"
RATE = "-5%"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
OUT = Path("out")
FR = OUT / "frames"
SEG = OUT / "seg"
for p in (OUT, FR, SEG):
    p.mkdir(exist_ok=True)

GOLD = (201, 163, 90)
GROUT = (58, 56, 54)
PALETTES = [
    ((244, 239, 230), (228, 220, 204)),  # cream
    ((206, 194, 176), (184, 170, 150)),  # beige
    ((120, 126, 136), (92, 98, 108)),    # slate grey
    ((226, 206, 176), (204, 180, 146)),  # warm sand
]

TOPICS = [
    {"tags": "#TilesChennai #BathroomTiles #HomeImprovement",
     "compare": [("Glossy", "slippery when wet", False),
                 ("Anti-skid matte", "safe grip", True)],
     "scenes": [
        ("Bathroom-ku glossy tile vaanga poreenga? Careful!", "Bathroom-ku glossy tile vaanga poreenga?"),
        ("Glossy tile thanni pattaa romba slippery aagum.", "Glossy tile thanni pattaa romba slippery"),
        ("Bathroom and kitchen-ku anti-skid or matte tile select pannunga.", "Bathroom, kitchen-ku anti-skid or matte select pannunga"),
        ("Living room-ku glossy tile super-a irukkum.", "Living room-ku glossy super!"),
        ("Full guide venumna comment-la TILES nu type pannunga.", "Full guide venumna comment-la TILES"),
     ]},
    {"tags": "#TilesChennai #SmallRoomDesign #FlooringIdeas",
     "compare": [("Small tiles", "more grout lines", False),
                 ("Large tiles", "clean, spacious look", True)],
     "scenes": [
        ("Chinna room-la periya tile podalaama? Idha paarunga.", "Chinna room-la periya tile podalaama?"),
        ("Periya tile-la grout line kammi, so room spacious-a theriyum.", "Periya tile = kammi grout lines"),
        ("Cut pieces kammi aagum, so waste-um kammi aagum.", "Cut pieces kammi = waste kammi"),
        ("Glossy tile light-a reflect pannum, room bright-a theriyum.", "Glossy = room bright-a theriyum"),
        ("Unga room size sollunga, best tile size solren!", "Room size sollunga, best size solren!"),
     ]},
    {"tags": "#BuildersChennai #TilesEstimate #HomeConstruction",
     "compare": [("Without estimate", "tiles run short", False),
                 ("With 10% extra", "no shortage", True)],
     "scenes": [
        ("Tile vaanga pora? Mudhala idha kanakku pannunga!", "Tile vaanga pora? Mudhala kanakku pannunga!"),
        ("Room area-a square feet-la alandhu kanakku pannunga.", "Room area-a sq ft-la kanakku pannunga"),
        ("Waste-ku 10 percent extra vaanga.", "Waste-ku 10% extra vaanga"),
        ("Builders-ku bulk rate-um kidaikkum.", "Builders-ku bulk rate kidaikkum"),
        ("Quote venumna WhatsApp pannunga!", "Quote venumna WhatsApp pannunga!"),
     ]},
]

F_HOOK = ImageFont.truetype(BOLD, 84)
F_BODY = ImageFont.truetype(BOLD, 56)
F_SMALL = ImageFont.truetype(REG, 40)
F_BRAND = ImageFont.truetype(BOLD, 50)

COLS, ROWS, TILE, GROUT_PX = 4, 4, 240, 14
GRID_W = COLS * TILE + (COLS - 1) * GROUT_PX
GRID_H = ROWS * TILE + (ROWS - 1) * GROUT_PX
GRID_X0 = (W - GRID_W) // 2
GRID_Y0 = 300


def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


@functools.lru_cache(maxsize=512)
def tile(size, pal, seed):
    """One tile: colour gradient, marble-style veins and a glossy highlight."""
    rnd = random.Random(seed)
    c1, c2 = PALETTES[pal]
    base = Image.new("RGB", (size, size))
    bd = ImageDraw.Draw(base)
    for y in range(size):
        t = y / (size - 1)
        bd.line([(0, y), (size, y)],
                fill=tuple(int(c1[k] * (1 - t) + c2[k] * t) for k in range(3)))
    vein = tuple(max(0, v - 45) for v in c2)
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for _ in range(3):
        x, y = rnd.uniform(0, size), rnd.uniform(0, size)
        pts = [(x, y)]
        for _ in range(4):
            x += rnd.uniform(-size * 0.25, size * 0.25)
            y += rnd.uniform(-size * 0.25, size * 0.25)
            pts.append((x, y))
        ld.line(pts, fill=vein + (140,), width=rnd.randint(2, 4), joint="curve")
    layer = layer.filter(ImageFilter.GaussianBlur(1))
    img = Image.alpha_composite(base.convert("RGBA"), layer)
    gloss = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).polygon([(0, 0), (size * 0.55, 0), (0, size * 0.55)],
                                  fill=(255, 255, 255, 46))
    return Image.alpha_composite(img, gloss).convert("RGB")


def paste_grid(img, t_scene):
    for r in range(ROWS):
        for c in range(COLS):
            k = r * COLS + c
            p = ease((t_scene - k * 0.05) / 0.4)
            if p <= 0:
                continue
            s = max(4, int(TILE * p))
            t = tile(TILE, (r * 3 + c * 5) % 4, k).resize((s, s), Image.LANCZOS)
            x = GRID_X0 + c * (TILE + GROUT_PX) + (TILE - s) // 2
            y = GRID_Y0 + r * (TILE + GROUT_PX) + (TILE - s) // 2
            img.paste(t, (x, y))


def sweep(img, t_all):
    """A soft light band that moves across the tiles."""
    ov = Image.new("RGBA", (GRID_W, GRID_H), (0, 0, 0, 0))
    x = -GRID_W * 0.6 + (t_all * 260) % (GRID_W * 2.2)
    ImageDraw.Draw(ov).polygon([(x, 0), (x + 140, 0), (x + 460, GRID_H), (x + 320, GRID_H)],
                               fill=(255, 255, 255, 60))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    layer.paste(ov, (GRID_X0, GRID_Y0))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def paste_compare(img, t_scene, labels):
    S, gap = 420, 70
    x0 = (W - (2 * S + gap)) // 2
    y0 = GRID_Y0 + 20
    e = ease(t_scene / 0.6)
    for i in range(2):
        s = max(4, int(S * e))
        t = tile(S, 2 if i == 0 else 3, 100 + i).resize((s, s), Image.LANCZOS)
        off = (S - s) // 2
        img.paste(t, (x0 + i * (S + gap) + off, y0 + off))
    if e >= 0.9 and labels:
        d = ImageDraw.Draw(img)
        for i, (title, sub, good) in enumerate(labels):
            x = x0 + i * (S + gap)
            d.text((x + S // 2, y0 + S + 50), title, font=F_BODY, fill="white", anchor="mm")
            d.text((x + S // 2, y0 + S + 105), sub, font=F_SMALL, fill=(200, 200, 200), anchor="mm")
            cx, cy = x + S - 55, y0 + 55
            d.ellipse([cx - 42, cy - 42, cx + 42, cy + 42],
                      fill=(46, 160, 67) if good else (200, 55, 55))
            if good:
                d.line([(cx - 20, cy), (cx - 6, cy + 15), (cx + 22, cy - 16)],
                       fill="white", width=9, joint="curve")
            else:
                d.line([(cx - 18, cy - 18), (cx + 18, cy + 18)], fill="white", width=9)
                d.line([(cx + 18, cy - 18), (cx - 18, cy + 18)], fill="white", width=9)


def draw_frame(t_scene, t_global, screen, big, kind, labels, progress):
    img = Image.new("RGB", (W, H), (22, 22, 26))
    d = ImageDraw.Draw(img)
    d.text((W // 2, 150), "DHARSHAN CERAMICS", font=F_BRAND, fill=(240, 236, 226), anchor="mm")
    d.rectangle([W // 2 - 60, 196, W // 2 + 60, 200], fill=GOLD)
    if kind == "compare":
        paste_compare(img, t_scene, labels)
    else:
        d.rectangle([GRID_X0 - 12, GRID_Y0 - 12, GRID_X0 + GRID_W + 12, GRID_Y0 + GRID_H + 12],
                    fill=GROUT)
        paste_grid(img, t_scene)
        img = sweep(img, t_global)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([50, 1380, W - 50, 1780], radius=40,
                        fill=(12, 12, 14), outline=GOLD, width=3)
    lines = textwrap.wrap(screen, 16 if big else 22)
    d.multiline_text((W // 2, 1580), "\n".join(lines), font=F_HOOK if big else F_BODY,
                     fill="white", anchor="mm", align="center", spacing=14)
    d.rectangle([80, 1830, W - 80, 1846], fill=(55, 55, 60))
    d.rectangle([80, 1830, 80 + int((W - 160) * min(1, progress)), 1846], fill=GOLD)
    return img


async def speak(text, path):
    await edge_tts.Communicate(text, VOICE, rate=RATE).save(str(path))


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                   "format=duration", "-of", "csv=p=0", str(path)])
    return float(out.decode().strip())


def build(topic):
    scenes = topic["scenes"]
    wavs, durs = [], []
    for i, (voice, screen) in enumerate(scenes):
        print(f"Scene {i + 1}/{len(scenes)}: {screen}", flush=True)
        raw = SEG / f"raw{i}.mp3"
        asyncio.run(speak(voice, raw))
        d = max(duration(raw) + 0.4, 2.5)
        wav = SEG / f"scene{i}.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
                        "-af", "apad", "-t", f"{d:.2f}", "-ar", "44100", "-ac", "1",
                        str(wav)], check=True)
        wavs.append(wav)
        durs.append(d)
    total = sum(durs)
    frames, elapsed = 0, 0.0
    for i, (voice, screen) in enumerate(scenes):
        kind = "compare" if (i == 1 and topic.get("compare")) else "grid"
        labels = topic.get("compare") if kind == "compare" else None
        for n in range(int(round(durs[i] * FPS))):
            t_scene = n / FPS
            draw_frame(t_scene, elapsed + t_scene, screen, i == 0, kind, labels,
                       (elapsed + t_scene) / total).save(FR / f"{frames:05d}.png")
            frames += 1
        elapsed += durs[i]
    lst = SEG / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in wavs))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lst), "-c", "copy", str(OUT / "audio.wav")], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
                    "-i", str(FR / "%05d.png"), "-i", str(OUT / "audio.wav"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                    "-shortest", str(OUT / "video.mp4")], check=True)
    print("Video built", flush=True)


def send(topic, path):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat = os.environ["TELEGRAM_CHAT_ID"]
    hook = topic["scenes"][0][1]
    version = os.environ.get("GITHUB_SHA", "local")[:7]
    caption = (f"Today's video (preview) build {version}\n\n{hook}\n\n{topic['tags']}\n\n"
               "Not published yet. Reply to me if you want changes.")
    with open(path, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendVideo",
                          data={"chat_id": chat, "caption": caption},
                          files={"video": f}, timeout=300)
    if r.status_code != 200:
        print("Telegram said:", r.text, flush=True)
        r.raise_for_status()
    print("Sent to Telegram, build", version, flush=True)


if __name__ == "__main__":
    idx = datetime.date.today().toordinal() % len(TOPICS)
    topic = TOPICS[idx]
    print("Today's topic:", topic["scenes"][0][1], flush=True)
    build(topic)
    send(topic, OUT / "video.mp4")
    print("Done", flush=True)
