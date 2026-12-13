
import json
from pathlib import Path
from getpass import getpass
from werkzeug.security import generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "admin_config.json"

print("\n=== BastiHub Admin Setup ===")

username = input("Enter new admin username: ").strip()

if not username:
    print("Username cannot be empty.")
    raise SystemExit(1)

print("\nPassword type karte waqt characters dikh sakte hain ya nahi bhi.")
print("Agar password prompt par input nahi ho raha, Ctrl+C dabao.")

password = input("Enter new admin password: ")
confirm_password = input("Confirm new admin password: ")

if len(password) < 12:
    print("Password kam se kam 12 characters ka hona chahiye.")
    raise SystemExit(1)

if password != confirm_password:
    print("Passwords match nahi karte.")
    raise SystemExit(1)

config = {
    "username": username,
    "password_hash": generate_password_hash(password)
}

with open(CONFIG_FILE, "w", encoding="utf-8") as file:
    json.dump(config, file, indent=4)

print("\nAdmin account successfully created!")
print("Username:", username)
print("Ab python app.py chala sakte ho.")
