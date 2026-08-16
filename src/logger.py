# -*- coding: utf-8 -*-
"""日志持久化模块：按日期归档写入 run_logs/，支持故障记录检索。
用法: from logger import get_logger; logger = get_logger(); logger.info("...")
"""
import logging
from logging.handlers import TimedRotatingFileHandler
import os
from datetime import datetime

_LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_logs")
os.makedirs(_LOG_DIR, exist_ok=True)
TOKEN_LOG_FILE = os.path.join(_LOG_DIR, "token_cost.log")
# 异常告警日志（按日追加，支持检索）
ALERT_LOG_FILE = os.path.join(_LOG_DIR, "alert.log")


def save_token_record(user_query: str, prompt_tok: int, comp_tok: int, total_tok: int):
    """记录每轮对话Token消耗日志，统一存放在run_logs目录"""
    time_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_line = f"[{time_now}] 提问：{user_query} | 输入token：{prompt_tok} | 输出token：{comp_tok} | 总消耗：{total_tok}\n"
    with open(TOKEN_LOG_FILE, "a", encoding="utf-8") as f:
        f.write(log_line)


def get_logger(name="tcm"):
    """获取带按日归档FileHandler的logger，日志格式：时间 | 级别 | 消息"""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", "%Y-%m-%d %H:%M:%S")
    # 按天滚动，保留30天
    fh = TimedRotatingFileHandler(
        os.path.join(_LOG_DIR, "app.log"),
        when="midnight", backupCount=30, encoding="utf-8"
    )
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    # 同时输出控制台
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(sh)
    return logger


def save_alert_record(level: str, source: str, message: str, detail: str = ""):
    """持久化异常告警日志，按行追加写入 alert.log。
    - level: INFO/WARN/ERROR/CRITICAL
    - source: 触发来源（如 chat/reload/dashboard/web）
    - message: 简要告警信息
    - detail: 可选详细堆栈或上下文
    """
    time_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    safe_msg = (message or "").replace("\n", " ")[:500]
    safe_detail = (detail or "").replace("\n", " ")[:800]
    log_line = (
        f"[{time_now}] | {level} | source={source} | msg={safe_msg}"
        + (f" | detail={safe_detail}" if safe_detail else "")
        + "\n"
    )
    try:
        with open(ALERT_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(log_line)
    except Exception as e:
        # 兜底：写不了就打印，绝不抛异常影响主流程
        print(f"[alert持久化失败] {e}")


if __name__ == "__main__":
    log = get_logger()
    log.info("日志系统自检通过")
    log.warning("测试告警记录")
    # Token日志自测
    save_token_record("测试提问：早上心情不好怎么调理", 120, 86, 206)
    # Alert日志自测
    save_alert_record("WARN", "selftest", "告警日志自检", "测试详情")
    print("Token日志写入测试完成，请查看 run_logs/token_cost.log")
    print("Alert日志写入测试完成，请查看 run_logs/alert.log")
