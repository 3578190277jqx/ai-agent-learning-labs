"""长期记忆:保存用户明确要求记住的事实,跨会话用向量检索召回。"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

from kb import cosine


class LongTermMemory:
    def __init__(self, path: str | Path, embed_fn: Callable[[list[str]], list[list[float]]]):
        self.path = Path(path)
        self.embed_fn = embed_fn
        self.items: list[dict] = []
        if self.path.exists():
            self.items = json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self) -> None:
        self.path.write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")

    def remember(self, fact: str) -> str:
        fact = fact.strip()
        if not fact:
            return "内容为空,未保存。"
        vec = self.embed_fn([fact])[0]
        if any(cosine(vec, it["vec"]) > 0.95 for it in self.items):
            return "已有几乎相同的记忆,未重复保存。"
        self.items.append({"text": fact, "vec": vec, "time": time.strftime("%Y-%m-%d")})
        self._save()
        return f"已记住:{fact}"

    def recall(self, query: str, k: int = 3) -> str:
        if not self.items:
            return "长期记忆为空。"
        qv = self.embed_fn([query])[0]
        scored = sorted(
            ((cosine(qv, it["vec"]), it) for it in self.items), key=lambda x: x[0], reverse=True
        )[:k]
        return "\n".join(
            f"- {it['text']} (记于 {it['time']}, 相关度 {s:.2f})" for s, it in scored
        )

    def forget(self, index: int) -> str:
        if not 0 <= index < len(self.items):
            return "编号不存在。"
        removed = self.items.pop(index)
        self._save()
        return f"已删除:{removed['text']}"