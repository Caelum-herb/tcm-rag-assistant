# -*- coding: utf-8 -*-
"""文件监听脚本：监控 data/processed 下 .md 改动，自动触发知识库增量更新、刷新FAISS。
依赖: pip install watchdog
用法: python file_watch.py
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 修复：动态计算路径，cwd无关+兼容PyInstaller打包
_here = Path(__file__).resolve().parent
if getattr(sys, 'frozen', False):
    WATCH_DIR = str(Path(sys.executable).resolve().parent / "data" / "processed")
else:
    WATCH_DIR = str(_here.parent / "data" / "processed")

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
except ImportError:
    print("缺少 watchdog 依赖，请先执行: pip install watchdog")
    sys.exit(1)

from knowledge_loop import update_knowledge
from logger import get_logger

log = get_logger("watch")


class MdHandler(FileSystemEventHandler):
    def on_modified(self, event):
        if not event.src_path.endswith(".md"):
            return
        # 忽略自动生成的 auto_fix_record.md（由打分写入，避免循环）
        if event.src_path.endswith("auto_fix_record.md"):
            return
        log.info(f"检测到md改动: {event.src_path}，触发知识库增量更新")
        try:
            update_knowledge()
            log.info("知识库增量更新完成")
        except Exception as e:
            log.error(f"增量更新失败: {e}")


def main():
    if not os.path.isdir(WATCH_DIR):
        log.error(f"监听目录不存在: {WATCH_DIR}")
        return
    observer = Observer()
    observer.schedule(MdHandler(), WATCH_DIR, recursive=True)
    observer.start()
    log.info(f"文件监听已启动，监控目录: {WATCH_DIR}")
    print(f"文件监听已启动，监控目录: {WATCH_DIR}（Ctrl+C 停止）")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        print("监听已停止")
    observer.join()


if __name__ == "__main__":
    main()
