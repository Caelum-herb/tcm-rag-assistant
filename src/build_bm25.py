import os
import sys
# 顶部清空代理环境变量，避免7897代理端口报错
for _proxy_key in list(os.environ.keys()):
    if _proxy_key.lower() in ("http_proxy", "https_proxy", "all_proxy", "ws_proxy", "wss_proxy"):
        os.environ.pop(_proxy_key, None)
os.environ["NO_PROXY"] = "*"
os.environ["no_proxy"] = "*"

import json
from pathlib import Path
from rank_bm25 import BM25Okapi

# 路径统一：从 config.py 导入，避免硬编码绝对路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import DATA_PROCESSED, FAISS_STORE, PROF_FILES, PUBLIC_FILES

def main():
    print("=== BM25脚本已经成功启动 ===")
    # 路径配置（统一使用 config.py 中的 Path 对象）
    FAISS_SAVE_DIR = str(FAISS_STORE)
    DOC_DIR = str(DATA_PROCESSED)

    all_total_chunks = []
    all_source_record = []

    def split_text(text, chunk_size):
        chunks = []
        for i in range(0, len(text), chunk_size):
            chunks.append(text[i:i + chunk_size])
        return chunks

    prof_files = PROF_FILES
    public_files = PUBLIC_FILES

    # 读取医师文档
    for fname in prof_files:
        print(f"正在读取文档：{fname}")
        full_path = os.path.join(DOC_DIR, fname)
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as read_err:
            print(f"读取 {fname} 失败：{str(read_err)}")
            return
        seg = split_text(content, 280)
        all_total_chunks.extend(seg)
        for _ in seg:
            all_source_record.append({"book": fname})

    # 读取养生文档
    for fname in public_files:
        print(f"正在读取文档：{fname}")
        full_path = os.path.join(DOC_DIR, fname)
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as read_err:
            print(f"读取 {fname} 失败：{str(read_err)}")
            return
        seg = split_text(content, 450)
        all_total_chunks.extend(seg)
        for _ in seg:
            all_source_record.append({"book": fname})

    print("文档读取完毕，开始构建BM25索引")
    token_corpus = [text.split() for text in all_total_chunks]
    bm25_model = BM25Okapi(token_corpus)

    chunk_file = os.path.join(FAISS_SAVE_DIR, "chunks_data.json")
    source_file = os.path.join(FAISS_SAVE_DIR, "source_data.json")
    with open(chunk_file, "w", encoding="utf-8") as f:
        json.dump(all_total_chunks, f, ensure_ascii=False)
    with open(source_file, "w", encoding="utf-8") as f:
        json.dump(all_source_record, f, ensure_ascii=False)

    print(f"BM25构建完成，总段落数量：{len(all_total_chunks)}")
    print("chunks_data.json、source_data.json 已保存")

if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        print(f"程序全局异常：{str(err)}")