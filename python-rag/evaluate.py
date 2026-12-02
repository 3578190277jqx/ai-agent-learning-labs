"""检索与问答评估。在 files 目录下运行:

  python evaluate.py          只评估检索(快,只调 embedding 模型)
  python evaluate.py --e2e    再让 agent 完整回答一遍并评估(慢,会调对话模型)
  python evaluate.py --sweep  对比不同切块大小和 top-k

评估集见 eval_set.json。字段说明:
  question         问题
  answerable       文档里是否真的有答案
  evidence         (answerable=true)检索到的片段里必须同时出现的关键词
  answer_keywords  (answerable=true)agent 最终回答里必须出现的关键词
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from agent import TOOLS, OllamaLLM, run_agent
from kb import KnowledgeBase, folder_fingerprint, ollama_embed
from run_kb_agent import CHAT_MODEL, EMBED_MODEL, SYSTEM

import  re


BASE = Path(__file__).parent
DOCS = BASE / "docs"
# 判断"如实说不知道"的粗略关键词,只是启发式,结果要人工抽查
REFUSE_WORDS = ("无法", "没有", "不知道", "未提及", "没提到", "不清楚", "找不到", "不确定")


def embed_fn(texts: list[str]) -> list[list[float]]:
    return ollama_embed(texts, EMBED_MODEL)


def build_kb(size: int, overlap: int) -> KnowledgeBase:
    """按切块参数建库;每组参数各有一份缓存,避免重复向量化。"""
    cache = BASE / f"kb_cache_{size}_{overlap}_{folder_fingerprint(str(DOCS))}.json"
    kb = KnowledgeBase(embed_fn)
    if cache.exists():
        kb.load(str(cache))
    if not kb.items:
        kb.add_folder(str(DOCS), size=size, overlap=overlap)
        kb.save(str(cache))
    return kb


def load_eval() -> list[dict]:
    items: list[dict] = []
    for name in ("eval_set.json", "eval_set_extra.json"):
        p = BASE / name
        if p.exists():
            items += json.loads(p.read_text(encoding="utf-8"))
    return items


def eval_retrieval(kb: KnowledgeBase, items: list[dict], k: int, verbose: bool = True) -> dict:
    """直接用原问题检索,看 top-k 里有没有包含证据关键词的片段。"""
    hits, n_ans = 0, 0
    ans_top: list[float] = []  # 有答案的问题,最高相似度
    un_top: list[float] = []  # 没答案的问题,最高相似度
    for it in items:
        ranked = kb.search(it["question"], len(kb.items))  # 全库排名,用于诊断
        res = ranked[:k]
        top = res[0][0] if res else 0.0
        if it["answerable"]:
            n_ans += 1

            def has(r: dict) -> bool:
                return all(kw in r["text"] for kw in it["evidence"])

            ok = any(has(r) for _, r in res)
            hits += ok
            ans_top.append(top)
            if verbose and not ok:
                print(f"  [未命中] {it['question']}  (最高相似度 {top:.2f})")
                rank = next((i + 1 for i, (_, r) in enumerate(ranked) if has(r)), None)
                if rank is None:
                    print("    诊断: 全库没有任何片段同时包含证据词 -> evidence 可能写得过严,或答案被切块切开了")
                else:
                    s, r = ranked[rank - 1]
                    head = ranked[0][1]["text"].split("\n")[0][:90]
                    print(f"    诊断: 证据片段排第 {rank} 名(相似度 {s:.2f},来自 {r['source']});第 1 名开头: {head}...")
        else:
            un_top.append(top)
    return {
        "hit_rate": hits / n_ans if n_ans else 0.0,
        "hits": hits,
        "n_ans": n_ans,
        "ans_top": ans_top,
        "un_top": un_top,
    }


def threshold_hint(ans_top: list[float], un_top: list[float]) -> None:
    if not ans_top or not un_top:
        return
    lo, hi = min(ans_top), max(un_top)
    print(f"有答案问题的最低 top1 相似度: {lo:.2f};无答案问题的最高 top1 相似度: {hi:.2f}")
    if hi < lo:
        print(f"-> 阈值可以设在 {hi:.2f} 到 {lo:.2f} 之间(如 min_score={(hi + lo) / 2:.2f}),能干净分开两类问题。")
    else:
        print("-> 两类问题的相似度有重叠,单靠阈值分不开,可以考虑重排序或混合检索。")


def make_tools(kb: KnowledgeBase, k: int, min_score: float) -> dict:
    tools = dict(TOOLS)
    tools["search_kb"] = {
        "fn": lambda query: kb.search_text(query, k=k, min_score=min_score),
        "schema": {
            "name": "search_kb",
            "description": "在本地知识库中检索与问题相关的文档片段",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "检索关键词或问题"}},
                "required": ["query"],
            },
        },
    }
    return tools


def has_kw(ans: str, kw) -> bool:
    """kw 可以是一个字符串,也可以是"同义写法列表"(出现任意一个即可)。"""
    return any(k in ans for k in kw) if isinstance(kw, list) else kw in ans

def eval_e2e(kb: KnowledgeBase, items: list[dict], k: int, min_score: float) -> None:
    """让 agent 完整回答,并按关键词/拒答词粗略判分。"""
    tools = make_tools(kb, k, min_score)
    llm = OllamaLLM(CHAT_MODEL)
    correct = 0
    for it in items:
        ans = run_agent(llm, it["question"], tools=tools, system=SYSTEM, verbose=False)
        if it["answerable"]:
            ok = all(has_kw(ans, kw) for kw in it["answer_keywords"])
        else:
            ok = any(w in ans for w in REFUSE_WORDS)
        correct += ok
        print(f"[{'✓' if ok else '✗'}] {it['question']}\n    -> {ans[:120].strip()}")
        if it["answerable"] and ok and any(w in ans[:80] for w in REFUSE_WORDS):
            print("    ⚠ 判为正确,但回答开头像在拒答,请人工确认")
        if not ok:
            if it["answerable"]:
                missing = [kw for kw in it["answer_keywords"] if not has_kw(ans, kw)]
                print(f"    缺少关键词: {missing}")
            print(f"    完整回答: {ans}")
    print(f"端到端正确率: {correct}/{len(items)}")


def sweep(items: list[dict]) -> None:
    print("切块大小 \\ top-k 的检索命中率(只统计有答案的问题)")
    ks = (1, 3, 5)
    print("size  " + "  ".join(f"k={k}" for k in ks))
    for size in (300, 500, 800):
        kb = build_kb(size, size // 5)
        cells = []
        for k in ks:
            r = eval_retrieval(kb, items, k, verbose=False)
            cells.append(f"{r['hit_rate']:.0%}".rjust(3))
        print(f"{size:<5} " + "  ".join(f"{c} " for c in cells) + f"  ({len(kb.items)} 片段)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--e2e", action="store_true", help="同时评估 agent 完整回答")
    ap.add_argument("--sweep", action="store_true", help="对比不同切块大小和 top-k")
    ap.add_argument("--size", type=int, default=500, help="切块大小(字符数)")
    ap.add_argument("--k", type=int, default=3, help="检索返回的片段数")
    ap.add_argument("--min-score", type=float, default=0.0, help="相似度阈值,仅 --e2e 使用")
    args = ap.parse_args()

    items = load_eval()
    if args.sweep:
        sweep(items)
        return

    kb = build_kb(args.size, args.size // 5)
    print(f"知识库 {len(kb.items)} 个片段 | 切块 {args.size} | top-k {args.k}")
    r = eval_retrieval(kb, items, args.k)
    print(f"检索命中率: {r['hits']}/{r['n_ans']} = {r['hit_rate']:.0%}")
    threshold_hint(r["ans_top"], r["un_top"])
    if args.e2e:
        print()
        eval_e2e(kb, items, args.k, args.min_score)


if __name__ == "__main__":
    main()
