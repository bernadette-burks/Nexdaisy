# File: store.py
# Program: Nexdaisy data lineage portal
# Author: Bernadette Burks via Codex
# Created: 12-27-2026
# Description: Streamlit app for exploring dataset provenance, integrity ratings, and checkpoints from source to model.

# Import necessary libraries for database management, password hashing, and command-line argument parsing
import argparse
import getpass
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

# Establish database path, hashing rounds, and rating labels
DATABASE = Path(os.getenv("NEXDAISY_DB") or Path(__file__).with_name("nexdaisy.sqlite3"))
ROUNDS = 600_000
RATING_LABELS = ("Biased Data", "Needs Remediation", "Mixed Evidence", "Reliable Data", "High Integrity")

# Define a context manager for database connections, ensuring proper setup and teardown of the SQLite database
@contextmanager
def database():
    connection = sqlite3.connect(DATABASE, timeout=10)
    try:
        with connection:
            connection.execute("CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY, salt BLOB NOT NULL, digest BLOB NOT NULL)")
            connection.execute("CREATE TABLE IF NOT EXISTS attempts(email TEXT PRIMARY KEY, misses INTEGER NOT NULL, expires REAL NOT NULL)")
            connection.execute("""CREATE TABLE IF NOT EXISTS ratings(
                email TEXT NOT NULL, dataset TEXT NOT NULL, stars INTEGER NOT NULL CHECK(stars BETWEEN 1 AND 5),
                updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(email, dataset))""")
            yield connection
    finally:
        connection.close()

# Define initialization function to set up the database schema if it doesn't already exist
def initialize():
    with database():
        pass

# Define function to create a new user with email and password, validating input and securely storing hashed credentials
def create_user(email, password):
    email = email.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address.")
    if not 12 <= len(password) <= 256:
        raise ValueError("Use a password between 12 and 256 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS)
    with database() as connection:
        connection.execute("INSERT INTO users VALUES (?, ?, ?)", (email, salt, digest))

# Define function to authenticate a user by verifying email and password against stored credentials, implementing rate limiting for failed attempts
def authenticate(email, password):
    email = email.strip().lower()
    if not email or not password or len(email) > 254 or len(password) > 256:
        return False
    with database() as connection:
        now = time.time()
        attempt = connection.execute("SELECT misses, expires FROM attempts WHERE email=?", (email,)).fetchone()
        if attempt and attempt[0] >= 5 and attempt[1] > now:
            return False
        user = connection.execute("SELECT salt, digest FROM users WHERE email=?", (email,)).fetchone()
    salt, expected = user or (bytes(16), bytes(32))
    valid = user is not None and hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS), expected)
    with database() as connection:
        if valid:
            connection.execute("DELETE FROM attempts WHERE email=?", (email,))
        elif user:
            connection.execute("""INSERT INTO attempts VALUES (?, 1, ?)
                ON CONFLICT(email) DO UPDATE SET
                misses=CASE WHEN expires<=? THEN 1 ELSE misses+1 END,
                expires=CASE WHEN expires<=? THEN excluded.expires ELSE expires END""",
                (email, now + 300, now, now))
    return valid

# Define function to retrieve ratings for a given email, returning average ratings, count of ratings, and the user's own rating for each dataset
def ratings_for(email):
    with database() as connection:
        return {key: (average, count, own) for key, average, count, own in connection.execute(
            """SELECT dataset, AVG(stars), COUNT(*), MAX(CASE WHEN email=? THEN stars END)
            FROM ratings GROUP BY dataset""", (email,))}

# Define function to save or update a user's rating for a specific dataset, ensuring that the rating is stored in the database with a timestamp
def save_rating(email, key, stars):
    with database() as connection:
        connection.execute("""INSERT INTO ratings(email,dataset,stars) VALUES(?,?,?)
        ON CONFLICT(email,dataset) DO UPDATE SET stars=excluded.stars,updated=CURRENT_TIMESTAMP""", (email, key, stars))

# Define the main function to handle command-line arguments for creating a new user account, either with a specified email or as a demo account with a random password
def main():
    parser = argparse.ArgumentParser(description="Create a Nexdaisy account.")
    parser.add_argument("email", nargs="?", help="Email for a named account")
    parser.add_argument("--demo", action="store_true", help="Create a demo account with a random password")
    args = parser.parse_args()
    if bool(args.email) == args.demo:
        parser.error("Provide an email or --demo.")
    email = args.email or f"demo-{secrets.token_hex(4)}@nexdaisy.example"
    password = secrets.token_urlsafe(20) if args.demo else getpass.getpass("Password: ")
    if not args.demo and password != getpass.getpass("Confirm password: "):
        parser.exit(1, "Passwords differ.\n")
    try:
        create_user(email, password)
    except (ValueError, sqlite3.IntegrityError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Account created for {email}")
    if args.demo:
        print(f"Demo password: {password}")

# Run the main function if the script is executed directly, allowing for command-line account creation
if __name__ == "__main__":
    main()
