import asyncio, datetime, functools, os, random, subprocess, textwrap
from pathlib import Path
import edge_tts, requests
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 15
VOICE = "en-IN-NeerjaNeural"   # female Indian English voice, reads Tanglish most naturally
RATE = "-5%"                   # slightly slower, clearer
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
OUT = Path("out")
FR = OUT / "frames"
SEG = OUT / "seg"
for p in (OUT, FR, SEG):
    p.mkdir(exist_ok=True)

# Each scene: (what the voice says, what is shown on screen). First scene is the hook.
TOPICS = [
    {"tags": "#TilesChennai #BathroomTiles #HomeImprovement",
     "scenes": [
        ("Bathroom-ku glossy tile vaanga-poreengala? Careful!", "Bathroom-ku glossy tile vaanga poreengala?"),
        ("Glossy tile thanni pattaa romba slippery aagum.", "Glossy tile thanni pattaa romba slippery"),
        ("Bathroom and kitchen-ku anti-skid or matte tile select pannunga.", "Bathroom, kitchen-ku anti-skid or matte select pannunga"),
        ("Living room-ku glossy tile super-a irukkum.", "Living room-ku glossy super!"),
        ("Full guide venumna comment-la TILES-nu type pannunga.", "Full guide venumna comment-la TILES"),
     ]},
    {"tags": "#TilesChennai #SmallRoomDesign #FlooringIdeas",
     "scenes": [
        ("Chinna room-la periya tile podalaama? Idha paarunga.", "Chinna room-la periya tile podalaama?"),
        ("Periya tile-la grout line kammi, so room spacious-a theriyum.", "Periya tile = kammi grout lines"),
        ("Cut pieces kammi aagum, so waste-um kammi aagum.", "Cut pieces kammi = waste kammi"),
        ("Glossy tile light-a reflect pannum, room bright-a theriyum.", "Glossy = room bright-a theriyum"),
        ("Unga room size sollunga, best tile size solren!", "Room size sollunga, best size solren!"),
     ]},
    {"tags": "#BuildersChennai #TilesEstimate #HomeConstruction",
     "scenes": [
        ("Tile vaanga pora? Mudhala idha kanakku pannunga!", "Tile vaanga pora? Mudhala kanakku pannunga!"),
        ("Room area-a square feet-la alandhu kanakku pannunga.", "Room area-a sq ft-la kanakku pannunga"),
        ("Waste-ku 10 percent extra vaanga.", "Waste-ku 10% extra vaanga"),
        ("Builders-ku bulk rate-um kidaikkum.", "Builders-ku bulk rate kidaikkum"),
        ("Quote venumna WhatsApp pannunga!", "Quote venumna WhatsApp pannunga!"),
     ]},
]

F_HOOK = ImageFont.truetype(BOLD, 84)
F_TXT = ImageFont.truetype(BOLD, 64)
F_BRAND = ImageFont.truetype(BOLD, 52)
COLS, ROWS, SIZE, TOP, GAP = 4, 4, 270, 260, 10
INNER = SIZE - GAP * 2
COLORS = [(236, 229, 216), (214, 204, 186), (190, 178, 160), (160, 148, 132)]


@functools.lru_cache(maxsize=64)
def tile_image(seed):
    """Creates one tile: base colour, soft veins, and a glossy highlight."""
    rnd = random.Random(seed)
    base = COLORS[seed % len(COLORS)]
    t = Image.new("RGB", (INNER, INNER), base)
    d = ImageDraw.Draw(t)
    vein = tuple(max(0, c - 35) for c in base)
    for _ in range(4):
        x0, y0 = rnd.randint(0, INNER), rnd.randint(0, INNER)
        x1, y1 = rnd.randint(0, INNER), rnd.randint(0, INNER)
        d.line([(x0, y0), (x1, y1)], fill=vein, width=rnd.randint(2, 4))
    gloss = Image.new("RGBA", (INNER, INNER), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).polygon([(0, 0), (INNER * 0.7, 0), (0, INNER * 0.7)],
                                  fill=(255, 255, 255, 60))
    return Image.alpha_composite(t.convert("RGBA"), gloss).convert("RGB")


def draw_frame(t_scene, screen, big):
    img = Image.new("RGB", (W, H), (44, 44, 48))  # grout colour
    for r in range(ROWS):
        for c in range(COLS):
            k = r * COLS + c
            p = min(1.0, max(0.0, (t_scene - k * 0.06) / 0.35))  # tiles lay one by one
            if p <= 0:
                continue
            s = max(2, int(INNER * p))
            tile = tile_image((r * 7 + c * 3) % 40).resize((s, s))
            x = c * SIZE + GAP + (INNER - s) // 2
            y = TOP + r * SIZE + GAP + (INNER - s) // 2
            img.paste(tile, (x, y))
    d = ImageDraw.Draw(img)
    d.text((W // 2, 130), "DHARSHAN CERAMICS", font=F_BRAND, fill="white", anchor="mm")
    d.rounded_rectangle([50, 1380, W - 50, 1780], radius=44, fill=(0, 0, 0))
    lines = textwrap.wrap(screen, 15 if big else 21)
    d.multiline_text((W // 2, 1580), "\n".join(lines), font=F_HOOK if big else F_TXT,
                     fill="white", anchor="mm", align="center", spacing=12)
    return img


async def speak(text, path):
    await edge_tts.Communicate(text, VOICE, rate=RATE).save(str(path))


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                   "format=duration", "-of", "csv=p=0", str(path)])
    return float(out.decode().strip())


def build(topic):
    seg_files, fr_no = [], 0
    for i, (voice, screen) in enumerate(topic["scenes"]):
        print(f"Scene {i + 1}/{len(topic['scenes'])}: {screen}", flush=True)
        raw = SEG / f"raw{i}.mp3"
        asyncio.run(speak(voice, raw))
        d = max(duration(raw) + 0.4, 2.5)
        seg = SEG / f"seg{i}.m4a"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
                        "-af", "apad", "-t", f"{d:.2f}", "-c:a", "aac",
                        "-b:a", "128k", str(seg)], check=True)
        seg_files.append(seg)
        big = (i == 0)
        for n in range(int(round(d * FPS))):
            draw_frame(n / FPS, screen, big).save(FR / f"{fr_no:05d}.png")
            fr_no += 1
    lst = SEG / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in seg_files))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lst), "-c", "copy", str(OUT / "audio.m4a")], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
                    "-i", str(FR / "%05d.png"), "-i", str(OUT / "audio.m4a"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-shortest", str(OUT / "video.mp4")], check=True)
    print("Video built", flush=True)


def send(topic, path):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat = os.environ["TELEGRAM_CHAT_ID"]
    hook = topic["scenes"][0][1]
    caption = (f"Today's video (preview)\n\n{hook}\n\n{topic['tags']}\n\n"
               "Not published yet. Reply to me if you want changes.")
    with open(path, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendVideo",
                          data={"chat_id": chat, "caption": caption},
                          files={"video": f}, timeout=300)
    if r.status_code != 200:
        print("Telegram said:", r.text, flush=True)
        r.raise_for_status()
    print("Sent to Telegram", flush=True)


if __name__ == "__main__":
    idx = datetime.date.today().toordinal() % len(TOPICS)
    topic = TOPICS[idx]
    print("Today's topic:", topic["scenes"][0][1], flush=True)
    build(topic)
    send(topic, OUT / "video.mp4")
    print("Done", flush=True)
