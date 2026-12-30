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
        print("Telegram said:", r.text)   # shows the reason, without the token
        r.raise_for_status()
