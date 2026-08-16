# -*- coding: utf-8 -*-
"""知识库增量更新主流程
- 先导出低分问答生成独立MD → 再检测md文件改动 → 无改动直接跳过 → 有改动备份 → 增量更新 → 异常自动回滚
- 路径全部从 config.py 读取，cwd 无关，任意目录运行均正常
"""
import sys
import os
import sqlite3
import shutil
import uuid
from datetime import datetime
from pathlib import Path

# 动态定位项目根目录，确保能导入 config
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

# 从 config 导入全部路径配置
from config import (
    FEEDBACK_DB, DATA_PROCESSED, FAISS_STORE, VECTOR_BACKUP, ensure_src_in_path
)
ensure_src_in_path()

# 增量更新依赖
from file_tracker import get_changed_files
from build_faiss import update_increment_faiss

# 路径配置（从 config 读取，cwd 无关）
DB_PATH = str(FEEDBACK_DB)
DOC_DIR = str(DATA_PROCESSED)
FAISS_BASE = str(FAISS_STORE)
BACKUP_DIR = str(VECTOR_BACKUP)


# 数据库初始化，新增exported标记防止重复导出低分文档
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS feedback
    (id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT,
    answer TEXT,
    score INT,
    mark_wrong INT,
    time TEXT,
    exported INTEGER DEFAULT 0)''')
    # 旧数据库兼容，自动新增字段不报错
    try:
        cur.execute("ALTER TABLE feedback ADD COLUMN exported INTEGER DEFAULT 0")
    except:
        pass
    conn.commit()
    conn.close()


# 查询低分/标记错误问答，自动生成独立MD并标记数据库
def get_bad_samples():
    print("正在连接数据库...")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # 只查询未导出exported=0的数据
    sql = """
    SELECT id, question, answer, score, mark_wrong, create_time
    FROM feedback
    WHERE (mark_wrong = 1 OR score <= 2) AND exported = 0
    """
    rows = cursor.execute(sql).fetchall()
    if len(rows) == 0:
        conn.close()
        print("无新增低分问答，无需生成知识库文档")
        return []

    os.makedirs(DOC_DIR, exist_ok=True)
    id_list = []
    for row in rows:
        data_id, q, ans, score, mark_wrong, create_time = row
        id_list.append(data_id)
        # 生成唯一独立md文件，避免单文件频繁变动
        filename = f"low_score_{uuid.uuid4()}.md"
        full_path = os.path.join(DOC_DIR, filename)
        md_content = f"""# 低分优化问答
## 用户提问
{q}
## 参考回答
{ans}
评分：{score} | 标记错误：{mark_wrong}
记录时间：{create_time}
"""
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(md_content.strip())

    # 数据库标记为已导出，下次运行不再重复生成
    id_str = ",".join([str(i) for i in id_list])
    cursor.execute(f"UPDATE feedback SET exported=1 WHERE id IN ({id_str})")
    conn.commit()
    conn.close()
    print(f"数据库查询返回原始行数：{len(rows)}，已生成独立知识库MD")
    bad_list = []
    for row in rows:
        _, q, ans, score, is_wrong, time = row
        bad_list.append({
            "q": q,
            "ans": ans,
            "score": score,
            "is_wrong": is_wrong,
            "time": time
        })
    return bad_list


# 向量库备份逻辑
def backup_faiss():
    print("开始备份向量库...")
    os.makedirs(BACKUP_DIR, exist_ok=True)
    time_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_full_path = os.path.join(BACKUP_DIR, f"faiss_back_{time_stamp}")
    os.makedirs(backup_full_path)

    # 复制向量索引文件夹
    doctor_index_src = os.path.join(FAISS_BASE, "doctor_index")
    public_index_src = os.path.join(FAISS_BASE, "public_index")
    shutil.copytree(doctor_index_src, os.path.join(backup_full_path, "doctor_index"))
    shutil.copytree(public_index_src, os.path.join(backup_full_path, "public_index"))

    # 兼容json文件，不存在则跳过不报错
    chunk_json = os.path.join(FAISS_BASE, "chunks_data.json")
    source_json = os.path.join(FAISS_BASE, "source_data.json")
    if os.path.exists(chunk_json):
        shutil.copy2(chunk_json, backup_full_path)
    if os.path.exists(source_json):
        shutil.copy2(source_json, backup_full_path)

    print(f"✅ 备份完成：{backup_full_path}")
    return backup_full_path


# 异常回滚向量库
def rollback_faiss(backup_path):
    print("执行回滚操作...")
    doctor_target = os.path.join(FAISS_BASE, "doctor_index")
    public_target = os.path.join(FAISS_BASE, "public_index")

    # 删除现有损坏索引
    if os.path.exists(doctor_target):
        shutil.rmtree(doctor_target)
    if os.path.exists(public_target):
        shutil.rmtree(public_target)

    # 还原备份文件
    shutil.copytree(os.path.join(backup_path, "doctor_index"), doctor_target)
    shutil.copytree(os.path.join(backup_path, "public_index"), public_target)
    chunk_json = os.path.join(backup_path, "chunks_data.json")
    source_json = os.path.join(backup_path, "source_data.json")
    if os.path.exists(chunk_json):
        shutil.copy2(chunk_json, FAISS_BASE)
    if os.path.exists(source_json):
        shutil.copy2(source_json, FAISS_BASE)
    print(f"⚠️ 已回滚至备份目录：{backup_path}")


# 核心更新逻辑：仅执行向量增量更新，移除旧的auto_fix_record写入逻辑
def update_knowledge(sample_list, changed_md_files):
    print(f"检测到 {len(changed_md_files)} 个修改文档，执行增量更新")
    update_increment_faiss(changed_md_files)
    print("✅ 向量库增量更新完成，无需全量重建")
    return True


# 主流程入口
def run_knowledge_loop():
    print("===== 知识库更新程序启动【纯增量版】 =====")

    # 第一步：先导出新低分问答，生成独立MD文件
    bad_samples = get_bad_samples()

    # 第二步：检测全部md文件改动（包含刚生成的低分md）
    changed_md_files, _ = get_changed_files()
    if len(changed_md_files) == 0:
        print("文档无改动，跳过向量更新流程")
        return

    print(f"检测到 {len(changed_md_files)} 个修改文档，开始处理")
    print(f"检测到 {len(bad_samples)} 条待处理低分问答")

    # 第三步：备份向量库
    backup_storage_path = backup_faiss()

    # 第四步：增量更新（异常自动回滚）
    try:
        update_knowledge(bad_samples, changed_md_files)
        print("===== 全部流程执行成功 =====")
    except Exception as err:
        print(f"流程异常：{str(err)}")
        rollback_faiss(backup_storage_path)
        print("已自动回滚至更新前备份，程序终止")


if __name__ == "__main__":
    try:
        print("脚本加载完成，即将运行！")
        # 初始化数据库，自动补充exported字段
        init_db()
        run_knowledge_loop()
    except Exception as err:
        print(f"致命错误：{str(err)}")
        import traceback
        traceback.print_exc()