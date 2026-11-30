
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Research Assistant")


@mcp.tool()
def search_document(query: str):
    with open("documents/research.txt", "r", encoding="utf-8") as file:
        content = file.read()

    if query.lower() in content.lower():
        return f"Information found for '{query}':\n\n{content}"
    else:
        return f"No information found for '{query}'."


if __name__ == "__main__":
    mcp.run()
