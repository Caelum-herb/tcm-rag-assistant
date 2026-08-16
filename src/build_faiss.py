import os
import sys
from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import DashScopeEmbeddings
from secret_crypto import init_secrets
from pathlib import Path
import time

# 路径统一：从 config.py 导入，避免硬编码绝对路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import DATA_PROCESSED, FAISS_STORE, PROF_FILES, PUBLIC_FILES, EMBED_BATCH_SIZE, EMBED_BATCH_INTERVAL, CHUNK_SIZE_PROF, CHUNK_SIZE_PUBLIC, EMBEDDING_MODEL

# 全局配置，和file_tracker保持统一
DOC_DIR = str(DATA_PROCESSED)
FAISS_SAVE_DIR = str(FAISS_STORE)
# 固定文档分组（和你原有逻辑一致）
PROF_FILES = PROF_FILES
PUBLIC_FILES = PUBLIC_FILES


def split_text(text, chunk_size):
    chunks = []
    for i in range(0, len(text), chunk_size):
        chunks.append(text[i:i + chunk_size])
    return chunks


def build_full_faiss():
    """原有完整全量重建逻辑，完全保留原样"""
    init_secrets()
    EMBED_MODEL = EMBEDDING_MODEL
    os.makedirs(FAISS_SAVE_DIR, exist_ok=True)

    embedding = DashScopeEmbeddings(
        model=EMBED_MODEL,
        dashscope_api_key=os.getenv("DASHSCOPE_API_KEY")
    )

    # 新增：全局存储全部文本与来源，供给BM25使用
    all_total_chunks = []
    all_source_record = []

    # ========== 医师专业库 ==========
    prof_file_list = PROF_FILES
    prof_chunks = []
    total_prof_split = 0
    for filename in prof_file_list:
        full_path = os.path.join(DOC_DIR, filename)
        print(f"\n正在读取文件：{full_path}")
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        seg_list = split_text(content, chunk_size=CHUNK_SIZE_PROF)
        prof_chunks.extend(seg_list)
        piece = len(seg_list)
        total_prof_split += piece
        print(f"本篇文档切分片段数量：{piece} 段")
        # 存入全局列表
        all_total_chunks.extend(seg_list)
        for _ in seg_list:
            all_source_record.append({"book": filename})

    print(f"\n医师两篇文档合计切分：{total_prof_split} 段")
    # 分批嵌入，每次EMBED_BATCH_SIZE条，间隔EMBED_BATCH_INTERVAL秒防限流
    batch_size = EMBED_BATCH_SIZE
    all_embed = []
    for idx in range(0, len(prof_chunks), batch_size):
        batch = prof_chunks[idx:idx + batch_size]
        print(f"医师库正在嵌入批次 {idx // batch_size + 1}，本段数量：{len(batch)}")
        batch_vec = embedding.embed_documents(batch)
        all_embed.extend(batch_vec)
        time.sleep(EMBED_BATCH_INTERVAL)
    prof_db = FAISS.from_embeddings(list(zip(prof_chunks, all_embed)), embedding)
    vec_prof = prof_db.index.ntotal
    print(f"医师库生成向量总数：{vec_prof} 条")
    prof_db.save_local(os.path.join(FAISS_SAVE_DIR, "doctor_index"))
    print("✅ 医师专业向量库 doctor_index 构建完成")

    # ========== 大众养生库 ==========
    public_file_list = PUBLIC_FILES
    public_chunks = []
    total_public_split = 0
    for filename in public_file_list:
        full_path = os.path.join(DOC_DIR, filename)
        print(f"\n正在读取文件：{full_path}")
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        seg_list = split_text(content, chunk_size=CHUNK_SIZE_PUBLIC)
        public_chunks.extend(seg_list)
        piece = len(seg_list)
        total_public_split += piece
        print(f"本篇文档切分片段数量：{piece} 段")
        # 存入全局列表
        all_total_chunks.extend(seg_list)
        for _ in seg_list:
            all_source_record.append({"book": filename})

    print(f"\n养生两篇文档合计切分：{total_public_split} 段")
    # 养生库同样分批嵌入
    batch_size = EMBED_BATCH_SIZE
    pub_embed = []
    for idx in range(0, len(public_chunks), batch_size):
        batch = public_chunks[idx:idx + batch_size]
        print(f"养生库正在嵌入批次 {idx // batch_size + 1}，本段数量：{len(batch)}")
        batch_vec = embedding.embed_documents(batch)
        pub_embed.extend(batch_vec)
        time.sleep(EMBED_BATCH_INTERVAL)
    public_db = FAISS.from_embeddings(list(zip(public_chunks, pub_embed)), embedding)
    vec_public = public_db.index.ntotal
    print(f"大众养生库生成向量总数：{vec_public} 条")
    public_db.save_local(os.path.join(FAISS_SAVE_DIR, "public_index"))
    print("✅ 大众养生向量库 public_index 构建完成")

    # 新增：输出校验，确认全局文本加载成功，后续给BM25用
    print(f"\n全局总片段数（用于BM25）：{len(all_total_chunks)}")
    print(f"来源记录条数：{len(all_source_record)}")

    # 全局汇总
    print("\n===== 全部构建数据汇总 =====")
    print(f"医师库文本片段：{total_prof_split} 段，向量 {vec_prof} 条")
    print(f"养生库文本片段：{total_public_split} 段，向量 {vec_public} 条")
    print(f"全部文档总片段：{total_prof_split + total_public_split} 段")
    print(f"全部向量总条数：{vec_prof + vec_public} 条")
    return True


def update_increment_faiss(changed_md_paths):
    """增量更新：仅处理改动md，追加向量到原有库"""
    init_secrets()
    EMBED_MODEL = EMBEDDING_MODEL
    os.makedirs(FAISS_SAVE_DIR, exist_ok=True)

    embedding = DashScopeEmbeddings(
        model=EMBED_MODEL,
        dashscope_api_key=os.getenv("DASHSCOPE_API_KEY")
    )

    # 加载现有向量库
    doctor_store = FAISS.load_local(
        os.path.join(FAISS_SAVE_DIR, "doctor_index"),
        embedding,
        allow_dangerous_deserialization=True
    )
    public_store = FAISS.load_local(
        os.path.join(FAISS_SAVE_DIR, "public_index"),
        embedding,
        allow_dangerous_deserialization=True
    )

    # 分类存放新增片段
    new_prof_chunks = []
    new_public_chunks = []

    print(f"\n检测到 {len(changed_md_paths)} 个文档修改，开始增量处理")
    for file_path in changed_md_paths:
        filename = os.path.basename(file_path)
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        # 区分医师/养生文档，切分对应长度
        if filename in PROF_FILES:
            chunks = split_text(content, chunk_size=CHUNK_SIZE_PROF)
            new_prof_chunks.extend(chunks)
            print(f"【医师库】{filename} 新增 {len(chunks)} 片段")
        elif filename in PUBLIC_FILES:
            chunks = split_text(content, chunk_size=CHUNK_SIZE_PUBLIC)
            new_public_chunks.extend(chunks)
            print(f"【养生库】{filename} 新增 {len(chunks)} 片段")
        elif filename.startswith("low_score_"):
            # 低分问答纠正文档，归入养生库供大众用户检索
            chunks = split_text(content, chunk_size=CHUNK_SIZE_PUBLIC)
            new_public_chunks.extend(chunks)
            print(f"【养生库·低分纠正】{filename} 新增 {len(chunks)} 片段")
        else:
            print(f"跳过未归类文档：{filename}")

    # 医师库增量追加
    if new_prof_chunks:
        batch_size = EMBED_BATCH_SIZE
        all_vec = []
        for i in range(0, len(new_prof_chunks), batch_size):
            batch = new_prof_chunks[i:i+batch_size]
            vecs = embedding.embed_documents(batch)
            all_vec.extend(vecs)
            time.sleep(EMBED_BATCH_INTERVAL)
        temp_db = FAISS.from_embeddings(list(zip(new_prof_chunks, all_vec)), embedding)
        doctor_store.merge_from(temp_db)
        doctor_store.save_local(os.path.join(FAISS_SAVE_DIR, "doctor_index"))
        print(f"✅ 医师库增量追加完成，现有向量总量：{doctor_store.index.ntotal}")

    # 养生库增量追加
    if new_public_chunks:
        batch_size = EMBED_BATCH_SIZE
        all_vec = []
        for i in range(0, len(new_public_chunks), batch_size):
            batch = new_public_chunks[i:i+batch_size]
            vecs = embedding.embed_documents(batch)
            all_vec.extend(vecs)
            time.sleep(EMBED_BATCH_INTERVAL)
        temp_db = FAISS.from_embeddings(list(zip(new_public_chunks, all_vec)), embedding)
        public_store.merge_from(temp_db)
        public_store.save_local(os.path.join(FAISS_SAVE_DIR, "public_index"))
        print(f"✅ 养生库增量追加完成，现有向量总量：{public_store.index.ntotal}")

    if not new_prof_chunks and not new_public_chunks:
        print("变更文档无有效可追加片段，无需更新向量库")
    return True


def main():
    """兼容旧入口：直接调用全量构建"""
    return build_full_faiss()


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        print(f"运行失败，错误详情：{err}")
