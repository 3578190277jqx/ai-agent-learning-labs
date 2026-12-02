"""把迷你知识库接进 agent。先改下面几项配置,再运行:python run_kb_agent.py"""
from pathlib import Path

from agent import TOOLS, OllamaLLM, compact, run_agent
from kb import KnowledgeBase, folder_fingerprint, ollama_embed
from memory import LongTermMemory

CHAT_MODEL = "qwen3.5:9b"      # 改成 `ollama list` 里支持工具调用的对话模型
EMBED_MODEL = "bge-m3:latest"    # 改成你已有的 embedding 模型
DOCS_DIR = "docs"         # 放 .txt / .md 文件的文件夹
CACHE = "kb_cache.json"   # 向量缓存;改了文档就删掉它重新生成

SYSTEM = (
    "你是一个助手。遇到可能和知识库有关的问题,先调用 search_kb 检索,再根据检索结果回答。\n"
    "要求:\n"
    "1. 检索返回多个片段时,逐个对照问题,选最贴合的,不要只看排在最前面的片段。\n"
    "2. 如果片段明显不匹配,换一种说法(比如换成概念名、关键词)再检索一次,最多检索 3 次。\n"
    "3. 检索结果里没有答案就如实说不知道,不要编造。"
)
MEMORY_RULES = (
    "你还有长期记忆工具,它保存的是用户在【本次对话之外】说过的个人信息。\n"
    "- 本次对话里已经出现过的内容,直接看上文,不要用 recall。\n"
    "- 只有当问题涉及用户的个人情况、偏好、长期目标,而上文里没有时,才调用 recall。\n"
    "- 只有当用户明确表达稳定的偏好、身份、长期目标,或要求你记住某件事时,才调用 remember。"
    "不要记录密码、证件号、银行卡等敏感信息,也不要记录一次性的临时信息。\n"
    "对话摘要只是概括,会丢细节。用户追问知识库里的细节时,不要只凭摘要回答,"
    "要重新调用 search_kb 核对;回答里凡是知识库没有的内容,要明确说明“这是我的补充,不在知识库中”。"
)
def main() -> None:
    base = Path(__file__).parent
    embed = lambda texts: ollama_embed(texts, EMBED_MODEL)

    # --- 知识库(缓存名带文档指纹,文档变了自动重建)---
    kb = KnowledgeBase(embed)
    cache = base / f"kb_cache_run_{folder_fingerprint(str(base / DOCS_DIR))}.json"
    if cache.exists():
        kb.load(str(cache))
    if not kb.items:
        kb.add_folder(str(base / DOCS_DIR))
        kb.save(str(cache))
    print(f"知识库共 {len(kb.items)} 个片段")

    # --- 长期记忆 ---
    mem = LongTermMemory(base / "memory.json", embed)
    print(f"长期记忆共 {len(mem.items)} 条")

    tools = dict(TOOLS)
    tools["search_kb"] = {
        "fn": lambda query: kb.search_text(query, k=5),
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
    tools["remember"] = {
        "fn": lambda fact: mem.remember(fact),
        "schema": {
            "name": "remember",
            "description": "把关于用户的稳定事实(偏好、身份、长期目标)存入长期记忆",
            "parameters": {
                "type": "object",
                "properties": {"fact": {"type": "string", "description": "要记住的一句话"}},
                "required": ["fact"],
            },
        },
    }
    tools["recall"] = {
        "fn": lambda query: mem.recall(query),
        "schema": {
            "name": "recall",
            "description": "在长期记忆中查找与问题相关的、用户之前说过的事",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "要回忆的内容"}},
                "required": ["query"],
            },
        },
    }

    llm = OllamaLLM(CHAT_MODEL)
    system = SYSTEM + "\n" + MEMORY_RULES
    messages: list[dict] = []  # 本次会话的历史
    print("命令: /memories 查看长期记忆 | /forget 编号 删除一条 | /reset 清空本次对话 | exit 退出")

    while True:
        q = input("你: ").strip()
        if q in ("", "exit"):
            break
        if q == "/reset":
            messages.clear()
            print("已清空本次对话。")
            continue
        if q == "/memories":
            for i, it in enumerate(mem.items):
                print(f"{i}. [{it['time']}] {it['text']}")
            if not mem.items:
                print("(空)")
            continue
        if q.startswith("/forget"):
            arg = q.removeprefix("/forget").strip()
            print(mem.forget(int(arg)) if arg.isdigit() else "用法: /forget 编号")
            continue

        print("agent:", run_agent(llm, q, tools=tools, system=system, messages=messages))
        if compact(llm, messages):
            print("(对话较长,已把早期内容压缩成摘要)")
if __name__ == "__main__":
    main()
