import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA = Path(os.environ.get("VIBE_DATA", Path(__file__).parent.parent / "data"))
SCHEMA = """
create table if not exists shops(id integer primary key, name text not null, google_url text not null default '', keep_days int not null default 30, alert_email text not null default '', unhappy_day text not null default '', owner_wa text not null default '', link_code text not null default '', link_until real not null default 0, created real not null);
create table if not exists users(id integer primary key, login text not null unique, pw text not null, shop_id int not null references shops(id));
create table if not exists sessions(token text primary key, user_id int not null references users(id), expires real not null);
create table if not exists spots(id integer primary key, shop_id int not null references shops(id), name text not null, code text not null unique, question text not null default '', active int not null default 1);
create table if not exists asks(id integer primary key, shop_id int not null references shops(id), spot_id int not null references spots(id), name text not null, token text not null unique, created real not null, opened int not null default 0, answered int not null default 0);
create table if not exists fixes(id integer primary key, shop_id int not null references shops(id), topic text not null, did text not null, created real not null);
create table if not exists visits(device text not null, spot_id int not null references spots(id), day text not null, created real not null, started int not null default 0, refused int not null default 0, recorded int not null default 0, sent int not null default 0, primary key(device, spot_id, day));
create table if not exists reviews(
  id integer primary key, token text not null unique, shop_id int not null references shops(id), spot_id int not null references spots(id),
  device text not null, ip text not null, created real not null, audio text, face text, phone text,
  status text not null, seconds real, text text, confidence real, mood text, sure real, topics text not null default '{}', serious text, by text, shape text not null default '', note text not null default '', share int not null default 0, ask_id int,
  wa text, case_state text not null default '', ask_at real not null default 0, sorted_at real, wa_alerted int not null default 0,
  tries int not null default 0, next_try real not null default 0, phone_changes int not null default 0, alerted int not null default 0, handled int not null default 0, corrected int not null default 0);
create table if not exists talk(id integer primary key, review_id int not null, who text not null, text text not null default '', audio text, at real not null, heard int not null default 0, tries int not null default 0, next_try real not null default 0);
create table if not exists chats(wa text primary key, spot_id int, ask_id int, review_id int, stage text not null default '', lang text not null default 'en', last_in real not null default 0, last_scan real not null default 0, nudged real not null default 0);
create table if not exists wa_in(id text not null unique, body text not null, created real not null, tries int not null default 0, next_try real not null default 0, done int not null default 0);
create table if not exists wa_out(id integer primary key, wa text not null, review_id int, talk_id int, body text not null, status text not null default 'queued', wamid text, created real not null, tries int not null default 0, next_try real not null default 0);
create index if not exists talk_review on talk(review_id);
create index if not exists wa_out_wamid on wa_out(wamid);
create index if not exists reviews_shop on reviews(shop_id, created);
create index if not exists reviews_status on reviews(status);
"""


@contextmanager
def db():
    DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DATA / "vibecheck.db", timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("pragma foreign_keys=on")
    try:
        with c:
            yield c
    finally:
        c.close()


def init():
    with db() as c:
        c.execute("pragma journal_mode=wal")
        c.executescript(SCHEMA)
        # Databases made by an earlier version: add the columns they lack.
        with sqlite3.connect(":memory:") as new:
            new.executescript(SCHEMA)
            for (t,) in new.execute("select name from sqlite_master where type='table'").fetchall():
                have = {x[1] for x in c.execute(f"pragma table_info({t})")}
                for _, name, kind, notnull, default, _ in new.execute(f"pragma table_info({t})").fetchall():
                    if name not in have:
                        c.execute(
                            f"alter table {t} add column {name} {kind}"
                            + (f" not null default {default}" if notnull else "")
                        )
    (DATA / "audio").mkdir(exist_ok=True)
