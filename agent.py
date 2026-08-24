import os
import subprocess

from anthropic import Anthropic
from dotenv import load_dotenv
from pathlib import Path
import glob as g

load_dotenv(override=True)

client = Anthropic(
    base_url=os.getenv("ANTHROPIC_BASE_URL"),
)

MODEL = os.environ["MODEL_ID"]
WORKDIR = Path.cwd()
SYSTEM = (
    f"You are a coding agent at {WORKDIR}. "
    "You can use tools to solve tasks when needed. "
    "Only use tools when the user's request requires them. "
    "If the user's intent is unclear, ask for clarification instead of inspecting or modifying the project."
)
CLAUDE_ORANGE = "\033[1;38;2;217;119;87m"
HOOK_GRAY = "\033[90m"
PROMPT_GREEN = "\033[32m"
DIM = "\033[2m"
RESET = "\033[0m"

# Tool definitions
TOOLS = [
    {
        "name": "bash",
        "description": "Run a shell command",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string"
                },
            },
            "required": ["command"],
        }
    },
    {
        "name": "read_file",
        "description": "Read content from a file",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string"
                },
                "limit": {
                    "type": "integer"
                },
            },
            "required": ["path"],
        }
    },
    {
        "name": "write_file",
        "description": "Write content into a file",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string"
                },
                "content": {
                    "type": "string"
                }
            },
            "required": ["path", "content"],
        }
    },
    {
        "name": "edit_file",
        "description": "Replace exact text in a file once",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string"
                },
                "old_text": {
                    "type": "string"
                },
                "new_text": {
                    "type": "string"
                },
            },
            "required": ["path", "old_text", "new_text"],
        }
    },
    {
        "name": "glob",
        "description": "Find files matching a glob pattern",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string"
                },
            },
            "required": ["pattern"],
        }
    },
]

HOOKS = {
    "UserPromptSubmit": [],
    "PreToolUse": [],
    "PostToolUse": [],
    "Stop": [],
}

def register_hook(event: str, callback):
    HOOKS[event].append(callback)

def trigger_hooks(event: str, *args):
    for callback in HOOKS[event]:
        result = callback(*args)
        if result is not None:
            return result
    return None

def run_bash(command: str) -> str:
    try:
        r = subprocess.run(command, shell=True, cwd=WORKDIR,
                           capture_output=True, text=True, timeout=120)
        out = (r.stdout + r.stderr).strip()
        return out[:50000] if out else "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: Timeout (120s)"
    except (FileNotFoundError, OSError) as e:
        return f"Error: {e}"

# read_file
def run_read(path: str, limit: int | None = None):
    try:
        lines = (WORKDIR / path).resolve().read_text().splitlines()
        if limit and limit < len(lines):
            lines = lines[:limit] + [f"... ({len(lines) - limit} more lines)"]
        return "\n".join(lines)
    except Exception as e:
        return f"Error: {e}"

def run_write(path: str, content: str):
    try:
        file_path = (WORKDIR / path).resolve()
        file_path.parent.mkdir(
            parents=True, # 表示中间目录也一起创建
            exist_ok=True,
        )
        file_path.write_text(
            content,
            encoding="utf-8"
        )
        return f"Wrote {len(content)} bytes to {path}"
    except Exception as e:
        return f"Error: {e}"

def run_edit(path: str, old_text: str, new_text: str):
    try:
        file_path = (WORKDIR / path).resolve()
        text = file_path.read_text(encoding="utf-8")

        if old_text not in text:
            return f"Error: text not found in {path}"

        new_content = text.replace(
            old_text,
            new_text,
            1,
        )

        file_path.write_text(
            new_content,
            encoding="utf-8",
            )

        return f"Edited {path}"
    except Exception as e:
        return f"Error: {e}"

def run_glob(pattern: str) -> str:
    try:
        results = []
        for match in g.glob(pattern, root_dir=WORKDIR, recursive=True):
            if (WORKDIR / match).resolve().is_relative_to(WORKDIR):
                results.append(match)
        return "\n".join(results) if results else "(no matches)"
    except Exception as e:
        return f"Error: {e}"

TOOL_HANDLERS = {
    "bash": run_bash,
    "read_file": run_read,
    "write_file": run_write,
    "edit_file": run_edit,
    "glob": run_glob,
}

def context_inject_hook(query: str):
    print(f"{HOOK_GRAY}[HOOK] UserPromptSubmit: working in {WORKDIR}{RESET}")
    return None

DENY_LIST = ["rm -rf /", "sudo", "shutdown", "reboot", "mkfs", "dd if="]
DESTRUCTIVE = ["rm ", "> /etc/", "chmod 777"]

def permission_hook(block):
    """PreToolUse: s03 check_permission() logic moved here."""
    if block.name == "bash":
        for pattern in DENY_LIST:
            if pattern in block.input.get("command", ""):
                print(f"\n{CLAUDE_ORANGE}[blocked] '{pattern}'{RESET}")
                return "Permission denied by deny list. Do not retry this operation using another command or tool."
        for kw in DESTRUCTIVE:
            if kw in block.input.get("command", ""):
                print(f"\n{CLAUDE_ORANGE}[permission] Potentially destructive command{RESET}")
                print(f"{CLAUDE_ORANGE}   Tool: {block.name}({block.input}){RESET}")
                choice = input(f"{CLAUDE_ORANGE}   Allow? [y/N] {RESET}").strip().lower()
                if choice not in ("y", "yes"):
                    return "Permission denied by user. Do not retry this operation using another command or tool."
    if block.name in ("read_file", "write_file", "edit_file"):
        path = block.input.get("path", "")
        if not (WORKDIR / path).resolve().is_relative_to(WORKDIR):
            print(f"\n{CLAUDE_ORANGE}[permission] Access outside workspace{RESET}")
            print(f"{CLAUDE_ORANGE}   Tool: {block.name}({block.input}){RESET}")
            choice = input(f"{CLAUDE_ORANGE}   Allow? [y/N] {RESET}").strip().lower()
            if choice not in ("y", "yes"):
                return "Permission denied by user. Do not retry this operation using another command or tool."
    return None

def log_hook(block):
    """PreToolUse: log every tool call."""
    tool_input = str(block.input)
    args_preview = tool_input[:200]
    if len(tool_input) > 200:
        args_preview += "..."
    print(
        f"{HOOK_GRAY}[HOOK] {block.name}{RESET} "
        f"{DIM}{args_preview}{RESET}"
    )
    return None

def large_output_hook(block, output):
    """PostToolUse: warn on large output."""
    if len(str(output)) > 100000:
        print(f"{HOOK_GRAY}[HOOK] Large output from {block.name}: {len(str(output))} chars{RESET}")
    return None

def summary_hook(messages: list):
    tool_count = sum(1 for m in messages
                     for b in (m.get("content") if isinstance(m.get("content"), list) else [])
                     if isinstance(b, dict) and b.get("type") == "tool_result")
    print(f"{HOOK_GRAY}[HOOK] Stop: session used {tool_count} tool calls{RESET}")
    return None

register_hook("UserPromptSubmit", context_inject_hook)
register_hook("PreToolUse", permission_hook)
register_hook("PreToolUse", log_hook)
register_hook("PostToolUse", large_output_hook)
register_hook("Stop", summary_hook)

def agent_loop(messages: list[dict]) -> None:
    while True:
        response = client.messages.create(
            model=MODEL,
            system=SYSTEM,
            messages=messages,
            tools=TOOLS,
            max_tokens=8000,
        )

        messages.append({"role": "assistant", "content": response.content})

        tool_calls = [
            block for block in response.content if block.type == "tool_use"
        ]

        if not tool_calls:
            force = trigger_hooks("Stop", messages)

            if force:
                messages.append({
                    "role": "user",
                    "content": force,
                })
                continue

            return

        # 存放 tool_results
        results = []
        for block in tool_calls:
            tool_input = str(block.input)
            tool_input_preview = tool_input[:200]
            if len(tool_input) > 200:
                tool_input_preview += "..."
            print(
                f"{CLAUDE_ORANGE}> {block.name}{RESET} "
                f"{DIM}{tool_input_preview}{RESET}"
            )

            # 执行 hook
            blocked = trigger_hooks("PreToolUse", block)
            if blocked:
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": str(blocked),
                })
                continue
            handler = TOOL_HANDLERS.get(block.name)
            if handler is None:
                output = f"Error: Unknown tool: {block.name}"
            else:
                output = handler(**block.input)

            # 执行 hook
            trigger_hooks("PostToolUse", block, output)

            print(str(output)[:200])
            results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": output,
            })

        messages.append({"role": "user", "content": results})

if __name__ == "__main__":
    print(f"{CLAUDE_ORANGE}s04: Hooks{RESET}")
    print("Enter a question, press Enter to send. Type q to quit.\n")

    history = []
    while True:
        try:
            query = input(f"{PROMPT_GREEN}s04 >> {RESET}")
        except (EOFError, KeyboardInterrupt):
            break
        if query.strip().lower() in ("q", "quit", "exit", ""):
            break

        # 添加 Hook
        trigger_hooks("UserPromptSubmit", query)
        history.append({"role": "user", "content": query})
        agent_loop(history)
        response_content = history[-1]["content"]

        if isinstance(response_content, list):
            for block in response_content:
                if getattr(block, "type", None) == "text":
                    print(block.text)

        print()
