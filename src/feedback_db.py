import sqlite3
from datetime import datetime
from pathlib import Path
import sys

# 路径修复：与config.py一致，PyInstaller兼容
# feedback.db 统一放在项目根目录（cwd无关），避免src/下和根目录各建一份
_src_dir = Path(__file__).resolve().parent
_root_dir = _src_dir.parent
if getattr(sys, 'frozen', False):
    _root_dir = Path(sys.executable).resolve().parent
DB_PATH = _root_dir / "feedback.db"


def _conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(str(DB_PATH))


def init_db():
    conn = _conn()
    cur = conn.cursor()
    # 表名改为feedback，字段对应：score、mark_wrong
    cur.execute('''CREATE TABLE IF NOT EXISTS feedback
    (id INTEGER PRIMARY KEY AUTOINCREMENT,question TEXT,answer TEXT,score INT,mark_wrong INT,create_time TEXT)''')
    # 对话历史持久化表：保存完整问诊对话，支持历史记录回溯
    cur.execute('''CREATE TABLE IF NOT EXISTS conversations
    (id INTEGER PRIMARY KEY AUTOINCREMENT,mode TEXT,question TEXT,answer TEXT,create_time TEXT)''')
    conn.commit()
    conn.close()


def save_data(q, a, s=None, w=0):
    conn = _conn()
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 字段同步修改
    cur.execute("INSERT INTO feedback(question,answer,score,mark_wrong,create_time) VALUES (?,?,?,?,?)", (q, a, s, w, now))
    conn.commit()
    conn.close()


# 保存完整问诊对话（每次问答后调用，持久化到conversations表）
def save_conversation(mode, q, a):
    conn = _conn()
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("INSERT INTO conversations(mode,question,answer,create_time) VALUES (?,?,?,?)", (mode, q, a, now))
    conn.commit()
    conn.close()


# 历史记录回溯：按时间倒序取最近limit条对话
def get_history(limit=50):
    conn = _conn()
    cur = conn.cursor()
    rows = cur.execute("SELECT mode,question,answer,create_time FROM conversations ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [{"mode": r[0], "q": r[1], "a": r[2], "time": r[3]} for r in rows]


# 程序启动自动建库
init_db()
