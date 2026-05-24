from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
import psycopg2
import psycopg2.extras
from psycopg2 import OperationalError
from dotenv import load_dotenv
import os
import requests
import re

app = FastAPI(title="Discord Messages Searcher")


origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

print(f"CORS middleware configured, allow_origins={origins}")


load_dotenv()
DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")

DB_NAME = os.getenv("DB_NAME")
USER = os.getenv("USER")
PASSWORD = os.getenv("PASSWORD")
HOST = os.getenv("HOST")
PORT = int(os.getenv("PORT"))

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

# ── Pydantic Models ──────────────────────────────────────────────────

class Message(BaseModel):
    message_id: str
    user_id: str
    guild_id: str
    channel_id: str
    content: str
    sent_at: str

class Channel(BaseModel):
    channel_id: str
    guild_id: str
    name: str

class Guild(BaseModel):
    guild_id: str
    name: str
    icon_url: Optional[str]
    owner_id: Optional[str]

class GuildEvent(BaseModel):
    id: int
    user_id: str
    guild_id: str
    event_type: str  # 'join' | 'leave'
    occurred_at: str

class GuildEventEnriched(BaseModel):
    id: int
    user_id: str
    guild_id: str
    guild_name: str
    guild_icon: Optional[str]
    event_type: str  # 'join' | 'leave'
    occurred_at: str
    time_spent_seconds: Optional[int]  # Durée sur le serveur

class VoiceSession(BaseModel):
    id: int
    user_id: str
    guild_id: str
    guild_name: Optional[str]
    channel_id: str
    channel_name: Optional[str]
    joined_at: str
    left_at: Optional[str]
    duration_s: Optional[int]
    members: List[str]

class UserInfo(BaseModel):
    username: str
    discriminator: str
    avatar: Optional[str]
    id: str

# ── Validators ───────────────────────────────────────────────────────

def validate_discord_id(value: str, field_name: str = "ID"):
    if not re.fullmatch(r"\d{17,20}", value):
        raise HTTPException(status_code=400, detail=f"Invalid {field_name}")

# ----------------------
# Endpoint 1 : info d'un utilisateur Discord via l'API Discord
# ----------------------
@app.get("/discord/user/{user_id}", response_model=UserInfo)
def get_discord_user(user_id: str):
    validate_discord_id(user_id, "user_id")
    if not DISCORD_BOT_TOKEN:
        raise HTTPException(status_code=500, detail="Discord bot token not configured")
    
    try:
        headers = {
            "Authorization": f"Bot {DISCORD_BOT_TOKEN}"
        }
        res = requests.get(f"https://discord.com/api/v10/users/{user_id}", headers=headers)
        
        if res.status_code == 404:
            raise HTTPException(status_code=404, detail="User not found")
        elif not res.ok:
            raise HTTPException(status_code=res.status_code, detail=f"Discord API error: {res.text}")
        
        user = res.json()
        return {
            "username": user.get("username", "Unknown"),
            "discriminator": user.get("discriminator", "0000"),
            "avatar": user.get("avatar"),
            "id": user.get("id")
        }
    except requests.RequestException as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch Discord API: {str(e)}")

# ----------------------
# Endpoint 2 : guilds où l'utilisateur a parlé
# ----------------------
@app.get("/user/{user_id}/guilds", response_model=List[Guild])
def get_user_guilds(user_id: str):
    validate_discord_id(user_id, "user_id")
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="Cannot connect to DB")
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute("""
                SELECT DISTINCT g.guild_id, g.name, g.icon_url, g.owner_id
                FROM messages m
                JOIN guilds g ON m.guild_id = g.guild_id
                WHERE m.user_id::text = %s
            """, (user_id,))
            rows = cur.fetchall()

            return [
                {
                    "guild_id": str(row["guild_id"]),
                    "name": row["name"],
                    "icon_url": row["icon_url"],
                    "owner_id": str(row["owner_id"]) if row["owner_id"] else None
                }
                for row in rows
            ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

# ----------------------
# Endpoint 3 : channels où l'utilisateur a parlé dans une guild
# ----------------------
@app.get("/user/{user_id}/guild/{guild_id}/channels", response_model=List[Channel])
def get_user_channels(user_id: str, guild_id: str):
    validate_discord_id(user_id, "user_id")
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="Cannot connect to DB")
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute("""
                SELECT DISTINCT c.channel_id, c.guild_id, c.name
                FROM messages m
                JOIN channels c ON m.channel_id = c.channel_id
                WHERE m.user_id::text = %s AND m.guild_id::text = %s
            """, (user_id, guild_id))
            rows = cur.fetchall()

            return [
                {
                    "channel_id": str(row["channel_id"]),
                    "guild_id": str(row["guild_id"]),
                    "name": row["name"]
                }
                for row in rows
            ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

# ----------------------
# Endpoint 4 : messages d'un utilisateur dans un channel
# ----------------------
@app.get("/user/{user_id}/channel/{channel_id}/messages", response_model=List[Message])
def get_user_messages(user_id: str, channel_id: str, limit: int = 50):
    validate_discord_id(user_id, "user_id")
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="Cannot connect to DB")
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute("""
                SELECT *
                FROM messages
                WHERE user_id::text = %s AND channel_id::text = %s
                ORDER BY sent_at DESC
                LIMIT %s
            """, (user_id, channel_id, limit))

            rows = cur.fetchall()

            return [
                {
                    "message_id": str(row["message_id"]),
                    "user_id": str(row["user_id"]),
                    "guild_id": str(row["guild_id"]),
                    "channel_id": str(row["channel_id"]),
                    "content": row["content"],
                    "sent_at": str(row["sent_at"])
                }
                for row in rows
            ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

# ─────────────────────────────────────────────────────────────────────
# Guild Events Endpoints
# ─────────────────────────────────────────────────────────────────────

# ── Endpoint 5 : guild events (join/leave) pour un utilisateur avec infos enrichies ────────
@app.get("/user/{user_id}/guild-events", response_model=List[GuildEventEnriched])
def get_user_guild_events(user_id: str):
    validate_discord_id(user_id, "user_id")
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="Cannot connect to DB")
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            # Récupère les events avec les infos du serveur
            cur.execute("""
                SELECT 
                    ge.id, ge.user_id, ge.guild_id, ge.event_type, ge.occurred_at,
                    g.name as guild_name, g.icon_url
                FROM guild_events ge
                LEFT JOIN guilds g ON ge.guild_id = g.guild_id
                WHERE ge.user_id::text = %s
                ORDER BY ge.occurred_at DESC
            """, (user_id,))
            rows = cur.fetchall()

            result = []
            for row in rows:
                # Calcul du temps passé sur le serveur
                time_spent = None
                if row["event_type"] == "join":
                    # Cherche le prochain "leave" pour ce serveur
                    cur.execute("""
                        SELECT occurred_at 
                        FROM guild_events 
                        WHERE user_id::text = %s 
                        AND guild_id::text = %s 
                        AND event_type = 'leave'
                        AND occurred_at > %s
                        ORDER BY occurred_at ASC
                        LIMIT 1
                    """, (user_id, str(row["guild_id"]), row["occurred_at"]))
                    leave_row = cur.fetchone()
                    
                    if leave_row:
                        # Calcul durée entre join et leave
                        join_time = row["occurred_at"]
                        leave_time = leave_row["occurred_at"]
                        time_spent = int((leave_time - join_time).total_seconds())
                    else:
                        # Pas de leave trouvé, durée jusqu'à maintenant
                        time_spent = int((datetime.now() - row["occurred_at"]).total_seconds())

                result.append({
                    "id": row["id"],
                    "user_id": str(row["user_id"]),
                    "guild_id": str(row["guild_id"]),
                    "guild_name": row["guild_name"] or f"Guild {row['guild_id']}",
                    "guild_icon": row["icon_url"],
                    "event_type": row["event_type"],
                    "occurred_at": str(row["occurred_at"]),
                    "time_spent_seconds": time_spent
                })
            
            return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

# ── Endpoint 6 : guild events pour un serveur spécifique ──────────────
@app.get("/guild/{guild_id}/events", response_model=List[GuildEvent])
def get_guild_events(guild_id: str):
    validate_discord_id(guild_id, "guild_id")
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="Cannot connect to DB")
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute("""
                SELECT id, user_id, guild_id, event_type, occurred_at
                FROM guild_events
                WHERE guild_id::text = %s
                ORDER BY occurred_at DESC
            """, (guild_id,))
            rows = cur.fetchall()

            return [
                {
                    "id": row["id"],
                    "user_id": str(row["user_id"]),
                    "guild_id": str(row["guild_id"]),
                    "event_type": row["event_type"],
                    "occurred_at": str(row["occurred_at"])
                }
                for row in rows
            ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

# ─────────────────────────────────────────────────────────────────────
# Voice Sessions Endpoints
# ─────────────────────────────────────────────────────────────────────

# ── Endpoint 7 : voice sessions d'un utilisateur ──────────────────────
@app.get("/user/{user_id}/voice-sessions", response_model=List[VoiceSession])
def get_user_voice_sessions(user_id: str, include_active: bool = True):
    validate_discord_id(user_id, "user_id")
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="Cannot connect to DB")
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            if include_active:
                query = """
                    SELECT
                        vs.id, vs.user_id, vs.guild_id, vs.channel_id,
                        vs.joined_at, vs.left_at, vs.duration_s, vs.members,
                        g.name  AS guild_name,
                        c.name  AS channel_name
                    FROM voice_sessions vs
                    LEFT JOIN guilds   g ON vs.guild_id   = g.guild_id
                    LEFT JOIN channels c ON vs.channel_id = c.channel_id
                    WHERE vs.user_id::text = %s
                    ORDER BY vs.joined_at DESC
                """
            else:
                query = """
                    SELECT
                        vs.id, vs.user_id, vs.guild_id, vs.channel_id,
                        vs.joined_at, vs.left_at, vs.duration_s, vs.members,
                        g.name  AS guild_name,
                        c.name  AS channel_name
                    FROM voice_sessions vs
                    LEFT JOIN guilds   g ON vs.guild_id   = g.guild_id
                    LEFT JOIN channels c ON vs.channel_id = c.channel_id
                    WHERE vs.user_id::text = %s AND vs.left_at IS NOT NULL
                    ORDER BY vs.joined_at DESC
                """
            
            cur.execute(query, (user_id,))
            rows = cur.fetchall()

            return [
                {
                    "id": row["id"],
                    "user_id": str(row["user_id"]),
                    "guild_id": str(row["guild_id"]),
                    "guild_name": row["guild_name"] or f"Guild {row['guild_id']}",
                    "channel_id": str(row["channel_id"]),
                    "channel_name": row["channel_name"] or None,
                    "joined_at": str(row["joined_at"]),
                    "left_at": str(row["left_at"]) if row["left_at"] else None,
                    "duration_s": row["duration_s"],
                    "members": [str(m) for m in (row["members"] or [])]
                }
                for row in rows
            ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

# ── Endpoint 8 : voice sessions dans un channel ───────────────────────
@app.get("/channel/{channel_id}/voice-sessions", response_model=List[VoiceSession])
def get_channel_voice_sessions(channel_id: str):
    validate_discord_id(channel_id, "channel_id")
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="Cannot connect to DB")
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute("""
                SELECT id, user_id, guild_id, channel_id, joined_at, left_at, duration_s, members
                FROM voice_sessions
                WHERE channel_id::text = %s
                ORDER BY joined_at DESC
            """, (channel_id,))
            rows = cur.fetchall()

            return [
                {
                    "id": row["id"],
                    "user_id": str(row["user_id"]),
                    "guild_id": str(row["guild_id"]),
                    "channel_id": str(row["channel_id"]),
                    "joined_at": str(row["joined_at"]),
                    "left_at": str(row["left_at"]) if row["left_at"] else None,
                    "duration_s": row["duration_s"],
                    "members": [str(m) for m in (row["members"] or [])]
                }
                for row in rows
            ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

# ── Endpoint 9 : statistiques vocales d'un utilisateur ────────────────
@app.get("/user/{user_id}/voice-stats")
def get_user_voice_stats(user_id: str):
    validate_discord_id(user_id, "user_id")
    conn = get_connection()
    if not conn:
        raise HTTPException(status_code=500, detail="Cannot connect to DB")
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute("""
                SELECT 
                    COUNT(*) as total_sessions,
                    COUNT(CASE WHEN left_at IS NOT NULL THEN 1 END) as completed_sessions,
                    COUNT(CASE WHEN left_at IS NULL THEN 1 END) as active_sessions,
                    COALESCE(SUM(duration_s), 0) as total_duration_seconds,
                    COALESCE(AVG(duration_s), 0) as avg_duration_seconds,
                    COUNT(DISTINCT guild_id) as guilds_count,
                    COUNT(DISTINCT channel_id) as channels_count
                FROM voice_sessions
                WHERE user_id::text = %s
            """, (user_id,))
            row = cur.fetchone()

            return {
                "total_sessions": row["total_sessions"],
                "completed_sessions": row["completed_sessions"],
                "active_sessions": row["active_sessions"],
                "total_duration_seconds": int(row["total_duration_seconds"]),
                "avg_duration_seconds": float(row["avg_duration_seconds"]),
                "guilds_count": row["guilds_count"],
                "channels_count": row["channels_count"]
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()