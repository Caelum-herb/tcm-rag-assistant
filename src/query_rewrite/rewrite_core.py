import os
# 顶部清空代理环境变量，避免7897代理端口报错
for _proxy_key in list(os.environ.keys()):
    if _proxy_key.lower() in ("http_proxy", "https_proxy", "all_proxy", "ws_proxy", "wss_proxy"):
        os.environ.pop(_proxy_key, None)
os.environ["NO_PROXY"] = "*"
os.environ["no_proxy"] = "*"

from langchain_community.llms import Tongyi
import json
import sys as _sys
_src = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _src not in _sys.path:
    _sys.path.insert(0, _src)
from secret_crypto import init_secrets

init_secrets()

# 中医问诊全域歧义词典，新增歧义表述仅在此处扩展条目
DISAMBIGUATION_DICT = [
    # 体型体重相关歧义
    {"phrase": "瘦不下来", "explanation": "用户身体肥胖，诉求是减脂减重，绝对禁止解读为身形单薄、消瘦、需要增重调理"},
    {"phrase": "体重减不掉", "explanation": "用户体内痰湿堆积导致肥胖，目标是降低体重，排除体虚瘦弱增肥思路"},
    {"phrase": "虚胖", "explanation": "水湿痰湿停滞引发浮肿肥胖，和气血亏虚造成的形体瘦弱严格区分，调理以祛湿为主而非补益增重"},
    # 发热体温相关歧义
    {"phrase": "烧一直不退", "explanation": "用户存在高热发烧症状，需清热退热，禁用温补类调理方案，不按畏寒虚寒辨证"},
    {"phrase": "高烧不退", "explanation": "内热或外感引发持续高热，核心思路泻火散热，不能采用温补补虚治法"},
    # 血压指标相关歧义
    {"phrase": "血压降不下去", "explanation": "用户属于高血压，调理重点平肝潜阳降压，完全不适用低血压益气升阳方案"},
    # 火气相关歧义
    {"phrase": "上火", "explanation": "必须区分实火与虚火：咽痛长痘便秘属于实火；潮热盗汗手心发热属于阴虚虚火，不可笼统温补"},
    # 湿气相关歧义
    {"phrase": "湿气重", "explanation": "分两类：痰湿造成肥胖浮肿、脾虚气虚造成乏力消瘦；用户提减脂减重时默认判定痰湿肥胖"},
    # 体虚多义歧义
    {"phrase": "体虚", "explanation": "单独体虚代表气血不足、身形瘦弱；搭配虚胖则代表痰湿浮肿肥胖，二者调理方向相反，严格区分语境"}
]

# 初始化大模型
rewrite_llm = Tongyi(
    model="qwen-flash",
    temperature=0.0
)

def get_all_disambiguation_rules() -> str:
    """统一生成完整强制消歧规则文本，注入提示词最前端"""
    rule_content = "=====硬性强制消歧规则，违反以下任意规则，回答判定无效=====\n"
    rule_content += "1.口语句式规则：带有不下来、降不下去、减不掉、难降低，全部代表指标/体型偏高，用户想要下调改善；\n"
    rule_content += "2.多义字固定区分标准：\n"
    rule_content += "瘦：搭配减脂、减重、瘦不下来，一律判定肥胖减脂需求；只有吃不胖、形体消瘦、食少瘦弱，判定单薄体虚；\n"
    rule_content += "虚：虚胖=痰湿肥胖；单纯体虚=气血不足身形瘦弱；\n"
    rule_content += "湿气：减脂场景默认痰湿肥胖；乏力食少场景判定脾虚瘦弱；\n"
    rule_content += "3.下面固定短语释义必须严格遵守：\n"
    for item in DISAMBIGUATION_DICT:
        rule_content += f"短语「{item['phrase']}」释义：{item['explanation']}\n"
    rule_content += "4.用户口语化省略提问，务必补全完整语境，禁止断章取义反向解读用户诉求\n"
    return rule_content

def detect_query_type(conversation_history: str, current_query: str) -> dict:
    """
    顶层意图识别，五大改写类型：多意图>模糊指代>上下文依赖>对比>反问
    返回结构：{"query_type":"分类名称","rewritten_query":"消歧完整问句","confidence":0~1小数}
    """
    base_dis_rule = get_all_disambiguation_rules()
    instruction = f"""
你是专业中医问诊查询改写工具，{base_dis_rule}
改写任务优先级固定排序：多意图型 > 模糊指代型 > 上下文依赖型 > 反问型
五类改写执行细则：
1.上下文依赖：结合对话历史补齐省略内容，生成独立完整问句
2.对比型：补全两组对比主体，清晰写出对比诉求
3.模糊指代：把代词替换成对话内明确事物，消除指代歧义
4.多意图：多个问题拆分开，用逗号分隔全部写入改写句
5.反问型：转换成中立客观陈述句，适配知识库检索查询

输出硬性约束：只返回标准JSON，无多余解释、前言、备注；
JSON固定三个字段：query_type、rewritten_query、confidence（置信度0到1之间）
"""
    prompt = f"""
### 强制改写规则
{instruction}
### 对话历史上下文
{conversation_history}
### 用户当前原始提问
{current_query}
### 仅输出JSON结果：
"""
    resp = rewrite_llm.invoke(prompt)
    # 清洗截取JSON内容
    clean_text = resp.strip()
    json_start = clean_text.find("{")
    json_end = clean_text.rfind("}") + 1
    json_data = clean_text[json_start:json_end]
    result = json.loads(json_data)
    return result

def bidirectional_rewrite(conversation_history: str, origin_query: str):
    """
    双向改写总入口函数
    返回三组内容：
    1.opt_query：消歧优化后的完整问句，供给FAISS向量检索
    2.keyword_query：提取病症、药材、体质关键词，供给BM25检索
    3.ask_supplement：辨证补充问诊句，对话结尾给到用户追问
    """
    detect_res = detect_query_type(conversation_history, origin_query)
    opt_query = detect_res["rewritten_query"]

    # 通用兜底校验：检测歧义短语，改写结果缺失对应限定描述则补充语境
    for rule_item in DISAMBIGUATION_DICT:
        phrase = rule_item["phrase"]
        if phrase not in origin_query:
            continue
        # 匹配对应场景关键词
        if phrase in ("瘦不下来", "体重减不掉", "虚胖"):
            target_tag = ["肥胖", "痰湿", "减脂"]
        elif phrase in ("烧一直不退", "高烧不退"):
            target_tag = ["发烧", "高热", "退热"]
        elif phrase == "血压降不下去":
            target_tag = ["高血压", "平肝降压"]
        else:
            target_tag = []
        # 改写句缺少场景标签，补充自然语境
        has_tag = any(tag in opt_query for tag in target_tag)
        if not has_tag and len(target_tag) > 0:
            opt_query = f"结合中医场景，{rule_item['explanation']}，完整问题：{origin_query}"

    # 关键词与补充问诊提取
    extract_prompt = f"""
中医提取规范，严格固定两行格式输出，无多余文字：
第一行：关键词：仅提取病症、体质、方剂、中药材名词，词语空格隔开
第二行：反问：1句辨证追问，询问病程、伴随症状、体质情况
待处理文本：{opt_query}
"""
    extract_resp = rewrite_llm.invoke(extract_prompt)
    keyword_query = ""
    ask_supplement = ""
    for line in extract_resp.splitlines():
        line = line.strip()
        if line.startswith("关键词："):
            keyword_query = line.replace("关键词：", "").strip()
        elif line.startswith("反问："):
            ask_supplement = line.replace("反问：", "").strip()
    # 提取失效兜底处理
    if not keyword_query:
        keyword_query = " ".join(opt_query.replace("，", " ").replace("。", " ").split())

    return opt_query, keyword_query, ask_supplement