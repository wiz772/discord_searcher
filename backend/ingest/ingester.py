import db
import os
import json
import logging

base_dir       = os.path.dirname(os.path.abspath(__file__))
scrapped_folder = os.path.abspath(os.path.join(base_dir, "..", "scrapped_data"))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)


# ── Generic JSON folder reader ────────────────────────────────────────────────

def _load_folder(subfolder: str) -> list:
    """
    Lit tous les .json d'un sous-dossier de scrapped_data,
    les supprime après lecture réussie, renomme en .tmp en cas d'erreur.
    Retourne une liste plate de tous les objets trouvés.
    """
    items = []
    folder = os.path.join(scrapped_folder, subfolder)
    if not os.path.isdir(folder):
        logging.warning(f"Folder not found, skipping: {folder}")
        return items

    for filename in os.listdir(folder):
        if not filename.endswith(".json"):
            continue
        path = os.path.join(folder, filename)
        try:
            with open(path, 'r', encoding="utf-8") as f:
                data = json.load(f)
            items.extend(data if isinstance(data, list) else [data])
            os.remove(path)
        except json.JSONDecodeError as e:
            logging.error(f"JSON decode error in {filename}: {e}")
            os.rename(path, path + ".tmp")
        except Exception as e:
            logging.error(f"Unexpected error reading {filename}: {e}")

    return items


# ── Individual listers (kept for backward compat) ─────────────────────────────

def list_guilds():         return _load_folder("guilds")
def list_channels():       return _load_folder("channels")
def list_messages():       return _load_folder("messages")
def list_guild_events():   return _load_folder("guild_events")
def list_voice_sessions(): return _load_folder("voice_sessions")


# ── Ingest functions ──────────────────────────────────────────────────────────

def ingest_guilds():
    data = list_guilds()
    if data:
        db.insert_guilds(data)
        logging.info(f"Ingested {len(data)} guilds")

def ingest_channels():
    data = list_channels()
    if data:
        db.insert_channels(data)
        logging.info(f"Ingested {len(data)} channels")

def ingest_messages():
    data = list_messages()
    if data:
        db.insert_messages(data)
        logging.info(f"Ingested {len(data)} messages")

def ingest_guild_events():
    data = list_guild_events()
    if data:
        db.insert_guild_events(data)
        logging.info(f"Ingested {len(data)} guild events")

def ingest_voice_sessions():
    data = list_voice_sessions()
    if data:
        db.insert_voice_sessions(data)
        logging.info(f"Ingested {len(data)} voice sessions")


# ── Master ingest ─────────────────────────────────────────────────────────────

def ingest():
    ingest_guilds()
    ingest_channels()
    ingest_messages()
    ingest_guild_events()
    ingest_voice_sessions()