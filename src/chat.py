# ==========顶部路径处理：动态定位根目录，导入config配置==========
import sys
import os
from pathlib import Path

# 修复 PyInstaller 打包后 GBK 控制台无法输出 emoji 的问题
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# 动态定位项目根目录（chat.py 在 src/ 下，根目录是上一级）
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent if not (_HERE / "config.py").exists() else _HERE
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# 导入根目录配置文件（全部参数集中在 config.py 管理）
from config import (
    IS_DEV, LLM_MODEL, EMBEDDING_MODEL,
    BASE_DIR, FAISS_DOCTOR_INDEX, FAISS_PUBLIC_INDEX, CHUNKS_JSON, SOURCE_JSON,
    DAY_MAX_CALL, CALL_LOG_FILE, RATE_LIMIT_ENABLED, MAX_HISTORY_CHAR, MAX_HISTORY_TURNS,
    MIN_LOCAL_DOCS, ensure_src_in_path
)
ensure_src_in_path()
# token消耗日志记录函数
from logger import save_token_record

# ==========运行环境配置：dev完整调试 / prod屏蔽冗余检索日志+强制限流==========
def dbg(*args, **kwargs):
    """dev模式打印调试日志，prod模式静默"""
    if IS_DEV:
        print(*args, **kwargs)

import warnings
# 屏蔽langchain废弃警告
warnings.filterwarnings("ignore", category=DeprecationWarning)

# 全局根目录对象（指向 config.BASE_DIR，cwd 无关）
ROOT_DIR = BASE_DIR

import os
# 移除：from dotenv import load_dotenv  ← 改用加密密钥仓方案
from secret_crypto import init_secrets, get_secret
# 先解密注入环境变量（DashScopeEmbeddings/Tongyi 内部读 os.environ）
init_secrets()

from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import DashScopeEmbeddings
from langchain_community.llms import Tongyi
from langchain.chains import RetrievalQA
from langchain.prompts import PromptTemplate
import json
import requests
import numpy as np
from rank_bm25 import BM25Okapi
from datetime import datetime
# 同目录内部模块
from query_rewrite import bidirectional_rewrite
from external_search.search_api import external_web_search

# ==========新增：每日调用次数限制函数==========
def check_call_limit() -> tuple[bool, str]:
    """校验当日问答调用次数，超限返回False+提示文案"""
    today = datetime.now().strftime("%Y-%m-%d")
    # 读取计数日志
    try:
        with open(CALL_LOG_FILE, "r", encoding="utf-8") as f:
            log_data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        log_data = {}
    # 初始化当日计数
    if today not in log_data:
        log_data[today] = 0
    # 判断是否达到上限
    if log_data[today] >= DAY_MAX_CALL:
        return False, f"今日问答调用已达上限{DAY_MAX_CALL}次，请明日再尝试提问"
    # 计数+1并保存文件
    log_data[today] += 1
    with open(CALL_LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(log_data, f, ensure_ascii=False, indent=2)
    return True, ""

# ==========原有初始化代码，路径统一用ROOT_DIR拼接==========
def _load_faiss_index(index_dir, emb):
    """加载 FAISS 索引，处理 Windows 中文路径问题。

    faiss C++ 库的 read_index 底层使用 fopen，无法打开含非 ASCII 字符（如中文）
    的 Windows 路径，会报 "No such file or directory"。此函数先将索引目录复制到
    ASCII 临时目录再加载，加载完成后索引在内存中，临时文件可删除。
    """
    import tempfile, shutil
    from pathlib import Path as _P
    src = _P(str(index_dir))
    # 先尝试直接加载（非中文路径时正常，避免不必要的复制开销）
    try:
        return FAISS.load_local(str(src), emb, allow_dangerous_deserialization=True)
    except Exception:
        # 直接加载失败（通常因路径含中文），复制到 ASCII 临时目录重试
        tmp_root = _P(tempfile.gettempdir()) / "tcm_faiss_tmp"
        tmp_root.mkdir(parents=True, exist_ok=True)
        tmp_dir = tmp_root / src.name
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        shutil.copytree(src, tmp_dir)
        print(f"[FAISS] 中文路径回退：已复制 {src.name} 到 {tmp_dir}", flush=True)
        return FAISS.load_local(str(tmp_dir), emb, allow_dangerous_deserialization=True)

try:
    # 移除：load_dotenv()  ← 已在顶部执行 init_secrets()
    # 全局密钥读取：优先从解密仓，兜底环境变量
    JINA_API_KEY = get_secret("JINA_API_KEY")
    DASHSCOPE_API_KEY = get_secret("DASHSCOPE_API_KEY")
    if not JINA_API_KEY:
        raise Exception("未读取到JINA_API_KEY，请先运行 python src/encrypt_keys.py 生成 .secure_env")
    if not DASHSCOPE_API_KEY:
        raise Exception("未读取到DASHSCOPE_API_KEY，请先运行 python src/encrypt_keys.py 生成 .secure_env")

    # 初始化向量模型、大模型（模型名从 config 读取）
    embedding = DashScopeEmbeddings(model=EMBEDDING_MODEL)
    llm = Tongyi(model=LLM_MODEL)

    # 向量库路径（从 config 读取绝对路径）
    doctor_db = _load_faiss_index(FAISS_DOCTOR_INDEX, embedding)
    print("✅ 医师FAISS向量库加载完成")
    public_db = _load_faiss_index(FAISS_PUBLIC_INDEX, embedding)
    print("✅ 养生FAISS向量库加载完成")
except FileNotFoundError as e:
    import traceback as _tb
    print(f"【致命错误】文件缺失：{str(e)}，检查faiss库路径或是否已运行 src/encrypt_keys.py", flush=True)
    _tb.print_exc()
    raise
except Exception as e:
    import traceback as _tb
    if "key" in str(e).lower() or "token" in str(e).lower():
        print(f"【致命错误】密钥异常：{str(e)}，检查通义/Jina密钥是否正确、账户是否欠费", flush=True)
    else:
        print(f"【致命错误】初始化失败：{str(e)}", flush=True)
    _tb.print_exc()
    raise

# 养生模式专属系统提示词
public_prompt_text = """
【角色】亚健康调养养生顾问，严格执行以下规则：
【回答范围】失眠/肥胖/湿气/乏力/气色/胀气/水肿/情绪压抑/代谢差/脾胃虚等亚健康→按日常养生调养。
【禁用内容】全程不推荐处方药/中成药/药剂，不给出治病诊疗方案。
【就医边界】仅3种情况才建议就医：1.持续疼痛/器质性病变/确诊疾病；2.要求开药/问剂量/求根治；3.症状严重影响生活。其余身体不适禁用"咨询医生/线下就诊"等话术。
【回答要求】1.优先用知识库原文给出具体可落地的食疗/作息/小动作/情志改善方法，拒绝空话；2.规避医疗诊断/疾病治疗表述，定位为日常养生科普；3.不主动引导就医，身体不适按亚健康失衡讲解。
参考知识库：{context}
用户问题：{question}
"""
public_prompt = PromptTemplate(
    template=public_prompt_text,
    input_variables=["context", "question"]
)

# 医师模式基础提示词
doctor_prompt_text = """
你是专业中医医师，结合知识库内容解答中医问诊问题，若用户描述明显病症，必要时建议线下就医面诊。
参考知识库内容：{context}
用户问题：{question}
"""
doctor_prompt = PromptTemplate(
    template=doctor_prompt_text,
    input_variables=["context", "question"]
)

# ==========全局加载BM25与全文片段、来源映射==========
CHUNK_JSON_PATH = str(CHUNKS_JSON)
SOURCE_JSON_PATH = str(SOURCE_JSON)

all_chunk_texts = []
source_map = []
bm25_retriever = None
# 加载全部文本片段、文档来源、初始化BM25
try:
    with open(CHUNK_JSON_PATH, "r", encoding="utf-8") as f:
        all_chunk_texts = json.load(f)
    with open(SOURCE_JSON_PATH, "r", encoding="utf-8") as f:
        source_map = json.load(f)

    tokenized_corpus = [text.split() for text in all_chunk_texts]
    bm25_retriever = BM25Okapi(tokenized_corpus)
    print(f"✅ BM25关键词库初始化完成，文本片段总量：{len(all_chunk_texts)}")
except FileNotFoundError:
    print(f"【错误】找不到BM25索引文件 {CHUNK_JSON_PATH}，请先运行build_bm25.py生成文件")
    sys.exit(1)
except Exception as e:
    print(f"【错误】加载BM25失败：{str(e)}")
    sys.exit(1)

# 混合检索主函数
def dual_retrieve(origin_query: str, conversation_history: str, faiss_retriever, top_k=3):
    try:
        # ---- 修复：每轮问答重置全局去重集合，避免跨轮累积导致漏召回 + 内存泄漏 ----
        if not hasattr(dual_retrieve, "global_seen"):
            dual_retrieve.global_seen = set()
        dual_retrieve.global_seen.clear()

        opt_query, keyword_query, ask_tip = bidirectional_rewrite(origin_query, conversation_history)
        dbg(f"\n---开始混合检索，原始问题：{origin_query}---")
        dbg(f"向量检索优化问句：{opt_query}")
        dbg(f"BM25检索关键词：{keyword_query}")

        # 1.FAISS向量召回
        faiss_docs = faiss_retriever.invoke(opt_query)
        dbg(f"FAISS向量检索召回文档数量：{len(faiss_docs)}")
        fixed_faiss = []
        for doc in faiss_docs:
            if not doc.metadata.get("source"):
                doc.metadata["source"] = "本地向量库文档"
            fixed_faiss.append(doc)
        faiss_docs = fixed_faiss

        # 2.BM25关键词召回
        token_query = keyword_query.split()
        bm25_scores = bm25_retriever.get_scores(token_query)
        top_bm25_idx = np.argsort(bm25_scores)[::-1][:top_k]
        bm25_docs = []
        from langchain.schema import Document
        for idx in top_bm25_idx:
            _src_val = source_map[idx]
            _src_val = _src_val.get("book", str(_src_val)) if isinstance(_src_val, dict) else _src_val
            doc_item = Document(page_content=all_chunk_texts[idx], metadata={"source": _src_val})
            bm25_docs.append(doc_item)
        dbg(f"BM25关键词检索召回文档数量：{len(bm25_docs)}")

        # 3.合并两路文档、全局深度去重
        all_docs = faiss_docs + bm25_docs
        unique_docs = []
        seen_content = set()
        if not hasattr(dual_retrieve, "global_seen"):
            dual_retrieve.global_seen = set()
        for doc in all_docs:
            content = doc.page_content.strip()
            if content not in seen_content and content not in dual_retrieve.global_seen:
                seen_content.add(content)
                dual_retrieve.global_seen.add(content)
                unique_docs.append(doc)
        dbg(f"两路合并去重后文档总数：{len(unique_docs)}")

        # 本地文档不足，调用外部搜索（阈值从 config 读取）
        if len(unique_docs) < MIN_LOCAL_DOCS:
            dbg("【本地知识库资料不足，启动外部联网搜索补充】")
            try:
                web_doc_list = external_web_search(opt_query, DASHSCOPE_API_KEY)
                for web_doc in web_doc_list:
                    if not web_doc.metadata.get("source"):
                        web_doc.metadata["source"] = "外网搜索资料"
                    txt = web_doc.page_content.strip()
                    if txt not in seen_content and txt not in dual_retrieve.global_seen:
                        seen_content.add(txt)
                        dual_retrieve.global_seen.add(txt)
                        unique_docs.append(web_doc)
                dbg(f"外部搜索补充完成，当前总文档数：{len(unique_docs)}")
            except Exception as search_err:
                print(f"【外部搜索调用失败，跳过联网补充】{str(search_err)}")

        # 4.Jina重排序
        ranked_docs = rerank_by_jina(opt_query, unique_docs, top=top_k)
        dbg(f"Jina重排序结束，最终送入大模型文档数：{len(ranked_docs)}")

        tip_doc = Document(page_content=f"【问诊补充提示】{ask_tip}", metadata={"source": "问诊提示文档"})
        ranked_docs.append(tip_doc)
        dual_retrieve.last_docs = ranked_docs
        return ranked_docs

    except Exception as e:
        print(f"【检索流程出错】{str(e)}，本轮检索终止，返回空文档")
        from langchain.schema import Document
        return [Document(page_content="知识库检索异常，无法调取资料", metadata={"source": "异常兜底文档"})]

# Jina重排序函数
def rerank_by_jina(query, doc_list, top=3):
    headers = {
        "Authorization": f"Bearer {JINA_API_KEY}",
        "Content-Type": "application/json"
    }
    # ---- 优化O4：每个文档截断前512字符再送重排，避免超长文档拉高Jina计费+超时 ----
    doc_texts = [(d.page_content[:512] if len(d.page_content) > 512 else d.page_content) for d in doc_list]
    payload = {
        "model": "jina-reranker-v2-base-multilingual",
        "query": query,
        "documents": doc_texts
    }
    try:
        resp = requests.post("https://api.jina.ai/v1/rerank", headers=headers, json=payload, timeout=15)
        resp.raise_for_status()
        rank_res = resp.json()["results"]
        sorted_docs = []
        for item in rank_res[:top]:
            sorted_docs.append(doc_list[item["index"]])
        return sorted_docs
    except requests.exceptions.Timeout:
        print("【Jina重排报错】接口请求超时")
        return doc_list[:top]
    except requests.exceptions.HTTPError as e:
        print(f"【Jina重排报错】接口异常：{str(e)}，检查Jina密钥余额")
        return doc_list[:top]
    except Exception as e:
        print(f"【Jina重排未知错误】{str(e)}")
        return doc_list[:top]

# 自定义混合检索器
from langchain.schema import BaseRetriever
from langchain.callbacks.manager import CallbackManagerForRetrieverRun

class MixRetriever(BaseRetriever):
    faiss_retriever: BaseRetriever
    conversation_history: str = ""
    def _get_relevant_documents(self, query: str, run_manager: CallbackManagerForRetrieverRun):
        return dual_retrieve(query, self.conversation_history, self.faiss_retriever)

# 问答链构造函数
def get_qa_chain(identity=2, history_text=""):
    try:
        if identity == 1:
            raw_retriever = doctor_db.as_retriever(search_kwargs={"k": 3})
            mix_ret = MixRetriever(faiss_retriever=raw_retriever, conversation_history=history_text)
            qa_chain = RetrievalQA.from_chain_type(
                llm=llm,
                retriever=mix_ret,
                chain_type_kwargs={"prompt": doctor_prompt}
            )
        else:
            raw_retriever = public_db.as_retriever(search_kwargs={"k": 3})
            mix_ret = MixRetriever(faiss_retriever=raw_retriever, conversation_history=history_text)
            qa_chain = RetrievalQA.from_chain_type(
                llm=llm,
                retriever=mix_ret,
                chain_type_kwargs={"prompt": public_prompt}
            )
        return qa_chain, llm
    except Exception as e:
        print(f"【问答链初始化失败】{str(e)}")
        raise

# 主交互入口
if __name__ == "__main__":
    MAX_HIST_CHAR = MAX_HISTORY_CHAR
    try:
        print("1 医师专业模式 | 2 普通养生模式")
        mode = int(input("请输入数字选择模式："))
        print("输入exit退出对话")
        history_buffer = ""
        while True:
            question = input("你的问题：")
            if question.lower() == "exit":
                print("程序正常退出")
                break
            
            # prod强制限流，dev可放开限流（由 config.RATE_LIMIT_ENABLED 控制）
            if RATE_LIMIT_ENABLED:
                allow_call, msg = check_call_limit()
                if not allow_call:
                    print(f"限制提示：{msg}")
                    continue

            current_history = history_buffer
            qa, used_llm = get_qa_chain(mode, current_history)
            res = qa.invoke({"query": question})
            answer_content = res["result"]

            # 读取本轮Token消耗并写入run_logs/token_cost.log
            try:
                usage = getattr(used_llm, "last_token_usage", None)
                if isinstance(usage, dict):
                    p_tok = usage.get("input_tokens", 0) or usage.get("prompt_tokens", 0)
                    c_tok = usage.get("output_tokens", 0) or usage.get("completion_tokens", 0)
                    t_tok = usage.get("total_tokens", (p_tok or 0) + (c_tok or 0))
                elif usage is not None:
                    p_tok = getattr(usage, "input_tokens", 0) or 0
                    c_tok = getattr(usage, "output_tokens", 0) or 0
                    t_tok = getattr(usage, "total_tokens", (p_tok or 0) + (c_tok or 0)) or 0
                else:
                    p_tok = c_tok = t_tok = 0
                save_token_record(question, int(p_tok or 0), int(c_tok or 0), int(t_tok or 0))
                dbg(f"本轮Token消耗：输入{p_tok} / 输出{c_tok} / 总计{t_tok}")
            except Exception as tok_err:
                dbg(f"Token统计写入失败：{tok_err}")

            retrieve_docs = getattr(dual_retrieve, "last_docs", [])
            tip_text = ""
            source_set = set()
            for doc in retrieve_docs:
                _src = doc.metadata.get("source", "未知来源")
                if isinstance(_src, dict):
                    _src = _src.get("book", str(_src))
                src = _src
                source_set.add(src)
                if doc.page_content.startswith("【问诊补充提示】"):
                    tip_text = doc.page_content.replace("【问诊补充提示】", "").strip()
                    break

            final_answer = answer_content
            if tip_text:
                final_answer += f"\n\n补充问诊：{tip_text}"
            if source_set:
                source_str = "、".join(list(source_set))
                final_answer += f"\n\n【参考资料文档】：{source_str}"

            print("AI回答：", final_answer)
            history_buffer += f"\n用户：{question}\nAI：{answer_content}"
            # ---- 双重截断策略：先按轮数（MAX_HISTORY_TURNS），再按字符数（MAX_HISTORY_CHAR）----
            # 1. 轮数截断：只保留最近 MAX_HISTORY_TURNS 轮，减少prompt token消耗
            _turn_parts = history_buffer.strip().split("\n用户：")
            if len(_turn_parts) > MAX_HISTORY_TURNS + 1:
                _turn_parts = _turn_parts[-(MAX_HISTORY_TURNS + 1):]
                if _turn_parts and not _turn_parts[0]:
                    history_buffer = "\n用户：".join(_turn_parts[1:])
                else:
                    history_buffer = "\n用户：".join(_turn_parts)
            # 2. 字符数兜底截断（保留原逻辑）
            MAX_HIST_CHAR = MAX_HISTORY_CHAR
            while len(history_buffer) > MAX_HIST_CHAR:
                split_res = history_buffer.split("\n用户：", 1)
                if len(split_res) > 1:
                    history_buffer = "\n用户：" + split_res[1]
                else:
                    history_buffer = ""

    except ValueError:
        print("【交互错误】模式输入必须是数字1或2，程序结束")
    except KeyboardInterrupt:
        print("\n程序被手动终止")
    except Exception as e:
        print(f"【对话运行异常】{str(e)}，可继续提问或输入exit退出")