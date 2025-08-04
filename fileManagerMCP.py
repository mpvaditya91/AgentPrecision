#!/usr/bin/env python3
import asyncio
import json
import os
import uuid
from datetime import datetime
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

# Initialize MCP server instance with name "file-manager"
server = Server("file-manager")

def log_action(execution_id: str, tool_name: str, arguments: dict, result: str, previous_content: str = None):
    """
    Records every tool execution to log.json for audit trail and revert functionality
    - Creates log entry with execution ID, timestamp, tool name, arguments, result
    - Appends to existing log file or creates new one if doesn't exist
    - Stores previous content for revert operations
    """
    log_entry = {
        "execution_id": execution_id,
        "timestamp": datetime.now().isoformat(),
        "tool": tool_name,
        "arguments": arguments,
        "result": result,
        "previous_content": previous_content
    }
    
    log_file = "log.json"
    logs = []
    
    # Read existing logs to preserve history
    if os.path.exists(log_file):
        try:
            with open(log_file, 'r') as f:
                logs = json.load(f)
        except:
            logs = []
    
    # Add new entry and save back to file
    logs.append(log_entry)
    
    with open(log_file, 'w') as f:
        json.dump(logs, f, indent=2)

def get_logs():
    """
    Retrieves all logged operations from log.json
    - Returns empty list if file doesn't exist or is corrupted
    - Used by revert functions to find previous operations
    """
    if os.path.exists("log.json"):
        try:
            with open("log.json", 'r') as f:
                return json.load(f)
        except:
            return []
    return []

def find_log_by_id(execution_id: str):
    """
    Locates a specific operation by its unique execution ID
    - Searches through all logs to find matching execution_id
    - Returns log entry if found, None otherwise
    - Used by revert_by_id to find the operation to reverse
    """
    logs = get_logs()
    for log in logs:
        if log.get("execution_id") == execution_id:
            return log
    return None

async def handle_create_file(arguments: dict):
    """
    Creates a new file with specified content
    - Extracts filename and content from arguments
    - Writes content to file (overwrites if exists)
    - Returns success message
    """
    filename = arguments["filename"]
    content = arguments["content"]
    
    with open(filename, 'w') as f:
        f.write(content)
    
    return f"File '{filename}' created successfully"

async def handle_update_file(arguments: dict):
    """
    Updates existing file with new content, preserving old content for revert
    - Checks if file exists before updating
    - Reads current content first (for revert capability)
    - Overwrites with new content
    - Returns success message and previous content as tuple
    """
    filename = arguments["filename"]
    content = arguments["content"]
    
    if not os.path.exists(filename):
        return f"Error: File '{filename}' does not exist"
    
    # Store previous content for potential revert
    with open(filename, 'r') as f:
        previous_content = f.read()
    
    # Write new content
    with open(filename, 'w') as f:
        f.write(content)
    
    return f"File '{filename}' updated successfully", previous_content

async def handle_delete_file(arguments: dict):
    """
    Deletes a file while preserving its content for potential restoration
    - Checks if file exists before deletion
    - Reads and stores content before deleting (for revert capability)
    - Removes file from filesystem
    - Returns success message and previous content as tuple
    """
    filename = arguments["filename"]
    
    if not os.path.exists(filename):
        return f"Error: File '{filename}' does not exist"
    
    # Store content before deletion for potential revert
    with open(filename, 'r') as f:
        previous_content = f.read()
    
    os.remove(filename)
    return f"File '{filename}' deleted successfully", previous_content

async def handle_revert_by_id(arguments: dict):
    """
    Reverts any operation by its unique execution ID
    - Finds the operation in logs using execution ID
    - Determines operation type (create/update/delete)
    - Performs reverse operation:
      * create -> delete the file
      * update -> restore previous content
      * delete -> recreate file with original content
    - Returns appropriate success/error message
    """
    execution_id = arguments["execution_id"]
    log_entry = find_log_by_id(execution_id)
    
    if not log_entry:
        return f"Error: No operation found with execution ID '{execution_id}'"
    
    tool = log_entry["tool"]
    filename = log_entry["arguments"]["filename"]
    
    # Revert create operation by deleting the file
    if tool == "create_file":
        if not os.path.exists(filename):
            return f"Error: File '{filename}' does not exist to revert"
        os.remove(filename)
        return f"Reverted create operation: '{filename}' deleted (ID: {execution_id})"
    
    # Revert update operation by restoring previous content
    elif tool == "update_file":
        if not log_entry.get("previous_content"):
            return f"Error: No previous content found for '{filename}'"
        with open(filename, 'w') as f:
            f.write(log_entry["previous_content"])
        return f"Reverted update operation: '{filename}' restored (ID: {execution_id})"
    
    # Revert delete operation by recreating file with original content
    elif tool == "delete_file":
        if not log_entry.get("previous_content"):
            return f"Error: No previous content found for '{filename}'"
        with open(filename, 'w') as f:
            f.write(log_entry["previous_content"])
        return f"Reverted delete operation: '{filename}' recreated (ID: {execution_id})"
    
    else:
        return f"Error: Cannot revert operation type '{tool}'"

# Dictionary mapping tool names to their handler functions
# Enables clean switch-like behavior instead of if/elif chains
TOOL_HANDLERS = {
    "create_file": handle_create_file,
    "update_file": handle_update_file,
    "delete_file": handle_delete_file,
    "revert_by_id": handle_revert_by_id
}

@server.list_tools()
async def list_tools():
    """
    Defines all available tools and their input schemas for MCP clients
    - Returns list of Tool objects with names, descriptions, and input validation
    - MCP clients use this to understand what operations are available
    - Input schemas define required/optional parameters and their types
    """
    return [
        Tool(
            name="create_file",
            description="Create a new file with content",
            inputSchema={
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Name of the file to create"},
                    "content": {"type": "string", "description": "Content to write to the file"}
                },
                "required": ["filename", "content"]
            }
        ),
        Tool(
            name="update_file",
            description="Update an existing file with new content",
            inputSchema={
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Name of the file to update"},
                    "content": {"type": "string", "description": "New content for the file"}
                },
                "required": ["filename", "content"]
            }
        ),
        Tool(
            name="delete_file",
            description="Delete a file",
            inputSchema={
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Name of the file to delete"}
                },
                "required": ["filename"]
            }
        ),
        Tool(
            name="revert_by_id",
            description="Revert any operation by its execution ID",
            inputSchema={
                "type": "object",
                "properties": {
                    "execution_id": {"type": "string", "description": "Execution ID of the operation to revert"}
                },
                "required": ["execution_id"]
            }
        )
    ]

@server.call_tool()
async def call_tool(name: str, arguments: dict):
    """
    Main entry point for all tool executions
    - Generates unique execution ID for each operation
    - Routes tool calls to appropriate handler functions
    - Handles both single return values and tuples (result, previous_content)
    - Logs all operations with execution ID for audit trail
    - Returns response with execution ID for potential revert operations
    - Catches and logs any errors that occur during execution
    """
    execution_id = str(uuid.uuid4())
    
    try:
        # Find and execute the appropriate handler
        handler = TOOL_HANDLERS.get(name)
        if not handler:
            raise ValueError(f"Unknown tool: {name}")
        
        result = await handler(arguments)
        previous_content = None
        
        # Handle handlers that return (result, previous_content) tuple
        if isinstance(result, tuple):
            result, previous_content = result
        
        # Include execution ID in response for user reference
        response_text = f"{result}\nExecution ID: {execution_id}"
        
        # Log the operation for audit trail and revert capability
        log_action(execution_id, name, arguments, result, previous_content)
        return [TextContent(type="text", text=response_text)]
        
    except Exception as e:
        # Log errors with execution ID for debugging
        error_msg = f"Error executing {name}: {str(e)}"
        log_action(execution_id, name, arguments, error_msg)
        return [TextContent(type="text", text=f"{error_msg}\nExecution ID: {execution_id}")]

async def main():
    """
    Main server function that sets up MCP communication
    - Establishes stdio communication streams with MCP client
    - Runs the server with proper initialization options
    - Handles the async event loop for MCP protocol
    """
    async with stdio_server() as streams:
        await server.run(*streams, server.create_initialization_options())

# Entry point - starts the MCP server when script is run directly
if __name__ == "__main__":
    asyncio.run(main())
