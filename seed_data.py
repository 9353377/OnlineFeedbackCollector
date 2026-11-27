"""Optional: fill the database with demo feedback so the dashboard has something to show.

Usage:  python seed_data.py        (adds 40 sample rows)
        python seed_data.py 100    (adds 100)
"""
import random
import sqlite3
import sys
from datetime import datetime, timedelta

from app import app, init_db

NAMES = ["Aarav Shah", "Meera Nair", "Rohan Gowda", "Sneha Patil", "Kiran Rao", "Divya Hegde",
         "Arjun Kulkarni", "Pooja Bhat", "Imran Khan", "Ananya Iyer", "Vikram Joshi", "Neha Desai"]
COMMENTS = {
    5: ["Excellent sessions, the examples were very clear.", "Loved the hands-on projects!",
        "Great mentors and well-organised schedule."],
    4: ["Good content overall, a few topics moved too fast.", "Helpful faculty and good lab access."],
    3: ["Average experience. More practice time would help.", "Content was fine but the pace was uneven."],
    2: ["Wi-Fi in the lab kept dropping and slowed us down.", "Needed more detailed study material."],
    1: ["Sessions were disorganised and often started late.", "Very disappointed with the support."],
}

def main(count):
    init_db()
    db = sqlite3.connect(app.config["DATABASE"])
    for _ in range(count):
        rating = random.choices([1, 2, 3, 4, 5], weights=[1, 2, 3, 5, 6])[0]
        name = random.choice(NAMES)
        email = name.lower().replace(" ", ".") + "@example.com"
        when = datetime.now() - timedelta(days=random.randint(0, 20), hours=random.randint(0, 23),
                                          minutes=random.randint(0, 59))
        db.execute("INSERT INTO Feedback (name, email, rating, comments, date_submitted) VALUES (?,?,?,?,?)",
                   (name, email, rating, random.choice(COMMENTS[rating]), when.strftime("%Y-%m-%d %H:%M:%S")))
    db.commit(); db.close()
    print(f"Added {count} sample feedback rows.")

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 40)
