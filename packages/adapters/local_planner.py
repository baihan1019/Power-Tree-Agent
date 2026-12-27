"""Local Ollama adapter. Fixed loopback endpoint, no proxy, redirects or tools."""

import json
from http.client import HTTPConnection

from packages.planner.proposals import extract
from packages.planner.tree import DEFAULT, parse

MODEL = "qwen3:8b"
PROMPT = """从用户给出的电源需求中提取五个数字字段和适用的供电架构。输出纯 JSON。
fields.minV、maxV 为最低和最高输入电压，directMA 是 5V 的直接负载毫安数，ldoMA 是 3.3V 负载毫安数，boostMA 是 12V 负载毫安数。
数字用无单位十进制字符串，不要多余零。architectures 是架构列表。parallel 表示从 5V 分别降到 3.3V 和升到 12V，cascade 表示从 3.3V 升到 12V。优先避免额外级联。禁止计算元件参数、添加其他字段或执行命令。"""
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["fields", "architectures"],
    "properties": {
        "fields": {
            "type": "object",
            "properties": {k: {"type": "string"} for k in DEFAULT},
            "required": list(DEFAULT),
            "additionalProperties": False,
        },
        "architectures": {
            "type": "array",
            "minItems": 1,
            "maxItems": 2,
            "items": {"type": "string", "enum": ["parallel", "cascade"]},
        },
    },
}


def request(path, payload=None):
    conn = HTTPConnection("127.0.0.1", 11434, timeout=300)
    try:
        conn.request(
            "GET" if payload is None else "POST",
            path,
            body=None if payload is None else json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("LOCAL_MODEL_UNAVAILABLE")
        body = response.read(262145)
        if len(body) > 262144:
            raise ValueError("RESPONSE_SIZE")
        return json.loads(body)
    finally:
        conn.close()


def propose(source):
    parse(source)
    versions = [m["digest"] for m in request("/api/tags")["models"] if m["name"] == MODEL]
    if len(versions) != 1:
        raise ValueError("MODEL_NOT_INSTALLED")

    def generate(text):
        answer = request(
            "/api/chat",
            {
                "model": MODEL,
                "stream": False,
                "keep_alive": "2m",
                "think": False,
                "format": SCHEMA,
                "options": {
                    "temperature": 0,
                    "seed": 17,
                    "num_ctx": 1024,
                    "num_predict": 160,
                    "num_gpu": 0,
                    "num_thread": 4,
                },
                "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}],
            },
        )
        if (
            answer.get("model") != MODEL
            or not answer.get("done")
            or answer.get("message", {}).get("tool_calls")
        ):
            raise ValueError("MODEL_RESPONSE")
        return answer["message"]["content"]

    return {
        "provider": "Ollama",
        "model": MODEL,
        "digest": versions[0],
        "source": source,
        "proposal": extract(source, generate),
    }
