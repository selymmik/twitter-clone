# Twitter_2 🐦

A small campus-board social app experiment

> **Community name:** Twitter_2  

**Live site:** https://YOUR-APP-NAME.onrender.com   ← replace with your Render URL

---

## Features to grade

| Feature | Points |
|---|---|
| Edit & delete posts — owner-only, edits are marked "(edited)" | 5 |
| Search posts — SQL `LIKE`, shows a "no results" message | 5 |
| Replies — reply to any post, shown labeled "reply to <author>" | 5 |
| **Total** | **15** |

All core routes (login, logout, create account with an 18+ check, posting, and the
home feed) use parameterized SQL (`?` placeholders), not string-built queries.

---

## Setup

From the project folder, in a virtual environment:

### 1. Install dependencies
```
pip install -r requirements.txt
```

### 2. Initialize the database
```
python db_create.py
```
Creates `social.db` from `schema.sql`, including the sample accounts and posts.
(It skips if `social.db` already exists — delete that file first to rebuild from scratch.)

### 3. Run the server
```
uvicorn app:app --reload
```
Then open http://127.0.0.1:8000

### 4. Run the tests (separate database)
```
pytest
```
The tests build their own throwaway database through `create_app(database_path=...)`,
so running them never touches your real `social.db`.

---

## Sample accounts

Seeded automatically whenever the database is created (from `schema.sql`):

| Username | Password |
|---|---|
| quail | acorn |
| wren  | thistle |
| finch | poppy |

### Recreating data after a Render reset
Render's filesystem is temporary, so the database rebuilds from `schema.sql` every
time the service restarts — the three accounts and their posts above come back
automatically. To add more demo data, just register new accounts through the
**Sign up** page.