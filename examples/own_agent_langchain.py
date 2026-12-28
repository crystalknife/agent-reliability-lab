"""Your own agent, made with LangChain, tested by FinRel through MCP. Any server with an OpenAI-compatible address will do:

    pip install langchain langchain-openai langchain-mcp-adapters
    export MODEL=<the model's name> MODEL_URL=http://127.0.0.1:8080/v1
    python -m minilab.finbench run --spec finrel-0.8-dev --agent own:my-agent-1.0 --start "python examples/own_agent_langchain.py" --quick

FinRel starts this program once for every episode and gives it the episode's address in FINREL_MCP_URL."""

import asyncio
import os

from langchain.agents import create_agent
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.server_info import load_mcp_server_info
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_openai import ChatOpenAI


async def main() -> None:
    # The Responses API gives the model its own reasoning back after each call. ChatOpenAI's other form drops it, and a model that
    # reasons between its calls (gpt-oss, Qwen) then loses the thread. If your server does not have /responses, leave it out.
    model = ChatOpenAI(model=os.environ["MODEL"], base_url=os.environ["MODEL_URL"],
                       api_key=os.environ.get("MODEL_KEY", "none"), temperature=0, use_responses_api=True)
    bank = MultiServerMCPClient({"bank": {"transport": "http", "url": os.environ["FINREL_MCP_URL"]}})
    async with bank.session("bank", auto_initialize=False) as session:
        info = await load_mcp_server_info(session)          # the bank's rules and the task
        tools = await load_mcp_tools(session)               # the bank's tools; `finish` hands in the report
        agent = create_agent(model, tools, system_prompt=info.instructions)
        await agent.ainvoke({"messages": [{"role": "user", "content": "Do your task."}]})


asyncio.run(main())
