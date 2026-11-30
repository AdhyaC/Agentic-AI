
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# Load environment variables from .env
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


# MCP server configuration
server_params = StdioServerParameters(
    command=sys.executable,
    args=["mcp_server.py"],
    cwd=str(BASE_DIR),
)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Query a research document via MCP."
    )

    parser.add_argument(
        "--question",
        default=os.getenv(
            "USER_QUESTION",
            "What is Artificial Intelligence?"
        ),
        help="Question to ask the model."
    )

    parser.add_argument(
        "--model",
        default=os.getenv(
            "GROQ_MODEL",
            "openai/gpt-oss-120b"
        ),
        help="Groq model to use."
    )

    return parser.parse_args()


def get_groq_client():
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not set. "
            "Check your .env file."
        )

    return Groq(api_key=api_key)


async def main():

    args = parse_args()

    groq_client = get_groq_client()

    model = args.model
    user_question = args.question

    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:

            await session.initialize()

            tools_result = await session.list_tools()

            print("MCP connection successful!")

            available_tools = [
                tool.name for tool in tools_result.tools
            ]

            print("Available tools:", available_tools)

            if "search_document" not in available_tools:
                raise RuntimeError(
                    "search_document tool was not found "
                    "in the MCP server."
                )

            search_tool = next(
                tool for tool in tools_result.tools
                if tool.name == "search_document"
            )

            print("\nUser:", user_question)

            # Prepare the conversation
            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are a research document assistant. "
                        "Use the search_document tool to retrieve "
                        "information from the research document. "
                        "Answer using the retrieved information. "
                        "Do not invent information."
                    )
                },
                {
                    "role": "user",
                    "content": user_question
                }
            ]

            # Convert MCP tool definition into Groq tool format
            tools = [
                {
                    "type": "function",
                    "function": {
                        "name": search_tool.name,
                        "description": (
                            search_tool.description
                            or "Search the research document."
                        ),
                        "parameters": search_tool.inputSchema,
                    },
                }
            ]

            # Ask Groq to call the MCP search tool
            response = groq_client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tools,
                tool_choice={
                    "type": "function",
                    "function": {
                        "name": "search_document"
                    }
                },
            )

            message = response.choices[0].message

            if not message.tool_calls:
                raise RuntimeError(
                    "Groq did not return an MCP tool call."
                )

            messages.append(
                message.model_dump(exclude_none=True)
            )

            # Execute the MCP tool call
            for tool_call in message.tool_calls:

                tool_name = tool_call.function.name

                arguments = json.loads(
                    tool_call.function.arguments
                )

                print("\nLLM decided to use:", tool_name)
                print("Arguments:", arguments)

                result = await session.call_tool(
                    tool_name,
                    arguments=arguments
                )

                if result.isError:
                    raise RuntimeError(
                        f"MCP tool failed: {result.content}"
                    )

                tool_output = "\n".join(
                    item.text
                    for item in result.content
                    if hasattr(item, "text")
                )

                print("\nMCP Tool Result:")
                print(tool_output)

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_output,
                })

            # Generate the final answer using retrieved information
            final_response = groq_client.chat.completions.create(
                model=model,
                messages=messages,
            )

            print("\nFinal LLM Answer:")
            print(final_response.choices[0].message.content)


if __name__ == "__main__":
    asyncio.run(main())
