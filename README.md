# 中医养生智能助手 (TCM RAG Assistant)

> 基于 **RAG (检索增强生成)** 技术的中医养生智能问答系统，支持医师专业库和大众养生库双知识库检索，集成 FAISS 向量检索 + BM25 关键词检索 + Jina 重排序的混合检索引擎，提供 FastAPI 后端接口与 Streamlit 国风可视化前端。

---

## 📋 目录

- [✨ 项目特性](#-项目特性)
- [🛠 技术栈](#-技术栈)
- [📁 项目结构](#-项目结构)
- [🖥 访问地址](#-访问地址)
- [🚀 方案一：源码启动（开发者模式）](#-方案一源码启动开发者模式)
- [📦 方案二：EXE 打包部署（最终用户模式）](#-方案二exe-打包部署最终用户模式)
- [🔑 API 密钥配置](#-api-密钥配置)
- [🌐 API 接口文档](#-api-接口文档)
- [⚙️ 可开源文件清单](#️-可开源文件清单)
- [📝 Git 仓库初始化与推送](#-git-仓库初始化与推送)
- [🔒 安全说明](#-安全说明)

---

## ✨ 项目特性

| 特性 | 说明 |
|------|------|
| 🔀 **混合检索引擎** | FAISS 向量语义检索 + BM25 关键词检索 + Jina AI 重排序，三路融合提升召回准确率 |
| 🏥 **双知识库隔离** | 医师专业库（《方剂》《中医诊断学》）+ 大众养生库（《中医体质》《中医养生学》），权限分级 |
| 🔄 **对话上下文管理** | 双重截断策略（轮数 + 字符数），每轮重置全局去重集合，避免上下文过长与内存泄漏 |
| 📂 **文件监听增量更新** | watchdog 实时监控 `data/processed/` 下 MD 文档变动，自动触发知识库增量重建 |
| 📊 **可视化管理面板** | 侧边栏管理面板：Token 消耗趋势、知识库状态、问答数据分析、异常告警日志 |
| 🔐 **AES 密钥加密存储** | 所有 API 密钥通过 Fernet(AES) 加密存入 `.secure_env`，运行时注入进程内存，不落明文 |
| 🌐 **联网搜索兜底** | 本地知识库文档不足时，自动调用 DashScope 联网搜索补充资料 |
| 📈 **低分样本自动闭环** | 用户评分低分问答自动生成纠正文档，下一轮构建时补充进知识库 |
| ⚠️ **全局异常兜底** | FastAPI 全局异常捕获、向量库加载失败弹窗告警，避免服务崩溃 |

---

## 🛠 技术栈

| 分层 | 技术选型 | 版本范围 |
|------|----------|----------|
| **后端框架** | FastAPI + Uvicorn | fastapi 0.104.x, uvicorn 0.24.x |
| **前端框架** | Streamlit | 1.28.x ~ 1.37.x |
| **RAG 链路** | LangChain + LangChain Community | 0.1.x, 0.0.20+ |
| **向量检索** | FAISS-CPU | 1.7.x ~ 1.8.x |
| **关键词检索** | rank_bm25 | 0.2.2+ |
| **大模型** | 通义千问 DashScope (qwen-flash/qwen-plus) | dashscope 1.18.x+ |
| **向量模型** | text-embedding-v1 (DashScope) | 1536 维 |
| **重排序** | Jina Reranker v2 | jina-reranker-v2-base-multilingual |
| **密钥安全** | cryptography (Fernet AES) | 41.x+ |
| **文件监听** | watchdog | 3.x+ |
| **PDF 清洗** | pdfplumber + PyMuPDF (fitz) | 0.10.x, 1.23.x+ |
| **数据库** | SQLite（对话历史 + 反馈评分） | 内置 |
| **打包工具** | PyInstaller (onedir 模式) | 6.0+ |

---

## 📁 项目结构

```
tcm-rag-assistant/
├── config.py                 # 全局配置（Path 统一路径、推理参数、检索阈值、可调参数面板）
├── config.example.toml       # Streamlit 配置模板（复制为 .streamlit/config.toml 使用）
├── main_api.py               # FastAPI 后端入口（端口 8000，CORS 全开）
├── web_ui.py                 # Streamlit 前端入口（端口 8501，国风 UI）
├── launcher.py               # EXE 模式统一启动器（先起 API 再起前端）
├── tcm.spec                  # PyInstaller 打包配置
├── requirements.txt          # Python 依赖清单
├── .gitignore                # Git 忽略规则（密钥/向量库/数据库/日志全屏蔽）
├── init.bat                  # 一键初始化脚本（安装依赖+加密密钥+建库）
├── start_api.bat             # 一键启动后端 API
├── build.bat                 # 一键打包 EXE 脚本
│
├── src/
│   ├── chat.py               # 对话核心：混合检索+重排+上下文截断+去重集合重置
│   ├── build_faiss.py        # FAISS 向量库构建（全量+增量）
│   ├── build_bm25.py         # BM25 关键词索引构建
│   ├── file_watch.py         # watchdog 文件监听增量更新
│   ├── knowledge_loop.py     # 低分样本闭环+知识库刷新
│   ├── secret_crypto.py      # AES 密钥加密/解密（init_secrets 注入 os.environ）
│   ├── encrypt_keys.py       # 交互式密钥加密脚本（生成 .secure_env + secret.key）
│   ├── feedback_db.py        # SQLite 反馈评分与对话历史持久化
│   ├── auth.py               # 管理员接口鉴权
│   ├── logger.py             # 日志模块（按日期归档、异常告警持久化）
│   ├── cleaner.py            # PDF 清洗流水线
│   ├── file_tracker.py       # 文件变更追踪
│   ├── query_rewrite/        # 双向 Query 改写（语义优化+关键词提取）
│   │   ├── __init__.py
│   │   └── rewrite_core.py
│   └── external_search/      # 联网搜索 API 封装
│       ├── __init__.py
│       └── search_api.py
│
├── data/
│   ├── raw/                  # 原始 PDF 文档（开源，需自行清洗为 MD）
│   │   ├── 中医体质.pdf
│   │   ├── 中医养生学.pdf
│   │   ├── 中医诊断学.pdf
│   │   └── 方剂.pdf
│   ├── processed/            # 清洗后 MD 文档（本地生成，Git 不上传）
│   └── tmp/                  # PDF 分块临时目录（自动清理）
│
├── docs/                     # 项目文档
│   └── auto_fix_record.md
│
# === 以下目录/文件本地生成，Git 不上传（参见 .gitignore）===
├── faiss_store/              # FAISS 向量索引 + BM25 chunks/source JSON
├── vector_backup/            # 向量库备份
├── db/                       # 数据库目录
├── logs/                     # 日志归档（按日期）
├── run_logs/                 # 运行时日志 + Token 统计
├── cache/                    # 临时缓存
├── secret.key                # 🔴 AES 主密钥（不可丢失、不可上传！）
├── .secure_env               # 🔴 AES 加密后的密钥仓（DASHSCOPE/JINA 等）
├── feedback.db               # SQLite 反馈数据库（本地生成）
├── auth.db                   # SQLite 认证数据库（本地生成）
├── build/ dist/              # PyInstaller 打包中间产物
└── __pycache__/              # Python 编译缓存
```

---

## 🖥 访问地址

| 服务 | 地址 | 说明 |
|------|------|------|
| 🌐 **Streamlit 前端界面** | http://127.0.0.1:8501 | 用户主界面 + 侧边栏管理面板（密钥登录） |
| ⚙️ **FastAPI 后端接口** | http://127.0.0.1:8000 | API 服务根路径 |
| 📖 **Swagger API 文档** | http://127.0.0.1:8000/docs | 交互式接口调试文档 |
| 📘 **ReDoc API 文档** | http://127.0.0.1:8000/redoc | 美观的 API 参考文档 |

---

## 🚀 方案一：源码启动（开发者模式）

### 环境要求

| 项 | 最低要求 | 推荐配置 |
|----|----------|----------|
| 操作系统 | Windows 10 x64 | Windows 10/11 x64 |
| Python 版本 | 3.10.x | **3.10.11**（langchain 兼容性最佳） |
| 内存 | 4 GB | 8 GB+ |
| 磁盘 | 2 GB（含向量库） | 5 GB+ |
| 网络 | ✅ 必须（DashScope/Jina API 调用） | 稳定宽带 |

### 分步执行指令

```powershell
# ========== Step 1：进入项目目录 ==========
cd D:\你的项目路径\tcm-rag-assistant

# ========== Step 2：创建并激活虚拟环境（可选但推荐） ==========
python -m venv venv
.\venv\Scripts\Activate.ps1

# ========== Step 3：安装 Python 依赖 ==========
pip install -r requirements.txt

# ========== Step 4：加密写入 API 密钥（首次运行必做） ==========
# 按提示依次输入 3 组密钥：DASHSCOPE_API_KEY、JINA_API_KEY、ADMIN_SECRET_KEY
python src\encrypt_keys.py
# 执行后会生成：.secure_env（加密密钥仓） + secret.key（AES主密钥）
# ⚠️  请备份 secret.key！丢失后无法解密 .secure_env

# ========== Step 5：创建项目目录 ==========
python config.py --test

# ========== Step 6：清洗 PDF 为 MD 文档（可选，已有 processed 可跳过） ==========
# （可用 pdfplumber / MinerU 等工具，输出到 data/processed/*.md）

# ========== Step 7：构建 FAISS 向量库 ==========
python src\build_faiss.py
# 预计耗时：5-15 分钟（取决于文档量与网络，分批嵌入防限流）

# ========== Step 8：构建 BM25 关键词索引 ==========
python src\build_bm25.py

# ========== Step 9：启动 FastAPI 后端（端口 8000）==========
# 新开一个终端窗口执行：
python main_api.py
# ✅ 启动成功会显示：Uvicorn running on http://0.0.0.0:8000

# ========== Step 10：启动 Streamlit 前端（端口 8501）==========
# 再开一个终端窗口执行：
python -m streamlit run web_ui.py --server.port 8501
# ✅ 浏览器会自动打开 http://127.0.0.1:8501

# ========== Step 11（可选）：启动文件监听增量更新 ==========
# 再开一个终端，修改 MD 后自动增量重建向量库：
python src\file_watch.py
```

---

## 📦 方案二：EXE 打包部署（最终用户模式）

### 环境要求

| 项 | 要求 |
|----|------|
| 操作系统 | Windows 10/11 x64 |
| VC++ 运行库 | Visual C++ Redistributable 2015-2022（[微软官网下载](https://learn.microsoft.com/zh-cn/cpp/windows/latest-supported-vc-redist)） |
| 内存 | ≥ 4 GB |
| 磁盘 | ≥ 3 GB（PyInstaller 单目录约 1.5~2.5 GB） |
| 网络 | ✅ 必须（DashScope/Jina API 调用） |

### 打包流程（开发机执行一次）

```powershell
# ========== 前置条件：先完成【源码启动】Step 1~8 ==========
# 确保 faiss_store/ 向量库已构建、.secure_env + secret.key 已生成

# ========== Step 1：安装 PyInstaller ==========
pip install pyinstaller>=6.0.0

# ========== Step 2：一键打包（使用 tcm.spec）==========
pyinstaller tcm.spec --clean
# 或直接双击 build.bat
# 产物位置：dist\中医养生智能助手\

# ========== Step 3：拷贝外部资源到打包目录 ==========
# PyInstaller 不会打包大的二进制索引，需手动拷贝：
xcopy /E /I faiss_store dist\中医养生智能助手\faiss_store\
# 如存在 vector_backup/ 也一并拷贝（可选）
```

### 最终用户启动指令

```powershell
# ========== 用户拿到打包后的文件夹后 ==========
# 1. 进入 dist\中医养生智能助手\ 目录
cd 中医养生智能助手

# 2. 检查必须文件是否完整：
#    ✅ 中医养生智能助手.exe
#    ✅ .secure_env + secret.key
#    ✅ faiss_store\ 目录（含 doctor_index / public_index / chunks_data.json / source_data.json）

# 3. 双击运行
中医养生智能助手.exe
#    或命令行运行（可看日志）：
.\中医养生智能助手.exe

# 4. 等待 15~30 秒，浏览器自动打开 http://127.0.0.1:8501
#    后端 API 自动运行于 http://127.0.0.1:8000
```

---

## 🔑 API 密钥配置

本项目需要以下 3 组密钥，**全部通过 AES 加密存储**，永不落明文：

| 密钥变量 | 获取来源 | 用途 |
|----------|----------|------|
| `DASHSCOPE_API_KEY` | [阿里云 DashScope 控制台](https://dashscope.console.aliyun.com/) | 大模型推理、向量嵌入、联网搜索 |
| `JINA_API_KEY` | [Jina AI 官网](https://jina.ai/) | 检索结果重排序（提升准确率） |
| `ADMIN_SECRET_KEY` | 自定义（建议 ≥ 16 位随机字符串） | 侧边栏管理面板登录密钥 |

**配置方法：**

```powershell
python src\encrypt_keys.py
```

按交互式提示依次输入 3 组密钥，运行成功后：
- ✅ 生成 `.secure_env`（AES-CBC 加密密钥仓）
- ✅ 生成 `secret.key`（Fernet 主密钥，请离线备份！）
- ✅ 自动删除输入时可能创建的临时 `.env`

> 🚨 **紧急提示**：`secret.key` 是解密 `.secure_env` 的唯一凭证，丢失后所有密钥无法恢复，必须重新加密。**严禁提交到 Git / 云盘！**

---

## 🌐 API 接口文档

启动 FastAPI 后访问 Swagger 文档：http://127.0.0.1:8000/docs

### 核心接口一览

| 方法 | 路径 | 鉴权 | 说明 |
|------|------|------|------|
| `POST` | `/api/chat` | ❌ 公开 | 发起问答，请求体 `{question, mode, history}` |
| `GET` | `/api/config/get` | ✅ 管理员 | 获取全部可调控配置参数 |
| `POST` | `/api/config/update` | ✅ 管理员 | 修改运行时配置（LLM模型/温度/截断等） |
| `POST` | `/api/faiss/reload` | ✅ 管理员 | 重新加载 FAISS 双库到内存 |
| `GET` | `/api/log/token` | ✅ 管理员 | 查询 Token 消耗统计日志 |
| `GET` | `/api/dashboard/stats` | ✅ 管理员 | 知识库状态：FAISS 双库向量数、BM25 片段数 |
| `GET` | `/api/dashboard/qa` | ✅ 管理员 | 问答数据分析：平均评分、低分样本数、调用趋势 |
| `GET/POST` | `/api/log/alert` | ✅ 管理员 | 异常告警日志读写（持久化到文件） |

> 🔒 **鉴权方式**：请求头携带 `X-Admin-Secret: {ADMIN_SECRET_KEY}`

---

## ⚙️ 可开源文件清单

✅ **允许上传 Git 的文件**（已通过 `.gitignore` 校验）：

```
├── src/                          # 全部源码（含子模块）
├── data/raw/                     # 原始 PDF 知识库文档
├── docs/                         # 项目文档目录
├── .gitignore                    # Git 忽略规则
├── README.md                     # 项目说明（本文件）
├── config.py                     # 全局配置模块（Path 统一路径）
├── config.example.toml           # Streamlit 配置模板
├── main_api.py                   # FastAPI 后端入口
├── web_ui.py                     # Streamlit 前端入口
├── launcher.py                   # EXE 统一启动器
├── requirements.txt              # Python 依赖清单
├── tcm.spec                      # PyInstaller 打包配置模板
├── init.bat                      # 一键初始化脚本
├── start_api.bat                 # 后端启动脚本
└── build.bat                     # EXE 打包脚本
```

🔴 **绝对禁止上传**（已在 `.gitignore` 屏蔽，`git status` 验证通过）：

```
secret.key / .secure_env          # 🔴 AES 密钥与加密密钥仓
faiss_store/ / vector_backup/     # 向量库索引与备份（大文件 + 可重建）
*.db / db/                        # SQLite 数据库（真实用户对话/评分）
logs/ / run_logs/                 # 日志（含用户隐私、调用记录）
data/processed/                   # 清洗后 MD + 低分纠正文档（可重建）
data/tmp/ / cache/                # 临时文件
build/ / dist/                    # PyInstaller 打包产物
__pycache__/ / *.pyc              # Python 编译缓存
*.exe / *.pkg / *.pyz             # 可执行打包文件
clean_simple.py                   # 临时调试脚本
src/file_tracker.json             # 文件监听运行时状态
.vscode/ / .idea/                 # IDE 私有配置
```

---

## 📝 Git 仓库初始化与推送

### 完整终端命令（PowerShell）

```powershell
# ========== 0. 前置校验 ==========
# 先确认敏感文件不会被追踪（输出应为 0 行敏感文件）：
git status --porcelain
# 预期只显示上一节【可开源文件清单】中的文件

# ========== 1. 初始化 Git 仓库 ==========
git init
git branch -M main

# ========== 2. 配置 Git 用户信息 ==========
# 替换为你的 GitHub 用户名和邮箱
git config user.name "YourGitHubName"
git config user.email "your-email@example.com"

# ========== 3. 添加可开源文件到暂存区 ==========
git add .gitignore README.md requirements.txt
git add config.py config.example.toml
git add main_api.py web_ui.py launcher.py
git add tcm.spec init.bat start_api.bat build.bat
git add src/
git add data/raw/
git add docs/

# ========== 4. 再次确认暂存区无敏感文件 ==========
git status --short
# ⚠️  仔细检查输出：不应出现 secret.key / .secure_env / faiss_store/ / *.db / logs/

# ========== 5. 提交代码 ==========
git commit -m "feat: 初始化中医养生RAG智能助手开源仓库

- 双模式检索引擎：FAISS向量 + BM25关键词 + Jina重排
- 医师专业库 + 大众养生库双知识库分级
- FastAPI后端 + Streamlit国风前端分离架构
- AES密钥加密存储 + 每轮对话去重重置
- 文件监听增量更新 + 低分样本自动闭环
- 侧边栏管理面板：Token趋势/知识库状态/QA分析/告警日志"

# ========== 6. 关联 GitHub 远程仓库 ==========
# 先在 GitHub 网页创建空仓库，复制仓库地址，替换下方 URL
# HTTPS 方式（推荐，Windows 下 Credential Manager 托管凭据）：
git remote add origin https://github.com/YourGitHubName/tcm-rag-assistant.git
# SSH 方式（需配置 SSH Key）：
# git remote add origin git@github.com:YourGitHubName/tcm-rag-assistant.git

# ========== 7. 推送到 GitHub ==========
git push -u origin main

# ✅ 推送成功后，刷新 GitHub 页面确认文件清单与本地一致
```

### 后续日常提交

```powershell
# 修改代码后：
git add <修改的文件>
git commit -m "fix: 修复xxx问题 / feat: 新增xxx功能"
git push
```

---

## 🔒 安全说明

1. **密钥安全**
   - 所有 API 密钥通过 AES-128-CBC (Fernet) 加密，运行时仅注入进程内存
   - `secret.key` 建议离线备份，严禁提交到公开仓库、发送到聊天工具

2. **用户数据安全**
   - 对话历史与用户评分落盘前需确认合规性
   - 真实部署前建议开启 `RUN_ENV=prod`，强制限流并隐藏调试日志

3. **商用部署建议**
   - 修改默认管理员密钥 `ADMIN_SECRET_KEY`，运行 `python src/encrypt_keys.py` 重写
   - 启用 `RATE_LIMIT_ENABLED=true` 限制每日调用上限
   - 配置反向代理（Nginx）启用 HTTPS，避免接口裸奔
   - 定期备份 `faiss_store/` 与数据库文件

4. **路径标准化**
   - 全部路径通过 `config.py` 的 `Path` 对象动态拼接，兼容源码与 EXE 模式
   - `sys.frozen` 检测自动切换 `BASE_DIR` 计算逻辑，无硬编码绝对路径

5. **对话上下文防护**
   - 每轮问答 `dual_retrieve.global_seen.clear()` 重置去重集合
   - 历史对话按 `MAX_HISTORY_TURNS`（轮数）+ `MAX_HISTORY_CHAR`（字符）双重截断

---

## 📮 相关链接

- [DashScope API 控制台](https://dashscope.console.aliyun.com/)
- [Jina AI API](https://jina.ai/reranker)
- [LangChain 中文文档](https://python.langchain.com/)
- [FAISS 官方文档](https://github.com/facebookresearch/faiss)
- [Streamlit 文档](https://docs.streamlit.io/)
- [FastAPI 官方文档](https://fastapi.tiangolo.com/zh/)

---

*Made with ❤️ for Traditional Chinese Medicine Knowledge Preservation*
