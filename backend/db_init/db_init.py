import psycopg2
from psycopg2 import OperationalError
from dotenv import load_dotenv
import os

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
        print(f"Error while connecting to DB: {e}")
        return None


def create_tables():
    conn = get_connection()
    if not conn:
        return

    try:
        with conn:
            with conn.cursor() as cursor:

                # ── Messages ──────────────────────────────────────────────
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS messages (
                        message_id  BIGINT      PRIMARY KEY,
                        user_id     BIGINT      NOT NULL,
                        guild_id    BIGINT      NOT NULL,
                        channel_id  BIGINT      NOT NULL,
                        sent_at     TIMESTAMP   NOT NULL,
                        content     TEXT
                    );
                """)

                # ── Guilds ────────────────────────────────────────────────
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS guilds (
                        guild_id    BIGINT  PRIMARY KEY,
                        name        TEXT    NOT NULL,
                        icon_url    TEXT,
                        owner_id    BIGINT
                    );
                """)

                # ── Channels ──────────────────────────────────────────────
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS channels (
                        channel_id  BIGINT  PRIMARY KEY,
                        guild_id    BIGINT  NOT NULL,
                        name        TEXT    NOT NULL
                    );
                """)

                # ── Guild events (join / leave) ────────────────────────────
                # event_type : 'join' | 'leave'
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS guild_events (
                        id          BIGSERIAL   PRIMARY KEY,
                        user_id     BIGINT      NOT NULL,
                        guild_id    BIGINT      NOT NULL,
                        event_type  TEXT        NOT NULL CHECK (event_type IN ('join', 'leave')),
                        occurred_at TIMESTAMP   NOT NULL DEFAULT NOW()
                    );
                """)

                cursor.execute("""
                    CREATE INDEX IF NOT EXISTS idx_guild_events_user
                        ON guild_events (user_id);
                """)
                cursor.execute("""
                    CREATE INDEX IF NOT EXISTS idx_guild_events_guild
                        ON guild_events (guild_id);
                """)

                # ── Voice sessions ────────────────────────────────────────
                # Une ligne par session vocale d'un utilisateur.
                # - joined_at  : heure d'entrée dans le salon
                # - left_at    : heure de sortie (NULL si session en cours)
                # - duration_s : durée en secondes (calculée à la sortie)
                # - members    : tableau des user_id présents PENDANT la session
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS voice_sessions (
                        id          BIGSERIAL   PRIMARY KEY,
                        user_id     BIGINT      NOT NULL,
                        guild_id    BIGINT      NOT NULL,
                        channel_id  BIGINT      NOT NULL,
                        joined_at   TIMESTAMP   NOT NULL DEFAULT NOW(),
                        left_at     TIMESTAMP,
                        duration_s  INTEGER,
                        members     BIGINT[]    DEFAULT '{}'
                    );
                """)

                cursor.execute("""
                    CREATE INDEX IF NOT EXISTS idx_voice_sessions_user
                        ON voice_sessions (user_id);
                """)
                cursor.execute("""
                    CREATE INDEX IF NOT EXISTS idx_voice_sessions_channel
                        ON voice_sessions (channel_id);
                """)

        print("Tables created successfully.")
    except Exception as e:
        print(f"Error while creating tables: {e}")
    finally:
        conn.close()


# ── Helpers appelables depuis le bot ──────────────────────────────────────────

def log_guild_event(user_id: int, guild_id: int, event_type: str, occurred_at=None):
    """
    Enregistre un join ou leave de serveur.
    event_type : 'join' | 'leave'
    occurred_at : datetime optionnel (défaut = NOW() côté DB)
    """
    conn = get_connection()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                if occurred_at:
                    cur.execute("""
                        INSERT INTO guild_events (user_id, guild_id, event_type, occurred_at)
                        VALUES (%s, %s, %s, %s)
                    """, (user_id, guild_id, event_type, occurred_at))
                else:
                    cur.execute("""
                        INSERT INTO guild_events (user_id, guild_id, event_type)
                        VALUES (%s, %s, %s)
                    """, (user_id, guild_id, event_type))
    except Exception as e:
        print(f"Error logging guild event: {e}")
    finally:
        conn.close()


def start_voice_session(user_id: int, guild_id: int, channel_id: int,
                        joined_at=None, members: list[int] = None) -> int | None:
    """
    Ouvre une session vocale et retourne son id (pour la clore plus tard).
    members : liste des user_id déjà présents dans le salon au moment du join.
    """
    conn = get_connection()
    if not conn:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO voice_sessions (user_id, guild_id, channel_id, joined_at, members)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id
                """, (
                    user_id,
                    guild_id,
                    channel_id,
                    joined_at or "NOW()",
                    members or []
                ))
                return cur.fetchone()[0]
    except Exception as e:
        print(f"Error starting voice session: {e}")
        return None
    finally:
        conn.close()


def end_voice_session(session_id: int, left_at=None):
    """
    Clôt une session vocale : remplit left_at et calcule duration_s.
    left_at : datetime optionnel (défaut = NOW() côté DB)
    """
    conn = get_connection()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                if left_at:
                    cur.execute("""
                        UPDATE voice_sessions
                        SET left_at    = %s,
                            duration_s = EXTRACT(EPOCH FROM (%s - joined_at))::INTEGER
                        WHERE id = %s
                    """, (left_at, left_at, session_id))
                else:
                    cur.execute("""
                        UPDATE voice_sessions
                        SET left_at    = NOW(),
                            duration_s = EXTRACT(EPOCH FROM (NOW() - joined_at))::INTEGER
                        WHERE id = %s
                    """, (session_id,))
    except Exception as e:
        print(f"Error ending voice session: {e}")
    finally:
        conn.close()


def update_voice_members(session_id: int, members: list[int]):
    """
    Met à jour la liste des membres présents dans la session vocale.
    À appeler quand quelqu'un rejoint ou quitte le même salon.
    members doit être une liste d'entiers (BIGINT)
    """
    conn = get_connection()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                # Convertir les membres en BIGINT si nécessaire
                members_bigint = [int(m) for m in members] if members else []
                cur.execute("""
                    UPDATE voice_sessions
                    SET members = %s
                    WHERE id = %s
                """, (members_bigint, session_id))
    except Exception as e:
        print(f"Error updating voice members: {e}")
    finally:
        conn.close()


def main():
    create_tables()


if __name__ == "__main__":
    main()