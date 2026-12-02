"""最小 agent loop:模型接口可替换,先用 MockLLM 跑通整个流程,不需要 API key。"""
from __future__ import annotations

import ast
import json
import operator
import re
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


# ---------- 数据结构 ----------
@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


# ---------- 模型接口(预留位置) ----------
class LLM(ABC):
    @abstractmethod
    def chat(self, messages: list[dict], tools: list[dict]) -> LLMResponse:
        """输入对话历史和工具 schema,返回文本或工具调用。"""


class MockLLM(LLM):
    """假模型:用规则模拟"该调工具就调,拿到结果就回答",用来测试 loop。"""

    def chat(self, messages, tools):
        last = messages[-1]
        if last["role"] == "tool":
            return LLMResponse(text=f"计算结果是 {last['content']}")
        m = re.search(r"\d[\d\.\s\+\-\*/\(\)]*", last["content"])
        if m:
            call = ToolCall("call_1", "calculator", {"expr": m.group().strip()})
            return LLMResponse(tool_calls=[call])
        return LLMResponse(text="我没找到需要计算的内容。")


class OllamaLLM(LLM):
    """对接本地 Ollama。对话模型必须支持 tool calling。"""

    def __init__(self, model: str, base_url: str = "http://localhost:11434"):
        self.model, self.base_url = model, base_url

    def chat(self, messages, tools):
        payload = {
            "model": self.model,
            "stream": False,
            "options": {"temperature": 0, "seed": 42},  # 让评估结果可复现
            "messages": [self._to_ollama(m) for m in messages],
        }
        if tools:
            payload["tools"] = [{"type": "function", "function": s} for s in tools]
        req = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=300) as r:
            msg = json.loads(r.read())["message"]
        calls = [
            ToolCall(f"call_{i}", c["function"]["name"], c["function"]["arguments"])
            for i, c in enumerate(msg.get("tool_calls") or [])
        ]
        return LLMResponse(text=msg.get("content") or "", tool_calls=calls)

    @staticmethod
    def _to_ollama(m: dict) -> dict:
        """把内部消息格式转成 Ollama 的格式。"""
        if m["role"] == "assistant" and m.get("tool_calls"):
            return {
                "role": "assistant",
                "content": m["content"],
                "tool_calls": [
                    {"function": {"name": c.name, "arguments": c.args}} for c in m["tool_calls"]
                ],
            }
        if m["role"] == "tool":
            return {"role": "tool", "content": m["content"], "tool_name": m.get("name", "")}
        return {"role": m["role"], "content": m["content"]}


class AnthropicLLM(LLM):
    """预留:接 Claude API。"""

    def __init__(self, model: str, api_key: str):
        self.model, self.api_key = model, api_key

    def chat(self, messages, tools):
        raise NotImplementedError("实测阶段再实现")


# ---------- 工具 ----------
_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
}


def calculator(expr: str) -> str:
    """安全地计算四则运算(不用 eval)。"""

    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("不支持的表达式")

    return str(ev(ast.parse(expr, mode="eval").body))


TOOLS = {
    "calculator": {
        "fn": calculator,
        "schema": {
            "name": "calculator",
            "description": "计算数学表达式,支持 + - * / 和括号",
            "parameters": {
                "type": "object",
                "properties": {"expr": {"type": "string"}},
                "required": ["expr"],
            },
        },
    }
}


# ---------- Agent loop ----------
def run_agent(
    llm: LLM,
    question: str,
    tools: dict | None = None,
    system: str | None = None,
    messages: list[dict] | None = None,
    max_steps: int = 5,
    verbose: bool = True,
) -> str:
    tools = tools if tools is not None else TOOLS
    if messages is None:
        messages = []
    if system and not messages:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": question})
    schemas = [t["schema"] for t in tools.values()]

    for step in range(max_steps):
        resp = llm.chat(messages, schemas)
        messages.append(
            {"role": "assistant", "content": resp.text, "tool_calls": resp.tool_calls}
        )

        if not resp.tool_calls:  # 没有工具调用 = 模型给出最终答案
            return resp.text

        for call in resp.tool_calls:
            try:
                result = tools[call.name]["fn"](**call.args)
            except Exception as e:  # 工具报错也喂回给模型,让它自己决定怎么办
                result = f"工具出错: {e}"
            if verbose:
                print(f"[step {step}] {call.name}({call.args}) -> {result}")
            messages.append(
                {"role": "tool", "tool_call_id": call.id, "name": call.name, "content": result}
            )

    return "达到最大步数,已停止。"
SUMMARY_MARKER = "\n\n[此前对话摘要]\n"


def compact(llm: LLM, messages: list[dict], max_chars: int = 6000, keep_last: int = 6) -> bool:
    """历史太长时,把较早的对话压成摘要并入 system 消息,保留最近几条原文。返回是否压缩过。"""
    total = sum(len(m.get("content") or "") for m in messages)
    if total <= max_chars:
        return False
    head = 1 if messages and messages[0]["role"] == "system" else 0
    # 从倒数 keep_last 条之后找最近的"用户消息"当切点,避免把工具调用和它的结果拆开
    start = max(head + 1, len(messages) - keep_last)
    cut = next((i for i in range(start, len(messages)) if messages[i]["role"] == "user"), None)
    if cut is None:
        return False

    base = messages[0]["content"] if head else ""
    prev = ""
    if SUMMARY_MARKER in base:
        base, prev = base.split(SUMMARY_MARKER, 1)
    lines = [f"{m['role']}: {(m.get('content') or '')[:300]}" for m in messages[head:cut]]
    transcript = (f"(更早的摘要)\n{prev}\n\n" if prev else "") + "\n".join(lines)
    prompt = (
        "把下面的对话压缩成简短摘要,保留:用户的目标和偏好、已经确认的结论、尚未解决的问题。"
        "只写对话里出现过的内容,不要编造。\n\n" + transcript
    )
    summary = llm.chat([{"role": "user", "content": prompt}], []).text.strip()

    del messages[head:cut]
    if head:
        messages[0]["content"] = base + SUMMARY_MARKER + summary
    else:
        messages.insert(0, {"role": "system", "content": SUMMARY_MARKER + summary})
    return True

if __name__ == "__main__":
    print(run_agent(MockLLM(), "帮我算一下 12*(3+4)"))
