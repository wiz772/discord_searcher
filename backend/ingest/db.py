import psycopg2
from psycopg2 import OperationalError
from dotenv import load_dotenv
import os
import logging

load_dotenv()

DB_NAME  = os.getenv("DB_NAME")
USER     = os.getenv("USER")
PASSWORD = os.getenv("PASSWORD")
HOST     = os.getenv("HOST")
PORT     = int(os.getenv("PORT"))


def get_connection():
    try:
        return psycopg2.connect(
            dbname=DB_NAME,
            user=USER,
            password=PASSWORD,
            host=HOST,
            port=PORT
        )
    except OperationalError as e:
        logging.error(f"Error while connecting to DB: {e}")
        return None


# ── Messages ──────────────────────────────────────────────────────────────────

def insert_messages(messages):
    conn = get_connection()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cursor:
                sql = """
                    INSERT INTO messages (message_id, user_id, guild_id, channel_id, sent_at, content)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (message_id) DO NOTHING
                """
                values = [
                    (m.get('message_id'), m.get('user_id'), m.get('guild_id'),
                     m.get('channel_id'), m.get('sent_at'), m.get('content'))
                    for m in messages
                ]
                cursor.executemany(sql, values)
    except Exception as e:
        logging.error(f"Error while inserting messages: {e}")
    finally:
        conn.close()


# ── Channels ──────────────────────────────────────────────────────────────────

def insert_channels(channels):
    conn = get_connection()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cursor:
                sql = """
                    INSERT INTO channels (channel_id, guild_id, name)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (channel_id) DO NOTHING
                """
                values = [
                    (c.get('channel_id'), c.get('guild_id'), c.get('name'))
                    for c in channels
                ]
                cursor.executemany(sql, values)
    except Exception as e:
        logging.error(f"Error while inserting channels: {e}")
    finally:
        conn.close()


# ── Guilds ────────────────────────────────────────────────────────────────────

def insert_guilds(guilds):
    conn = get_connection()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cursor:
                sql = """
                    INSERT INTO guilds (guild_id, name, icon_url, owner_id)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (guild_id) DO NOTHING
                """
                values = [
                    (g.get('guild_id'), g.get('name'), g.get('icon_url'), g.get('owner_id'))
                    for g in guilds
                ]
                cursor.executemany(sql, values)
    except Exception as e:
        logging.error(f"Error while inserting guilds: {e}")
    finally:
        conn.close()


# ── Guild events (join / leave) ───────────────────────────────────────────────
# Format JSON attendu par event :
# { "user_id": 123, "guild_id": 456, "event_type": "join"|"leave", "occurred_at": "2024-01-01T12:00:00" }

def insert_guild_events(events):
    conn = get_connection()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cursor:
                sql = """
                    INSERT INTO guild_events (user_id, guild_id, event_type, occurred_at)
                    VALUES (%s, %s, %s, %s)
                """
                values = [
                    (e.get('user_id'), e.get('guild_id'),
                     e.get('event_type'), e.get('occurred_at'))
                    for e in events
                ]
                cursor.executemany(sql, values)
    except Exception as e:
        logging.error(f"Error while inserting guild_events: {e}")
    finally:
        conn.close()


# ── Voice sessions ────────────────────────────────────────────────────────────
# Format JSON attendu par session :
# {
#   "user_id": 123, "guild_id": 456, "channel_id": 789,
#   "joined_at": "2024-01-01T12:00:00",
#   "left_at":   "2024-01-01T12:45:00",   <- peut être null si session ouverte
#   "duration_s": 2700,                    <- peut être null
#   "members": [111, 222, 333]             <- user_ids présents pendant la session
# }

def insert_voice_sessions(sessions):
    conn = get_connection()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cursor:
                sql = """
                    INSERT INTO voice_sessions
                        (user_id, guild_id, channel_id, joined_at, left_at, duration_s, members)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """
                values = [
                    (
                        s.get('user_id'),
                        s.get('guild_id'),
                        s.get('channel_id'),
                        s.get('joined_at'),
                        s.get('left_at'),
                        s.get('duration_s'),
                        [int(m) for m in (s.get('members') or [])]  # Convertir strings en BIGINT
                    )
                    for s in sessions
                ]
                cursor.executemany(sql, values)
    except Exception as e:
        logging.error(f"Error while inserting voice_sessions: {e}")
    finally:
        conn.close()