# -*- coding: utf-8 -*-
"""一键加密脚本：首次运行，读取明文 .env 的3组API密钥，加密存入 .secure_env，生成 secret.key。
用法: python encrypt_keys.py
之后可删除 .env，全局改用 get_secret() 解密读取。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
from secret_crypto import save_secure_env, has_secure_env

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.path.join(_BASE_DIR, ".env")

# 需要加密的密钥清单
SECRET_KEYS = ["DASHSCOPE_API_KEY", "JINA_API_KEY", "MINERU_API_KEY"]


def main():
    if not os.path.exists(ENV_FILE):
        print(f"未找到明文 .env：{ENV_FILE}，无法完成首次加密。")
        return
    load_dotenv(ENV_FILE)
    key_map = {}
    missing = []
    for name in SECRET_KEYS:
        val = os.getenv(name)
        if val:
            key_map[name] = val
        else:
            missing.append(name)
    if not key_map:
        print("❌ .env 中未读取到任何密钥，加密终止。")
        return
    saved = save_secure_env(key_map)
    print(f"✅ 已加密 {len(saved)} 组密钥 → .secure_env，主密钥 → secret.key")
    print(f"   已加密：{', '.join(saved)}")
    if missing:
        print(f"   未找到（跳过）：{', '.join(missing)}")
    if has_secure_env():
        print("\n安全提示：")
        print("  1. secret.key 不可丢失/提交git，丢失则所有加密密钥无法解密")
        print("  2. 打包exe时需同步携带 secret.key + .secure_env")
        print("  3. 加密完成且验证调用正常后，可删除明文 .env")


if __name__ == "__main__":
    main()
