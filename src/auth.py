# -*- coding: utf-8 -*-
"""用户认证与分级权限管理模块
- SQLite 存储用户（auth.db，独立于 feedback.db）
- pbkdf2_hmac + 随机盐密码哈希（stdlib，无额外依赖）
- 两级角色：admin（知识库管理员）/ user（普通用户）
- 首次初始化自动种入默认管理员 admin / admin123
"""
import sqlite3
import hashlib
import secrets
from datetime import datetime
from pathlib import Path

# 数据库路径：项目根目录 auth.db（cwd 无关）
DB_PATH = Path(__file__).resolve().parent.parent / "auth.db"

_ITER = 100000  # pbkdf2 迭代次数


def _connect():
    return sqlite3.connect(str(DB_PATH))


def init_auth_db():
    """建表 + 首次运行种入默认管理员 admin/admin123"""
    conn = _connect()
    cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users
    (id INTEGER PRIMARY KEY AUTOINCREMENT,
     username TEXT UNIQUE NOT NULL,
     salt TEXT NOT NULL,
     pwd_hash TEXT NOT NULL,
     role TEXT NOT NULL DEFAULT 'user',
     create_time TEXT NOT NULL)''')
    # 首次：无任何用户时种入默认管理员
    cnt = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if cnt == 0:
        _add_user(cur, "admin", "admin123", "admin")
    conn.commit()
    conn.close()


def _add_user(cur, username, password, role):
    salt = secrets.token_hex(16)
    pwd_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), _ITER).hex()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("INSERT INTO users(username,salt,pwd_hash,role,create_time) VALUES(?,?,?,?,?)",
                (username, salt, pwd_hash, role, now))


def register_user(username, password, role="user"):
    """注册新用户，返回 (success, message)"""
    username = (username or "").strip()
    if not username or not password:
        return False, "用户名和密码不能为空"
    if len(password) < 6:
        return False, "密码长度至少6位"
    if role not in ("admin", "user"):
        role = "user"
    conn = _connect()
    try:
        cur = conn.cursor()
        if cur.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            return False, "用户名已存在"
        _add_user(cur, username, password, role)
        conn.commit()
        return True, f"注册成功：{username}（角色：{'管理员' if role == 'admin' else '普通用户'}）"
    except Exception as e:
        return False, f"注册失败：{e}"
    finally:
        conn.close()


def verify_login(username, password):
    """验证登录，成功返回 (True, user_dict)，失败返回 (False, message)"""
    username = (username or "").strip()
    conn = _connect()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT id, username, salt, pwd_hash, role, create_time FROM users WHERE username=?",
            (username,)).fetchone()
        if not row:
            return False, "用户名不存在"
        uid, uname, salt, stored_hash, role, ctime = row
        calc = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), _ITER).hex()
        if not secrets.compare_digest(calc, stored_hash):
            return False, "密码错误"
        return True, {"id": uid, "username": uname, "role": role, "create_time": ctime}
    except Exception as e:
        return False, f"登录异常：{e}"
    finally:
        conn.close()


def list_users():
    """返回全部用户（管理员面板用）"""
    conn = _connect()
    try:
        cur = conn.cursor()
        rows = cur.execute(
            "SELECT username, role, create_time FROM users ORDER BY id").fetchall()
        return [{"username": r[0], "role": r[1], "create_time": r[2]} for r in rows]
    finally:
        conn.close()


def delete_user(username):
    """删除用户（禁止删除 admin 主管理员）"""
    if username == "admin":
        return False, "不可删除主管理员 admin"
    conn = _connect()
    try:
        cur = conn.cursor()
        n = cur.execute("DELETE FROM users WHERE username=?", (username,)).rowcount
        conn.commit()
        return (n > 0), ("已删除" if n > 0 else "用户不存在")
    finally:
        conn.close()


def change_password(username, new_password):
    """修改密码"""
    if len(new_password) < 6:
        return False, "密码长度至少6位"
    conn = _connect()
    try:
        cur = conn.cursor()
        row = cur.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone()
        if not row:
            return False, "用户不存在"
        salt = secrets.token_hex(16)
        pwd_hash = hashlib.pbkdf2_hmac('sha256', new_password.encode('utf-8'), salt.encode('utf-8'), _ITER).hex()
        cur.execute("UPDATE users SET salt=?, pwd_hash=? WHERE username=?", (salt, pwd_hash, username))
        conn.commit()
        return True, "密码已更新"
    finally:
        conn.close()


def get_low_score_samples(limit=20):
    """从 feedback.db 读取低分/错误样本（管理员面板用）"""
    try:
        fdb = Path(__file__).resolve().parent.parent / "feedback.db"
        conn = sqlite3.connect(str(fdb))
        cur = conn.cursor()
        rows = cur.execute(
            "SELECT question, answer, score, mark_wrong, create_time FROM feedback "
            "WHERE score<=3 OR mark_wrong=1 ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        conn.close()
        return [{"q": r[0], "a": r[1], "score": r[2], "wrong": r[3], "time": r[4]} for r in rows]
    except Exception:
        return []


# 启动自动建库 + 种入默认管理员
init_auth_db()
