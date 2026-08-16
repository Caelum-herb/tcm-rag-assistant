# -*- coding: utf-8 -*-
"""AES密钥加密存储工具（cryptography Fernet方案）。
- secret.key：Fernet主密钥，自动生成，不可丢失
- .secure_env：加密后的API密钥存储（key: 加密base64）
- get_secret(name)：解密读取，替代os.getenv明文读取
"""
import os
import json
from cryptography.fernet import Fernet

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_KEY_FILE = os.path.join(_BASE_DIR, "secret.key")
_SECURE_ENV = os.path.join(_BASE_DIR, ".secure_env")


def _load_fernet():
    """加载Fernet主密钥，不存在则自动生成"""
    if not os.path.exists(_KEY_FILE):
        key = Fernet.generate_key()
        with open(_KEY_FILE, "wb") as f:
            f.write(key)
    with open(_KEY_FILE, "rb") as f:
        return Fernet(f.read())


def encrypt_value(plain: str) -> str:
    """加密明文，返回base64字符串"""
    return _load_fernet().encrypt(plain.encode("utf-8")).decode("utf-8")


def decrypt_value(token: str) -> str:
    """解密base64字符串，返回明文"""
    return _load_fernet().decrypt(token.encode("utf-8")).decode("utf-8")


def save_secure_env(key_map: dict):
    """批量保存加密密钥到 .secure_env（key_map: {名称: 明文}）"""
    data = {k: encrypt_value(v) for k, v in key_map.items() if v}
    with open(_SECURE_ENV, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return list(data.keys())


def get_secret(name: str, default=None) -> str:
    """解密读取单个密钥，替代 os.getenv。.secure_env 不存在时回退明文环境变量（兼容首次未加密）"""
    if os.path.exists(_SECURE_ENV):
        try:
            with open(_SECURE_ENV, "r", encoding="utf-8") as f:
                data = json.load(f)
            if name in data:
                return decrypt_value(data[name])
        except Exception:
            pass
    # 兼容：未加密时回退明文环境变量，避免启动即崩
    return os.getenv(name, default)


def has_secure_env() -> bool:
    return os.path.exists(_SECURE_ENV) and os.path.exists(_KEY_FILE)


def init_secrets():
    """启动时一次性解密全部密钥注入 os.environ，替代 load_dotenv。
    dashscope/Tongyi/DashScopeEmbeddings 均从环境变量读取，注入后即可正常调用。
    .secure_env 不存在时回退明文环境变量（兼容首次未加密）。"""
    for name in ("DASHSCOPE_API_KEY", "JINA_API_KEY", "MINERU_API_KEY"):
        val = get_secret(name)
        if val:
            os.environ[name] = val
    return True
