# data/raw/ 知识源文件说明

本目录存放中医养生智能助手的知识库原始/预处理源文件：

## 文件列表

1. 中医体质.pdf (11.5 MB)         - 中医体质辨识原文 PDF
2. 中医养生学.pdf (17.78 MB)      - 中医养生学教材 PDF
3. 方剂.pdf (84.21 MB)            - 方剂学教材 PDF
4. 中医诊断学.md (0.7 MB)         - 【说明】原书为《中医诊断学.pdf》(408 MB)，
                                      因单文件 > GitHub 100 MB 上传硬限制，此处
                                      仅上传 pdfplumber 清洗后的纯文本 Markdown 版，
                                      与原 PDF 文本内容一致，不影响 FAISS/BM25 索引构建。
                                      如需原 PDF，请联系仓库维护者单独获取。

## 使用说明

构建向量库请执行：
    python src\build_faiss.py      # 从 data/processed/*.md 构建 FAISS
    python src\build_bm25.py       # 从 data/processed/*.md 构建 BM25

（注：data/raw/ 下 PDF 主要用于归档溯源，清洗流程会读取 PDF 输出到 data/processed/*.md）
