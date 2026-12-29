"""Connect RTG on my iPhone to my Google login.

Logs in with Google in the browser, then shows a QR code for the iPhone's camera.
The code is only drawn on the screen: it isn't saved or sent anywhere.
"""
import json
import tkinter
import urllib.parse

import google_health
import qr


def phone_link():
    client = google_health.load_client()
    google_health.log_in(client)
    login = json.loads(google_health.TOKEN_FILE.read_text(encoding="utf-8"))
    return "scriptable:///run/RTG?" + urllib.parse.urlencode({
        "id": client["client_id"], "secret": client["client_secret"], "login": login["refresh_token"],
    }, quote_via=urllib.parse.quote)


def show(code):
    window = tkinter.Tk()
    window.title("Connect your iPhone to RTG")
    window.configure(bg="white")
    window.attributes("-topmost", True)
    dot = max(3, (window.winfo_screenheight() - 330) // (len(code) + 8))
    side = dot * (len(code) + 8)  # four empty squares on each side
    tkinter.Label(window, text="Scan this with your iPhone’s camera", font=("Segoe UI", 20, "bold"),
                  bg="white", fg="#1b1030").pack(padx=30, pady=(20, 4))
    tkinter.Label(window, text="Then tap the button that opens Scriptable.", font=("Segoe UI", 13),
                  bg="white", fg="#1b1030").pack()
    picture = tkinter.Canvas(window, width=side, height=side, bg="white", highlightthickness=0)
    for r, row in enumerate(code):
        for c, dark in enumerate(row):
            if dark:
                x, y = (c + 4) * dot, (r + 4) * dot
                picture.create_rectangle(x, y, x + dot, y + dot, fill="black", width=0)
    picture.pack()
    tkinter.Label(window, text="This code is your login, so don’t share it or take a picture of it.",
                  font=("Segoe UI", 11), bg="white", fg="#1b1030").pack()
    tkinter.Button(window, text="Done", font=("Segoe UI", 13, "bold"), bg="#1b1030", fg="white", relief="flat",
                   padx=26, pady=6, command=window.destroy).pack(pady=(10, 20))
    window.mainloop()


if __name__ == "__main__":
    try:
        show(qr.make(phone_link()))
    except google_health.HealthError as error:
        raise SystemExit(str(error))
