import json
import os
import sqlite3
import time
import uuid
from typing import Dict, Any, List, Optional

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "conversations.db")

class ChatManager:
    """Gestionnaire de persistance des conversations et des traces d'agents via SQLite."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    model_name TEXT,
                    eco_mode INTEGER DEFAULT 1
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    stages_json TEXT,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                )
            """)
            conn.commit()

    def list_conversations(self) -> List[Dict[str, Any]]:
        with self._get_conn() as conn:
            query = """
                SELECT c.id, c.title, c.created_at, c.updated_at, c.model_name, c.eco_mode,
                       COUNT(m.id) as message_count
                FROM conversations c
                LEFT JOIN messages m ON c.id = m.conversation_id
                GROUP BY c.id
                ORDER BY c.updated_at DESC
            """
            cursor = conn.execute(query)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

    def create_conversation(self, title: str = "Nouveau chat", model_name: str = "", eco_mode: bool = True) -> str:
        conv_id = str(uuid.uuid4())[:8]
        now = time.time()
        with self._get_conn() as conn:
            conn.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at, model_name, eco_mode) VALUES (?, ?, ?, ?, ?, ?)",
                (conv_id, title, now, now, model_name, 1 if eco_mode else 0)
            )
            conn.commit()
        return conv_id

    def get_conversation(self, conv_id: str) -> Optional[Dict[str, Any]]:
        with self._get_conn() as conn:
            c_row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
            if not c_row:
                return None

            conv = dict(c_row)
            m_rows = conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC",
                (conv_id,)
            ).fetchall()

            messages = []
            for row in m_rows:
                msg = dict(row)
                if msg.get("stages_json"):
                    try:
                        msg["stages"] = json.loads(msg["stages_json"])
                    except Exception:
                        msg["stages"] = {}
                messages.append(msg)

            conv["messages"] = messages
            return conv

    def update_title(self, conv_id: str, new_title: str) -> bool:
        with self._get_conn() as conn:
            cur = conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (new_title.strip(), time.time(), conv_id)
            )
            conn.commit()
            return cur.rowcount > 0

    def delete_conversation(self, conv_id: str) -> bool:
        with self._get_conn() as conn:
            conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conv_id,))
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
            conn.commit()
            return cur.rowcount > 0

    def add_turn(
        self,
        conv_id: str,
        user_prompt: str,
        final_answer: str,
        stages: Dict[str, Any],
        model_name: str = ""
    ):
        """Ajoute le message utilisateur et la réponse multi-agent complète à la conversation."""
        now = time.time()
        with self._get_conn() as conn:
            # Vérifier si la conversation existe, sinon la créer
            exists = conn.execute("SELECT title FROM conversations WHERE id = ?", (conv_id,)).fetchone()
            if not exists:
                auto_title = user_prompt.strip()[:40] + ("..." if len(user_prompt) > 40 else "")
                conn.execute(
                    "INSERT INTO conversations (id, title, created_at, updated_at, model_name, eco_mode) VALUES (?, ?, ?, ?, ?, ?)",
                    (conv_id, auto_title, now, now, model_name, 1)
                )
            else:
                # Si le titre est le titre par défaut, générer un titre pertinent
                current_title = exists["title"]
                if current_title in ("Nouveau chat", "Nouvelle session"):
                    auto_title = user_prompt.strip()[:40] + ("..." if len(user_prompt) > 40 else "")
                    conn.execute("UPDATE conversations SET title = ? WHERE id = ?", (auto_title, conv_id))

            # 1. Message Utilisateur
            conn.execute(
                "INSERT INTO messages (conversation_id, role, content, stages_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (conv_id, "user", user_prompt, None, now)
            )

            # 2. Réponse Multi-Agent
            conn.execute(
                "INSERT INTO messages (conversation_id, role, content, stages_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (conv_id, "assistant", final_answer, json.dumps(stages, ensure_ascii=False), now + 0.01)
            )

            # Mise à jour date modification
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
            conn.commit()
