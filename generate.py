import asyncio, datetime, os, subprocess, textwrap
from pathlib import Path
import edge_tts, requests
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 15
VOICE = "ta-IN-PallaviNeural"  # free Tamil female voice
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
OUT = Path("out")
FR = OUT / "frames"
SEG = OUT / "seg"
for p in (OUT, FR, SEG):
    p.mkdir(exist_ok=True)

# Each scene: (spoken Tamil script, on-screen Tanglish). First scene is the hook.
TOPICS = [
    {"tags": "#TilesChennai #BathroomTiles #HomeImprovement",
     "scenes": [
        ("பாத்ரூமுக்கு பளபளப்பான டைல்ஸ் வாங்கப் போகிறீர்களா?", "Bathroom-ku glossy tile vaanga poreenga?"),
        ("பளபளப்பான டைல் தண்ணீர் பட்டால் மிகவும் வழுக்கும்.", "Glossy tile thanni pattaa romba slippery"),
        ("பாத்ரூம், கிச்சனுக்கு ஆன்டி-ஸ்கிட் அல்லது மேட் டைல் தேர்ந்தெடுங்கள்.", "Bathroom, kitchen-ku anti-skid or matte select pannunga"),
        ("ஹால் அறைக்கு பளபளப்பான டைல் அருமையாக இருக்கும்.", "Living room-ku glossy super!"),
        ("முழு வழிகாட்டி வேண்டுமா? கமெண்டில் TILES என்று எழுதுங்கள்.", "Full guide venumna comment-la TILES!"),
     ]},
    {"tags": "#TilesChennai #SmallRoomDesign #FlooringIdeas",
     "scenes": [
        ("சிறிய அறையில் பெரிய டைல் போடலாமா?", "Chinna room-la periya tile podalaama?"),
        ("பெரிய டைல்களில் கிராவுட் கோடுகள் குறைவாக இருக்கும்.", "Periya tile = kammi grout lines"),
        ("இது அறைக்கு விசாலமான தோற்றம் தரும்.", "Spacious look kodukkum"),
        ("கட் பீஸ் குறைவதால் வீணாவதும் குறையும்.", "Cut pieces kammi = waste kammi"),
        ("உங்கள் அறை அளவைச் சொல்லுங்கள், சிறந்த டைல் அளவு சொல்கிறேன்!", "Room size sollunga, best tile size solren!"),
     ]},
    {"tags": "#BuildersChennai #TilesEstimate #HomeConstruction",
     "scenes": [
        ("டைல் வாங்கப் போகிறீர்களா? முதலில் இதைக் கணக்கிடுங்கள்!", "Tile vaanga pora? Mudhala idha kanakku pannunga!"),
        ("அறையின் பரப்பளவை சதுர அடியில் கணக்கிடுங்கள்.", "Room area-a sq ft-la kanakku pannunga"),
        ("வீணாவதற்கு 10 சதவீதம் கூடுதலாக வாங்குங்கள்.", "Extra 10% vaanga, waste-ku"),
        ("பில்டர்களுக்கு மொத்த விலையும் கிடைக்கும்.", "Builders-ku bulk rate kidaikkum"),
        ("மேற்கோள் வேண்டுமா? வாட்ஸ்அப் செய்யுங்கள்!", "Quote venumna WhatsApp pannunga!"),
     ]},
    {"tags": "#KitchenTiles #TilesChennai #InteriorDesign",
     "scenes": [
        ("சமையலறையில் என்ன டைல் போடலாம்?", "Kitchen-la enna tile podalaam?"),
        ("அடுப்பு அருகில் வெப்பம் தாங்கும் டைல்தான் சிறந்தது.", "Stove pakkam heat-resistant tile best"),
        ("பளபளப்பான சுவர் டைலில் எண்ணெய்க் கறை எளிதில் போகும்.", "Glossy wall-la oil stain easy-a poidum"),
        ("தரைக்கு மேட் அல்லது ஆன்டி-ஸ்கிட் தேர்ந்தெடுங்கள்.", "Floor-ku matte or anti-skid select pannunga"),
        ("கிச்சன் டிசைன் வேண்டுமா? கமெண்ட் செய்யுங்கள்!", "Kitchen design venumna comment pannunga!"),
     ]},
    {"tags": "#OutdoorTiles #TilesChennai #HomeConstruction",
     "scenes": [
        ("கார் பார்க்கிங்கிற்கு பளபளப்பான டைல் பயன்படுத்தலாமா?", "Parking-ku glossy tile use pannalaama?"),
        ("மழையில் பளபளப்பான டைல் மிகவும் வழுக்கும்.", "Mazhai-la glossy = romba slippery"),
        ("வெளிப்புறத்திற்கு ஆன்டி-ஸ்கிட் தரம் சரிபாருங்கள்.", "Outdoor-ku anti-skid rating check pannunga"),
        ("வாசலுக்கு உறுதியான ஆன்டி-ஸ்கிட் டைல்தான் பாதுகாப்பானது.", "Vaasal-ku strong anti-skid tile safe"),
        ("வெளிப்புற டைல் பட்டியல் வேண்டுமா? TILES என்று எழுதுங்கள்!", "Outdoor tile list venumna TILES!"),
     ]},
]

F_HOOK = ImageFont.truetype(BOLD, 84)
F_TXT = ImageFont.truetype(BOLD, 64)
F_BRAND = ImageFont.truetype(BOLD, 52)
COLS, ROWS, SIZE, TOP = 4, 4, 270, 260


import functools, random

PALETTE = [(238, 231, 218), (220, 210, 192), (196, 184, 166), (168, 156, 142)]


@functools.lru_cache(maxsize=64)
def tile_image(size, seed):
    rnd = random.Random(seed)
    base = PALETTE[seed % len(PALETTE)]
    t = Image.new("RGB", (size, size), base)
    td = ImageDraw.Draw(t)
    shade = tuple(max(0, c - 30) for c in base)
    for _ in range(3):  # soft marble-like veins
        x0, y0 = rnd.randint(0, size), rnd.randint(0, size)
        x1, y1 = rnd.randint(0, size), rnd.randint(0, size)
        td.line([(x0, y0), (x1, y1)], fill=shade, width=rnd.randint(2, 5))
    ov = Image.new("RGBA", (size, size), (0, 0, 0, 0))  # glossy light on top-left
    ImageDraw.Draw(ov).polygon([(0, 0), (size * 0.65, 0), (0, size * 0.65)],
                               fill=(255, 255, 255, 55))
    return Image.alpha_composite(t.convert("RGBA"), ov).convert("RGB")


def draw_frame(t_all, t_scene, screen, big):
    img = Image.new("RGB", (W, H), (46, 46, 50))  # grout colour
    gap = 10
    inner = SIZE - gap * 2
    for r in range(ROWS):
        for c in range(COLS):
            k = r * COLS + c
            p = min(1.0, max(0.0, (t_scene - k * 0.06) / 0.35))  # tiles lay one by one
            if p <= 0:
                continue
            s = max(2, int(inner * p))
            tile = tile_image(inner, (r * 7 + c * 3) % 40).resize((s, s))
            x = c * SIZE + (SIZE - s) // 2
            y = TOP + r * SIZE + (SIZE - s) // 2
            img.paste(tile, (x, y))
    d = ImageDraw.Draw(img)
    d.text((W // 2, 130), "DHARSHAN CERAMICS", font=F_BRAND, fill="white", anchor="mm")
    d.rounded_rectangle([50, 1380, W - 50, 1780], radius=44, fill=(0, 0, 0))
    lines = textwrap.wrap(screen, 15 if big else 21)
    d.multiline_text((W // 2, 1580), "\n".join(lines), font=F_HOOK if big else F_TXT,
                     fill="white", anchor="mm", align="center", spacing=12)
    return img


async def speak(text, path):
    await edge_tts.Communicate(text, VOICE).save(str(path))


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
            draw_frame(fr_no / FPS, n / FPS, screen, big).save(FR / f"{fr_no:05d}.png")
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
