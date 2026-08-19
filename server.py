'''
Entry point. Creates the MCP server instance, registers tools/resources/
prompts, and runs it over stdio.
'''
from mcp.server.mcpserver import MCPServer

import tools

mcp = MCPServer("dl-python-expert", version="0.1.0")
tools.register(mcp)

if __name__ == "__main__":
    mcp.run()
