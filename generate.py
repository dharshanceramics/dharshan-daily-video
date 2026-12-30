import asyncio, datetime, os, subprocess, textwrap
from pathlib import Path
import edge_tts, requests
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 15
VOICE = "ta-IN-PallaviNeural"  # free Tamil female voice (Microsoft Edge TTS)
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
OUT = Path("out")
FR = OUT / "frames"
SEG = OUT / "seg"
OUT.mkdir(exist_ok=True)
FR.mkdir(exist_ok=True)
SEG.mkdir(exist_ok=True)

TOPICS = [
    {"hook": "Bathroom-ku glossy tile vaanga poreenga?",
     "body": ["Glossy tile thanni pattaa romba slippery.",
              "Bathroom, kitchen-ku anti-skid or matte select pannunga.",
              "Living room-ku glossy super irukum!"],
     "cta": "Full guide venumna comment-la TILES sollunga!",
     "tags": "#TilesChennai #BathroomTiles #HomeImprovement"},
    {"hook": "Chinna room-la periya tile podalaama?",
     "body": ["Periya tile-la grout line kammi aagum.",
              "Idhu room-ku spacious look kodukkum.",
              "Cut pieces kammi-na waste-um kammi aagum."],
     "cta": "Unga room size sollunga, best tile size solren!",
     "tags": "#TilesChennai #SmallRoomDesign #FlooringIdeas"},
    {"hook": "Tile vaanga pora? Mudhala idha kanakku pannunga!",
     "body": ["Room area-a sq ft-la alandhu kanakku pannunga.",
              "Adhoda 10% extra vaanga, waste-ku.",
              "Builders-ku bulk rate-um kidaikkum."],
     "cta": "Quote venumna WhatsApp pannunga!",
     "tags": "#BuildersChennai #TilesEstimate #HomeConstruction"},
    {"hook": "Kitchen-la enna tile podalaam?",
     "body": ["Stove pakkam heat-resistant tile dhaan best.",
              "Glossy wall tile-la oil stain easy-a poidum.",
              "Floor-ku matte or anti-skid select pannunga."],
     "cta": "Kitchen design venumna comment pannunga!",
     "tags": "#KitchenTiles #TilesChennai #InteriorDesign"},
    {"hook": "Parking-ku glossy tile use pannalaama?",
     "body": ["Mazhai-la glossy tile romba slippery aagum.",
              "Outdoor-ku anti-skid rating check pannunga.",
              "Vaasal-ku strong, anti-skid tile dhaan safe."],
     "cta": "Outdoor tile list venumna TILES sollunga!",
     "tags": "#OutdoorTiles #TilesChennai #HomeConstruction"},
]

F_BIG = ImageFont.truetype(BOLD, 74)
F_TXT = ImageFont.truetype(BOLD, 60)
F_BRAND = ImageFont.truetype(BOLD, 48)


def draw_frame(t, text, big):
    img = Image.new("RGB", (W, H), (28, 30, 36))
    d = ImageDraw.Draw(img)
    ts, cols, rows, top = 270, 4, 5, 260
    phase = (t * 0.5) % 1.8 - 0.4  # shine sweeps across the tiles
    for r in range(rows):
        for c in range(cols):
            pos = (c + r) / (cols + rows - 2)
            boost = max(0.0, 1 - abs(pos - phase) * 4) * 70
            v = min(255, int((200 if (r + c) % 2 == 0 else 180) + boost))
            x, y = c * ts, top + r * ts
            d.rounded_rectangle([x + 8, y + 8, x + ts - 8, y + ts - 8],
                                radius=22, fill=(v, v - 10, v - 22))
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(panel).rounded_rectangle([50, 1250, W - 50, 1700], radius=44,
                                            fill=(0, 0, 0, 185))
    img = Image.alpha_composite(img.convert("RGBA"), panel).convert("RGB")
    d = ImageDraw.Draw(img)
    d.text((W // 2, 130), "DHARSHAN CERAMICS", font=F_BRAND, fill="white", anchor="mm")
    wrapped = "\n".join(textwrap.wrap(text, 16 if big else 22))
    d.multiline_text((W // 2, 1475), wrapped, font=F_BIG if big else F_TXT,
                     fill="white", anchor="mm", align="center", spacing=14)
    return img


async def speak(text, path):
    await edge_tts.Communicate(text, VOICE).save(str(path))


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                   "format=duration", "-of", "csv=p=0", str(path)])
    return float(out.decode().strip())


def build(topic):
    scenes = [{"text": topic["hook"], "big": True}]
    scenes += [{"text": b, "big": False} for b in topic["body"]]
    scenes += [{"text": topic["cta"], "big": False}]
    seg_files, fr_no = [], 0
    for i, sc in enumerate(scenes):
        print(f"Scene {i + 1}/{len(scenes)}: {sc['text']}", flush=True)
        raw = SEG / f"raw{i}.mp3"
        asyncio.run(speak(sc["text"], raw))
        d = max(duration(raw) + 0.35, 2.5)
        seg = SEG / f"seg{i}.m4a"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
                        "-af", "apad", "-t", f"{d:.2f}", "-c:a", "aac",
                        "-b:a", "128k", str(seg)], check=True)
        seg_files.append(seg)
        for _ in range(int(round(d * FPS))):
            draw_frame(fr_no / FPS, sc["text"], sc["big"]).save(FR / f"{fr_no:05d}.png")
            fr_no += 1
    lst = SEG / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in seg_files))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lst), "-c", "copy", str(OUT / "audio.m4a")], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
                    "-i", str(FR / "%05d.png"), "-i", str(OUT / "audio.m4a"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "copy",
                    "-shortest", str(OUT / "video.mp4")], check=True)
    print("Video built:", OUT / "video.mp4", flush=True)


def send(topic, path):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat = os.environ["TELEGRAM_CHAT_ID"]
    caption = (f"Today's video (preview)\n\n{topic['hook']}\n\n{topic['tags']}\n\n"
               "Not published yet. Reply to me if you want changes.")
    with open(path, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendVideo",
                          data={"chat_id": chat, "caption": caption},
                          files={"video": f}, timeout=300)
    if r.status_code != 200:
        print("Telegram said:", r.text, flush=True)
        r.raise_for_status()
    print("Sent to Telegram.", flush=True)


if __name__ == "__main__":
    idx = datetime.date.today().toordinal() % len(TOPICS)
    topic = TOPICS[idx]
    print("Today's topic:", topic["hook"], flush=True)
    build(topic)
    send(topic, OUT / "video.mp4")
    print("Done:", topic["hook"], flush=True)
