# Nexdaisy 🌼🔗

### About  
Online governance "daisy chain" that tracks biased data from source to model. Star rating system allows registered users to rate the integrity of datasets and filter various pathways through the data pipeline/chain of custody. Built for Streamlit using Python with SQLite storage. Users can inspect provenance and submit one five-star integrity rating per dataset. Each user's updated rating replaces their previous one, and the catalog shows the aggregate.

#

### Required Technologies  
Python 3.11+
# 

### Packages
```
streamlit==1.45.1  
requests>=2.32,<3  
```
#

### Installation

## Option 1: Access via Streamlit (Recommended)  

Access https://nexdaisy.streamlit.app/ and wake up the app to use a fully-deployed prototype.

## Option 2: Run Locally

From the Nexdaisy folder, run these commands:

    python -m pip install -r requirements.txt
    python store.py --demo
    python -m streamlit run app.py

Open http://127.0.0.1:8501 and sign in with the demo credentials printed in the terminal. For a named account, run this command and enter a password when prompted:

    python store.py you@company.example

Use a password with at least 12 characters. Accounts and ratings persist in nexdaisy.sqlite3. Set NEXDAISY_DB to choose another database file. The six demo datasets and their organizations, contacts, source links, dates, and ratings context are for educational purposes, only.

## Connect an API

Set NEXDAISY_API_URL before starting Streamlit. For bearer authentication, set NEXDAISY_API_TOKEN and use HTTPS. Credentials stay in the server process environment. The portal requests updated catalog data every nine seconds and retains each session's last successful snapshot if a request fails.

The endpoint must return a JSON object with a datasets array. Each dataset needs string fields named id, name, industry, organization, creator, status, model, contact, source_url, updated_at, version, and description, plus a checkpoints array. Dataset status accepts Verified, In review, or Flagged. Checkpoint status accepts Completed, Pending, or Blocked. Each checkpoint needs stage, actor, status, note, and timestamp fields. Timestamps must include a timezone. Pending and blocked checkpoint timestamps may be empty. Use stable IDs to preserve ratings across refreshes.

## Deployment Notes

Nexdaisy uses operator-provisioned accounts, salted PBKDF2-SHA256 password hashes, a five-failure temporary login lock, and eight-hour sessions. A shared deployment needs managed identity boundaries and a production database. The app displays audit events supplied by the upstream pipeline. Event capture and tamper-evident storage need to be provided by that pipeline.
