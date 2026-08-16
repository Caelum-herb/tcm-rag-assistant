import os
import sys
import json
from pathlib import Path

# 动态定位项目根目录，确保能导入 config
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# 从 config 导入路径配置
from config import DATA_PROCESSED, ensure_src_in_path
ensure_src_in_path()

# 记录文件状态的缓存文件（绝对路径，cwd 无关，与 knowledge_loop 同目录）
TRACKER_FILE = str(Path(__file__).resolve().parent / "file_tracker.json")
# 知识库文档目录（从 config 读取，不再硬编码）
DOC_DIR = str(DATA_PROCESSED)

def get_file_mtime(file_path):
    """获取文件最后修改时间"""
    return os.path.getmtime(file_path)

def scan_all_md():
    """扫描全部md文件，返回{文件路径: 修改时间}，排除低分问答记录文件"""
    file_status = {}
    p = Path(DOC_DIR)
    for md_file in p.rglob("*.md"):
        # 排除低分问答记录文件（每次运行都会被追加，但不是知识库文档）
        if md_file.name == "auto_fix_record.md":
            continue
        abs_path = str(md_file.resolve())
        mtime = get_file_mtime(abs_path)
        file_status[abs_path] = mtime
    return file_status

def load_last_status():
    """读取上一次运行的文件记录"""
    if not os.path.exists(TRACKER_FILE):
        return {}
    with open(TRACKER_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_current_status(current_status):
    """保存本次文件状态"""
    with open(TRACKER_FILE, "w", encoding="utf-8") as f:
        json.dump(current_status, f, ensure_ascii=False, indent=2)

def get_changed_files():
    """对比，找出新增/修改的md文件"""
    last = load_last_status()
    now = scan_all_md()
    changed = []
    # 新增/修改文件
    for path, mtime in now.items():
        if path not in last or last[path] < mtime:
            changed.append(path)
    # 保存本次快照作为下次对比基准
    save_current_status(now)
    return changed, now


if __name__ == "__main__":
    # 自测：扫描md改动并打印结果
    print("===== file_tracker 自测 =====")
    changed, now = get_changed_files()
    print(f"扫描到 md 文件总数：{len(now)}")
    print(f"本次检测到改动文件数：{len(changed)}")
    for f in changed:
        print(f"  改动：{f}")
    if not changed:
        print("无改动，快照已更新")
    print("===== 自测完成 =====")
