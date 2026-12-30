# File: app.py
# Program: Nexdaisy data lineage portal
# Author: Bernadette Burks via Codex
# Created: 12-27-2026
# Description: Streamlit app for exploring dataset provenance, integrity ratings, and checkpoints from source to model.

# Import standard libraries
import json
import os
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

# Import third-party libraries
import requests
import streamlit as st

# Import local modules
from store import RATING_LABELS as LABELS, authenticate, initialize, ratings_for, save_rating

# Stages and sample datasets for demonstration purposes
STAGES = (
    ("Source registration", "Data steward", "Recorded origin, owner and source reference."),
    ("Ingestion", "Data engineering", "Captured the source snapshot and checked the schema."),
    ("Integrity review", "Data governance", "Reviewed coverage, representation and missing values."),
    ("Feature preparation", "ML engineering", "Versioned transformations and prepared model inputs."),
    ("Model consumption", "Model operations", "Linked the dataset version to the model registry."),
)
SAMPLES = (
    ("claims", "Claims adjudication records", "Insurance", "Northline Mutual", "Northline Claims Analytics", "Verified", 5, "Claims Risk Scoring v2.4"),
    ("grid", "Regional grid telemetry", "Energy", "Meridian Grid", "Grid Operations", "Verified", 5, "Load Forecast v3.1"),
    ("mobility", "Urban mobility observations", "Transportation", "Civic Mobility Lab", "Mobility Research", "In review", 3, "Demand Forecast v1.8"),
    ("trials", "Clinical trial outcomes", "Healthcare", "Aster Research", "Clinical Data Office", "Verified", 5, "Trial Evidence Classifier v2.1"),
    ("supplier", "Supplier carbon disclosures", "Manufacturing", "Fieldstone Industries", "Sustainability Office", "Flagged", 2, "Supplier Risk Classifier v1.3"),
    ("retail", "Retail demand signals", "Retail", "Orchard Commerce", "Demand Intelligence", "In review", 4, "Inventory Forecast v4.0"),
)

# Catalog Demonstration and API Fetching Functions
def catalog_demo():
    records = []
    for index, (key, name, industry, organization, creator, status, completed, model) in enumerate(SAMPLES):
        day = 24 - index
        checkpoints = []
        for step, (stage, actor, note) in enumerate(STAGES):
            point_status = "Completed" if step < completed else ("Blocked" if status == "Flagged" and step == completed else "Pending")
            checkpoints.append({
                "stage": stage, "actor": actor, "note": note if point_status == "Completed" else "Awaiting governance clearance.",
                "status": point_status,
                "timestamp": f"2026-11-{day:02d}T{9 + step:02d}:30:00Z" if point_status == "Completed" else ""
            })
        records.append({
            "id": key, "name": name, "industry": industry, "organization": organization, "creator": creator,
            "status": status, "model": model, "contact": f"{key}@nexdaisy.example",
            "source_url": f"https://example.com/datasets/{key}", "updated_at": f"2026-11-{day:02d}T14:30:00Z",
            "version": f"v1.{index + 1}", "description": f"Synthetic {industry.lower()} data illustrating provenance at {organization}.",
            "checkpoints": checkpoints
        })
    return records

# Date formatting functions
def date_value(value, pattern="%d %b %Y"):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("API timestamps need a timezone.")
    return parsed.astimezone(timezone.utc).strftime(pattern)

# Parsing and fetching functions for the catalog API
def parse_catalog(payload):
    rows = payload.get("datasets") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Expected a datasets array.")
    ids = set()
    for row in rows:
        required = ("id", "name", "industry", "organization", "creator", "status", "model", "contact", "source_url", "updated_at", "version", "description")
        if not isinstance(row, dict) or any(not isinstance(row.get(key), str) or not row[key].strip() for key in required):
            raise ValueError("Feed record is missing required text.")
        url = urlsplit(row["source_url"])
        if row["id"] in ids or row["status"] not in {"Verified", "In review", "Flagged"} or url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
            raise ValueError("Invalid identifier, status or URL.")
        ids.add(row["id"])
        date_value(row["updated_at"])
        if not isinstance(row.get("checkpoints"), list):
            raise ValueError("Expected a checkpoint array.")
        for point in row["checkpoints"]:
            if not isinstance(point, dict) or any(not isinstance(point.get(key), str) or not point[key].strip() for key in ("stage", "actor", "status", "note")):
                raise ValueError("Invalid checkpoint.")
            if point["status"] not in {"Completed", "Pending", "Blocked"}:
                raise ValueError("Invalid checkpoint status.")
            stamp = point.get("timestamp")
            if not isinstance(stamp, str) or (point["status"] == "Completed" and not stamp):
                raise ValueError("Invalid checkpoint timestamp.")
            if stamp:
                date_value(stamp)
    return rows

@st.cache_data(ttl=8, show_spinner=False)
def fetch(url, token):
    target = urlsplit(url)
    if target.scheme not in {"http", "https"} or not target.hostname or target.username or target.password or (token and target.scheme != "https"):
        raise ValueError("Use a valid HTTPS endpoint for authenticated API feeds.")
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with requests.get(url, headers=headers, timeout=(2, 3), allow_redirects=False, stream=True) as response:
        if response.status_code != 200:
            raise ValueError("Catalog API returned an unexpected status.")
        body = bytearray()
        for chunk in response.iter_content(32768):
            body.extend(chunk)
            if len(body) > 5_000_000:
                raise ValueError("Catalog response is too large.")
    return parse_catalog(json.loads(body)), datetime.now(timezone.utc)

# Loading the catalog, rendering templates, and managing user sessions
def load_catalog():
    url = os.getenv("NEXDAISY_API_URL")
    if not url:
        return catalog_demo(), datetime.now(timezone.utc), False, False
    try:
        rows, checked = fetch(url, os.getenv("NEXDAISY_API_TOKEN"))
        st.session_state.catalog_snapshot = (rows, checked)
        return rows, checked, True, False
    except (OSError, ValueError, requests.RequestException):
        rows, checked = st.session_state.get("catalog_snapshot", ([], None))
        return rows, checked, True, True

def render(template, **values):
    st.html(template.format(**{key: escape(str(value), quote=True) for key, value in values.items()}))

def sign_out():
    st.session_state.clear()
    st.rerun()

def sign_in():
    left, panel, right = st.columns([1, 1.4, 1])
    with panel:
        st.html('<div class="signin"><div class="brand"><span>✿</span> NEXDAISY</div><h1>Data you can trace.</h1><p>Explore dataset provenance, integrity ratings, and every checkpoint from source to model.</p></div>')
        with st.form("signin"):
            email = st.text_input("Work email", placeholder="you@company.com", max_chars=254)
            password = st.text_input("Password", type="password", max_chars=256)
            submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)
        if submitted:
            if authenticate(email, password):
                st.session_state.email = email.strip().lower()
                st.session_state.signed_in_at = datetime.now(timezone.utc)
                st.rerun()
            st.error("Sign-in failed. Check your credentials or try again in a few minutes.")

# Badge rendering, catalog view, and trail view functions
def badge(status):
    colors = {"Verified": "good", "In review": "review", "Flagged": "flag"}
    render('<span class="badge {color}">{status}</span>', color=colors[status], status=status)

def open_trail(key):
    st.session_state.selected_dataset = key
    st.session_state.view = "Custody trail"

def catalog_view(rows, ratings):
    c_search, c_industry, c_status, c_sort = st.columns([2.2, 1.25, 1.2, 1.3])
    with c_search:
        search = st.text_input("Find datasets", placeholder="Search name, owner, or model")
    with c_industry:
        industry = st.selectbox("Industry", sorted({row["industry"] for row in rows}), index=None, placeholder="All industries")
    with c_status:
        status = st.selectbox("Status", ["Verified", "In review", "Flagged"], index=None, placeholder="All statuses")
    with c_sort:
        sort = st.selectbox("Sort by", ["Recently updated", "Name A–Z", "Highest integrity"])
    query = search.casefold().strip()
    visible = [row for row in rows if (not industry or row["industry"] == industry) and (not status or row["status"] == status)
               and any(query in row[field].casefold() for field in ("name", "organization", "creator", "model", "industry"))]
    visible.sort(key=lambda row: row["name"].casefold())
    if sort == "Recently updated":
        visible.sort(key=lambda row: datetime.fromisoformat(row["updated_at"].replace("Z", "+00:00")), reverse=True)
    elif sort == "Highest integrity":
        visible.sort(key=lambda row: ratings.get(row["id"], (0,))[0], reverse=True)
    st.caption(f"Showing {len(visible)} of {len(rows)} datasets")
    if not visible:
        st.info("No datasets match these filters.")
        return
    widths = [3, 1.35, 1.15, 1.15, 1.2]
    with st.container(border=True):
        headers = st.columns(widths, vertical_alignment="center")
        for column, title in zip(headers, ("Dataset", "Industry", "Status", "Integrity", "Custody")):
            with column:
                render('<span class="table-label">{title}</span>', title=title)
        for row in visible:
            st.html('<div class="row-line"></div>')
            c_name, c_industry, c_status, c_score, c_action = st.columns(widths, vertical_alignment="center")
            with c_name:
                render('<div class="dataset"><strong>{name}</strong><small>{organization} · {version}</small></div>',
                       name=row["name"], organization=row["organization"], version=row["version"])
            with c_industry:
                render('<div class="cell">{industry}</div>', industry=row["industry"])
            with c_status:
                badge(row["status"])
            with c_score:
                average, count, _ = ratings.get(row["id"], (0, 0, None))
                render('<div class="cell"><span class="star">★</span> {score}</div>',
                       score=f"{average:.1f} ({count})" if count else "Unrated")
            with c_action:
                st.button("View trail", key=f"trail-{row['id']}", on_click=open_trail, args=(row["id"],))

def trail_view(rows, ratings):
    options = {row["id"]: row for row in rows}
    if not options:
        st.info("The custody trail will appear once the catalog is available.")
        return
    if st.session_state.get("dataset") not in options:
        st.session_state.dataset = next(iter(options))
    key = st.selectbox("Dataset", options, format_func=lambda item: options[item]["name"], key="dataset")
    row = options[key]
    main, meta = st.columns([1.65, 1])
    with main:
        with st.container(border=True):
            st.subheader(row["name"])
            badge(row["status"])
            render('<p class="description">{description}</p>', description=row["description"])
            st.subheader("Chain of custody")
            points = row["checkpoints"]
            completed = sum(point["status"] == "Completed" for point in points)
            if points:
                st.progress(completed / len(points), text=f"{completed} of {len(points)} checkpoints completed")
            for point in points:
                when = date_value(point["timestamp"], "%d %b %Y · %H:%M UTC") if point["timestamp"] else "No timestamp"
                render("""<div class="checkpoint {state}"><div class="point"></div><div>
                    <div class="point-title"><strong>{stage}</strong><span>{status}</span></div>
                    <small>{actor} · {when}</small><p>{note}</p></div></div>""",
                    state=point["status"].lower(), stage=point["stage"], status=point["status"],
                    actor=point["actor"], when=when, note=point["note"])
    with meta:
        with st.container(border=True):
            st.subheader("Provenance")
            details = (("Provider", row["organization"]), ("Creator", row["creator"]), ("Business contact", row["contact"]),
                       ("Dataset version", row["version"]), ("Last updated", date_value(row["updated_at"])),
                       ("Linked AI model", row["model"]))
            for title, value in details:
                render('<div class="detail"><span>{title}</span><strong>{value}</strong></div>', title=title, value=value)
            st.link_button("Open source reference", row["source_url"], use_container_width=True)
        with st.container(border=True):
            st.subheader("Integrity rating")
            average, count, own = ratings.get(key, (0, 0, None))
            st.caption(f"{average:.1f} out of 5 · {count} ratings" if count else "No ratings yet")
            widget = f"stars-{key}"
            def rate():
                stars = st.session_state[widget]
                save_rating(st.session_state.email, key, stars)
                st.session_state.rating_notice = f"{stars} out of 5 · {LABELS[stars - 1]}"
            st.radio("Your rating", range(1, 6), index=own - 1 if own else None, horizontal=True,
                     format_func=lambda stars: f"★ {stars}", key=widget, on_change=rate,
                     help=" · ".join(f"{index} star: {label}" for index, label in enumerate(LABELS, 1)))
            if own:
                st.caption(LABELS[own - 1])
            if message := st.session_state.pop("rating_notice", None):
                st.toast(message, icon="⭐")

# Portal rendering and session management
@st.fragment(run_every="9s")
def portal():
    if datetime.now(timezone.utc) - st.session_state.signed_in_at > timedelta(hours=8):
        sign_out()
    rows, checked, connected, stale = load_catalog()
    ratings = ratings_for(st.session_state.email)
    render('<div class="feed"><span class="pulse {state}"></span>{mode}<span class="feed-time">{time}</span></div>',
           state="stale" if stale else "live", mode="Connected feed" if connected else "Demo catalog",
           time=checked.strftime("%H:%M:%S UTC") if checked else "Awaiting feed")
    if stale:
        st.warning("Feed unavailable. Showing the last successful snapshot." if checked else "Feed unavailable. Waiting for a successful response.")
    view = st.radio("Portal view", ["Dataset catalog", "Custody trail"], key="view", horizontal=True, label_visibility="collapsed")
    if view == "Custody trail":
        trail_view(rows, ratings)
        return
    metrics = (("Tracked datasets", len(rows)), ("Verified datasets", sum(row["status"] == "Verified" for row in rows)),
               ("Checkpoints recorded", sum(p["status"] == "Completed" for row in rows for p in row["checkpoints"])),
               ("Connected models", len({r["model"] for r in rows if any(p["stage"].casefold() == "model consumption" and p["status"] == "Completed" for p in r["checkpoints"])})))
    for column, (title, value) in zip(st.columns(4), metrics):
        with column:
            render('<div class="metric"><span>{title}</span><strong>{value}</strong></div>', title=title, value=value)
    st.subheader("Browse datasets")
    catalog_view(rows, ratings)

# Main entry point for the Streamlit app
st.set_page_config(page_title="Nexdaisy | Data You Can Trace", page_icon=":cherry_blossom:", layout="wide")
st.html(Path(__file__).with_name("style.css"))
initialize()
if not st.session_state.get("email"):
    sign_in()
    st.stop()
with st.sidebar:
    st.html('<div class="brand"><span>✿</span> NEXDAISY</div><div class="brand-sub">DATA LINEAGE PORTAL</div>')
    st.divider()
    st.caption("Signed in as")
    render('<div class="account">{email}</div>', email=st.session_state.email)
    st.button("Sign out", use_container_width=True, on_click=sign_out)
st.html("""<div class="hero"><div class="eyebrow">DATA GOVERNANCE</div>
<h1>Data Chain of Custody</h1>
<p>Follow each dataset from its original source through the checkpoints that connect it to an AI model.</p>
<div aria-hidden="true" class="hero-mark">✿</div></div>""")
portal()
