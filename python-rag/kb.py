"""迷你知识库:切块 -> Ollama embedding -> 余弦相似度检索。只依赖标准库。"""
from __future__ import annotations

import  re
import hashlib
import json
import math
import urllib.request
from pathlib import Path
from typing import Callable

OLLAMA_URL = "http://localhost:11434"


def ollama_embed(texts: list[str], model: str, base_url: str = OLLAMA_URL) -> list[list[float]]:
    """调用 Ollama 的 /api/embed,一次可传多段文本。"""
    payload = json.dumps({"model": model, "input": texts}).encode()
    req = urllib.request.Request(
        f"{base_url}/api/embed", data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["embeddings"]


def chunk_text(text: str, size: int = 500, overlap: int = 100) -> list[str]:
    """按字符数切块,相邻块有重叠,避免一句话被切断后丢失上下文。"""
    chunks, start, step = [], 0, size - overlap
    while start < len(text):
        piece = text[start : start + size].strip()
        if piece:
            chunks.append(piece)
        start += step
    return chunks

def chunk_markdown(text: str, source: str, size: int = 600) -> list[str]:
    """按 Markdown 标题切块,每块开头带上标题路径;过长的小节再按段落拆。"""
    chunks: list[str] = []
    path: list[tuple[int, str]] = []  # (标题级别, 标题文字)
    body: list[str] = []

    def flush() -> None:
        content = "\n".join(body).strip()
        body.clear()
        if not content:
            return
        header = " > ".join([source] + [t for _, t in path])
        buf = ""
        for para in re.split(r"\n\s*\n", content):
            if buf and len(buf) + len(para) > size:
                chunks.append(f"[{header}]\n{buf}")
                buf = para
            else:
                buf = f"{buf}\n\n{para}" if buf else para
        if buf:
            chunks.append(f"[{header}]\n{buf}")

    in_code = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
        m = None if in_code else re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            flush()
            level = len(m.group(1))
            while path and path[-1][0] >= level:
                path.pop()
            path.append((level, m.group(2).strip()))
        else:
            body.append(line)
    flush()
    return chunks

def folder_fingerprint(folder: str) -> str:
    """文件夹内 .txt/.md 的(路径, 大小, 修改时间)摘要;文档一变,指纹就变,缓存自动失效。"""
    h = hashlib.md5(b"chunker-md1")
    for p in sorted(Path(folder).rglob("*")):
        if p.suffix.lower() in {".txt", ".md"}:
            st = p.stat()
            h.update(f"{p.relative_to(folder)}|{st.st_size}|{st.st_mtime_ns}".encode())
    return h.hexdigest()[:8]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class KnowledgeBase:
    def __init__(self, embed_fn: Callable[[list[str]], list[list[float]]]):
        self.embed_fn = embed_fn
        self.items: list[dict] = []  # {"source", "text", "vec"}

    def add_folder(
        self, folder: str, batch: int = 16, size: int = 500, overlap: int = 100
    ) -> None:
        """读取文件夹下所有 .txt / .md,切块并向量化。"""
        for path in sorted(Path(folder).rglob("*")):
            if path.suffix.lower() not in {".txt", ".md"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            if path.suffix.lower() == ".md":
                chunks = chunk_markdown(text, path.stem, size)
            else:
                chunks = chunk_text(text, size, overlap)
            for i in range(0, len(chunks), batch):
                part = chunks[i : i + batch]
                for text, vec in zip(part, self.embed_fn(part)):
                    self.items.append({"source": path.name, "text": text, "vec": vec})

    def search(self, query: str, k: int = 3) -> list[tuple[float, dict]]:
        qv = self.embed_fn([query])[0]
        scored = [(cosine(qv, it["vec"]), it) for it in self.items]
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:k]

    def search_text(self, query: str, k: int = 3, min_score: float = 0.0) -> str:
        """给 agent 工具用:把检索结果格式化成一段文本。低于 min_score 的片段丢弃。"""
        hits = [h for h in self.search(query, k) if h[0] >= min_score]
        if not hits:
            return "知识库中没有找到足够相关的内容。"
        return "\n\n".join(
            f"[来源: {it['source']} | 相似度 {score:.2f}]\n{it['text']}" for score, it in hits
        )

    def save(self, path: str) -> None:
        Path(path).write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")

    def load(self, path: str) -> None:
        self.items = json.loads(Path(path).read_text(encoding="utf-8"))
