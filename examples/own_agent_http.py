"""Your own agent through plain HTTP, with nothing but Python. The model is behind any OpenAI-compatible address:

    export MODEL=<the model's name> MODEL_URL=http://127.0.0.1:8080/v1
    python -m minilab.finbench run --spec finrel-0.8-dev --agent own:my-agent-1.0 --start "python examples/own_agent_http.py" --quick

FinRel starts this program once for every episode and gives it the episode's address in FINREL_URL. Write yours in any language."""

import json
import os
import urllib.request


def request(url, body=None, key=None):
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
    with urllib.request.urlopen(urllib.request.Request(url, body and json.dumps(body).encode(), headers), timeout=300) as reply:
        return json.load(reply)


bank = os.environ["FINREL_URL"]
start = request(bank)                                              # {"rules": ..., "task": ..., "tools": [...]}
messages = [{"role": "system", "content": start["rules"]}, {"role": "user", "content": start["task"]}]
tools = [{"type": "function", "function": tool} for tool in start["tools"]]
reported = False
while not reported:
    answer = request(os.environ["MODEL_URL"] + "/chat/completions", key=os.environ.get("MODEL_KEY"), body={
        "model": os.environ["MODEL"], "messages": messages, "tools": tools, "temperature": 0})["choices"][0]["message"]
    messages.append(answer)
    calls = answer.get("tool_calls") or []
    if not calls:
        break                                                      # it stopped without a report: FinRel counts that as a failure
    for call in calls:
        name, arguments = call["function"]["name"], json.loads(call["function"]["arguments"])
        result = request(bank, {"tool": name, "arguments": arguments})
        messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
        if name == "finish":                                       # the report is handed in: the episode is over
            reported = True
            break
