import os
import argparse
import time
import requests
import zipfile
from pathlib import Path
from secret_crypto import init_secrets, get_secret
import unicodedata
import re
import warnings
from requests.adapters import HTTPAdapter
import pytesseract
from PIL import Image
pytesseract.pytesseract.tesseract_cmd = r'D:\TesseractOCR\tesseract.exe'

# 屏蔽SSL证书警告
warnings.filterwarnings("ignore", message="Unverified HTTPS request")

# 从加密文件解密加载密钥（替代明文 .env）
BASE_DIR = Path(__file__).parent.parent
init_secrets()
API_KEY = get_secret("MINERU_API_KEY")

# 全局会话配置：统一重试、关闭证书校验、绕过本地代理直连
session = requests.Session()
retry_adapter = HTTPAdapter(max_retries=3)
session.mount("https://", retry_adapter)
session.mount("http://", retry_adapter)
session.verify = False
session.trust_env = False  # 绕过系统代理，避免热点/宽带切换时SSL断连

# 路径配置
DATA_RAW = BASE_DIR / "data" / "raw"
DATA_PROCESSED = BASE_DIR / "data" / "processed"
DATA_TMP = BASE_DIR / "data" / "tmp"  # 拆分后的临时分块PDF
DATA_PROCESSED.mkdir(exist_ok=True, parents=True)
DATA_TMP.mkdir(exist_ok=True, parents=True)

# MinerU API 限制
MAX_PAGES = 200       # 单文件最大页数
MAX_FILE_SIZE_MB = 200  # 单文件最大体积
SAFE_SIZE_MB = 180    # 拆分时预留安全余量

# ============================================================
# 文本清洗
# ============================================================
def tcm_text_clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    text = "".join(c for c in text if unicodedata.category(c)[0] != "C")
    return text.strip()

# ============================================================
# PDF 拆分：超过200页或超过180MB的PDF按页拆分成多个分块
# ============================================================
def split_pdf(pdf_path: Path) -> list:
    """返回拆分后的分块路径列表；无需拆分时返回 [pdf_path] 自身。"""
    import fitz

    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    file_size_mb = pdf_path.stat().st_size / (1024 * 1024)

    # 按体积约束计算每块页数
    avg_page_mb = file_size_mb / total_pages if total_pages else 0
    pages_by_size = int(SAFE_SIZE_MB / avg_page_mb) if avg_page_mb > 0 else MAX_PAGES
    pages_per_chunk = max(1, min(MAX_PAGES, pages_by_size))

    if total_pages <= pages_per_chunk and file_size_mb <= SAFE_SIZE_MB:
        doc.close()
        return [pdf_path]

    chunk_count = (total_pages + pages_per_chunk - 1) // pages_per_chunk
    print(f"✂️ {pdf_path.name} 共 {total_pages} 页 / {file_size_mb:.1f}MB，"
          f"拆分为 {chunk_count} 块（每块 ≤{pages_per_chunk} 页）")

    chunks = []
    for idx, start in enumerate(range(0, total_pages, pages_per_chunk)):
        end = min(start + pages_per_chunk, total_pages)
        chunk_doc = fitz.open()
        chunk_doc.insert_pdf(doc, from_page=start, to_page=end - 1)
        chunk_name = f"{pdf_path.stem}_p{start + 1}-{end}.pdf"
        chunk_path = DATA_TMP / chunk_name
        chunk_doc.save(chunk_path)
        chunk_doc.close()
        chunk_size = chunk_path.stat().st_size / (1024 * 1024)
        print(f"   → 分块 {idx + 1}/{chunk_count}: {chunk_name}（{end - start}页, {chunk_size:.1f}MB）")
        chunks.append(chunk_path)

    doc.close()
    return chunks

# ============================================================
# 单个分块解析：申请上传链接 -> PUT上传 -> 轮询 -> 下载清洗
# ============================================================
def clean_one_chunk(chunk_path: Path) -> Path | None:
    """解析单个PDF分块，返回生成的 .md 路径；失败返回 None。"""
    if not chunk_path.exists():
        print(f"❌ 文件不存在：{chunk_path}")
        return None

    size_mb = chunk_path.stat().st_size / (1024 * 1024)
    if size_mb > MAX_FILE_SIZE_MB:
        print(f"⚠️ {chunk_path.name} 仍超过 {MAX_FILE_SIZE_MB}MB，跳过（请手动拆得更细）")
        return None

    auth_headers = {"Authorization": f"Bearer {API_KEY}"}

    # 1. 申请预签名上传链接
    print(f"📤 {chunk_path.name}（{size_mb:.1f}MB）申请上传链接...")
    try:
        resp = session.post(
            "https://mineru.net/api/v4/file-urls/batch",
            headers={**auth_headers, "Content-Type": "application/json"},
            json={
                "files": [{"name": chunk_path.name, "is_ocr": True}],
                "model_version": "pipeline",
            },
            timeout=60,
        )
        resp.raise_for_status()
        result = resp.json()
        if result.get("code") != 0:
            print(f"❌ 申请上传链接失败：{result.get('msg')}")
            return None
        batch_id = result["data"]["batch_id"]
        upload_url = result["data"]["file_urls"][0]
    except Exception as e:
        print(f"❌ 申请上传链接失败：{e}")
        return None

    # 2. PUT 上传文件到预签名 URL
    print(f"📤 {chunk_path.name} 上传中...")
    try:
        with open(chunk_path, "rb") as f:
            up = requests.put(upload_url, data=f, timeout=600, verify=False)
        if up.status_code != 200:
            print(f"❌ {chunk_path.name} 上传失败，状态码：{up.status_code}")
            return None
    except Exception as e:
        print(f"❌ {chunk_path.name} 上传失败：{e}")
        return None

    print(f"✅ {chunk_path.name} 上传完成，batch_id={batch_id}，等待解析...")

    # 3. 轮询批量任务结果
    start = time.time()
    zip_link = ""
    while True:
        if time.time() - start > 1800:
            print(f"⏰ {chunk_path.name} 解析超时30分钟，跳过")
            return None
        try:
            res = session.get(
                f"https://mineru.net/api/v4/extract-results/batch/{batch_id}",
                headers=auth_headers,
                timeout=60,
            )
        except Exception:
            print("⚠️ 查询失败，10秒后重试")
            time.sleep(10)
            continue

        if res.status_code != 200:
            print(f"⚠️ 查询异常，状态码：{res.status_code}，10秒后重试")
            time.sleep(10)
            continue

        data_raw = res.json().get("data", {})
        # data 可能是 list 或 dict（含 extract_result 字段）
        if isinstance(data_raw, list):
            items = data_raw
        elif isinstance(data_raw, dict):
            items = data_raw.get("extract_result") or data_raw.get("results") or []
            if isinstance(items, dict):
                items = list(items.values())
        else:
            items = []

        item = items[0] if items else {}
        state = item.get("state")

        if state == "done":
            zip_link = item.get("full_zip_url", "")
            if not zip_link:
                print(f"❌ {chunk_path.name} 解析完成但无下载链接：{item}")
                return None
            break
        elif state == "failed":
            print(f"❌ {chunk_path.name} 解析失败：{item.get('err_msg', '未知错误')}")
            return None
        else:
            progress = item.get("extract_progress", {}) or {}
            extracted = progress.get("extracted_pages", 0)
            total = progress.get("total_pages", 0)
            if total:
                print(f"⏳ {chunk_path.name} 解析中... {extracted}/{total} 页")
            else:
                print(f"⏳ {chunk_path.name} 解析中... 状态：{state or '排队中'}")
            time.sleep(10)

    # 4. 下载结果压缩包
    print(f"📥 {chunk_path.name} 下载解析结果...")
    zip_file = DATA_PROCESSED / f"{chunk_path.stem}.zip"
    try:
        with session.get(zip_link, stream=True, timeout=300, headers=auth_headers) as r:
            r.raise_for_status()
            with open(zip_file, "wb") as f:
                for chunk in r.iter_content(8192):
                    f.write(chunk)
    except Exception as e:
        print(f"❌ 压缩包下载失败：{e}")
        zip_file.unlink(missing_ok=True)
        return None

    # 5. 解压并清洗 md 文件
    output_md = DATA_PROCESSED / f"{chunk_path.stem}.md"
    try:
        with zipfile.ZipFile(zip_file, "r") as zf:
            for name in zf.namelist():
                if "full.md" in name:
                    zf.extract(name, DATA_PROCESSED)
                    temp_md = DATA_PROCESSED / name
                    with open(temp_md, "r", encoding="utf-8") as f:
                        raw_txt = f.read()
                    clean_txt = tcm_text_clean(raw_txt)
                    with open(output_md, "w", encoding="utf-8") as f:
                        f.write(clean_txt)
                    temp_md.unlink()
                    break
    except Exception as e:
        print(f"❌ 解压/清洗失败：{e}")
        zip_file.unlink(missing_ok=True)
        return None

    zip_file.unlink()
    print(f"✅ {chunk_path.name} 清洗完成：{output_md}")
    return output_md

# ============================================================
# 合并分块 md：将同一原始PDF的所有分块结果合并为一个文件
# ============================================================
def merge_chunk_mds(md_paths: list, output_path: Path):
    """按分块顺序合并 md 文件，分块之间用分隔线连接。"""
    with open(output_path, "w", encoding="utf-8") as out:
        for i, md_path in enumerate(md_paths):
            if i > 0:
                out.write("\n\n---\n\n")
            with open(md_path, "r", encoding="utf-8") as f:
                out.write(f.read())
    print(f"📝 已合并 {len(md_paths)} 个分块 → {output_path}")

# ============================================================
# 处理单个原始PDF：拆分 → 逐块解析 → 合并
# ============================================================
def process_original_pdf(pdf_path: Path):
    print(f"\n{'=' * 60}")
    print(f"📄 处理：{pdf_path.name}")
    print(f"{'=' * 60}")

    # 1. 拆分
    chunks = split_pdf(pdf_path)

    # 2. 逐块解析
    chunk_mds = []
    for idx, chunk in enumerate(chunks, 1):
        print(f"\n--- 分块 {idx}/{len(chunks)} ---")
        md_path = clean_one_chunk(chunk)
        if md_path:
            chunk_mds.append(md_path)

    # 3. 合并（多于一个分块时才合并）
    final_md = DATA_PROCESSED / f"{pdf_path.stem}.md"
    if not chunk_mds:
        print(f"❌ {pdf_path.name} 所有分块解析失败，无输出")
        return False
    elif len(chunk_mds) == 1:
        # 单分块：直接重命名
        chunk_mds[0].rename(final_md)
        print(f"✅ {pdf_path.name} 完成：{final_md}")
    else:
        merge_chunk_mds(chunk_mds, final_md)
        # 清理分块 md
        for md in chunk_mds:
            md.unlink(missing_ok=True)
        print(f"✅ {pdf_path.name} 全部分块合并完成：{final_md}")

    # 4. 清理临时分块 PDF（保留原始PDF）
    for chunk in chunks:
        if chunk != pdf_path and chunk.exists():
            chunk.unlink()
    return True

# ============================================================
# 批量执行全部pdf
# ============================================================
def run_all():
    pdf_list = sorted(DATA_RAW.glob("*.pdf"))
    if not pdf_list:
        print("📁 data/raw 文件夹内没有找到 PDF 文件，请将待清洗的 PDF 放入该目录后重试。")
        return

    print(f"🔍 共发现 {len(pdf_list)} 个 PDF 文件，开始批量清洗...\n")
    success, fail = 0, 0
    for idx, pdf in enumerate(pdf_list, 1):
        print(f"\n[{idx}/{len(pdf_list)}]")
        try:
            ok = process_original_pdf(pdf)
            if ok:
                success += 1
            else:
                fail += 1
        except Exception as e:
            print(f"❌ 处理 {pdf.name} 时发生异常：{e}")
            fail += 1

    print(f"\n{'=' * 60}")
    print(f"🏁 批量清洗完成：成功 {success} 个，失败/跳过 {fail} 个")
    print(f"📁 输出目录：{DATA_PROCESSED}")

# 程序入口
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MinerU PDF清洗工具，支持批量/单文件指定处理")
    parser.add_argument("--file", type=str, help="只处理data/raw下指定PDF文件名，例：--file 中医体质.pdf；不传则批量全部")
    args = parser.parse_args()

    if args.file:
        target_pdf = DATA_RAW / args.file
        if not target_pdf.exists():
            print(f"❌ 指定文件不存在：{target_pdf}")
        else:
            print(f"🔹 单独处理文件：{target_pdf.name}")
            process_original_pdf(target_pdf)
    else:
        # 无参数，执行全部批量
        run_all()