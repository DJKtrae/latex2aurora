#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

INSTALL_TARGET=".[mcp]"
INSTALL_SKILL=0
REGISTER_CLAUDE_MCP=0

for arg in "$@"; do
    case "$arg" in
        --no-mcp)
            INSTALL_TARGET="."
            ;;
        --install-skill)
            INSTALL_SKILL=1
            ;;
        --register-claude-mcp)
            REGISTER_CLAUDE_MCP=1
            ;;
        -h|--help)
            echo "Usage: bash scripts/install-local.sh [--no-mcp] [--install-skill] [--register-claude-mcp]"
            exit 0
            ;;
        *)
            echo "Unknown argument: $arg" >&2
            exit 2
            ;;
    esac
done

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    echo "Error: python3 not found in PATH." >&2
    exit 1
fi

"$PYTHON_BIN" -c '
import sys
if sys.version_info < (3, 11):
    raise SystemExit(f"Python >= 3.11 required, found {sys.version.split()[0]}")
'

echo "== Installing latex2aurora (${INSTALL_TARGET}) from ${REPO_DIR} =="
"$PYTHON_BIN" -m pip install -e "${REPO_DIR}${INSTALL_TARGET#.}"

if [ "$INSTALL_SKILL" -eq 1 ]; then
    echo
    echo "== Installing AI Skill into ~/.agents/skills and ~/.claude/skills =="
    mkdir -p "$HOME/.agents/skills" "$HOME/.claude/skills"
    ln -sfn "${REPO_DIR}/skills/latex2aurora" "$HOME/.agents/skills/latex2aurora"
    ln -sfn "${REPO_DIR}/skills/latex2aurora" "$HOME/.claude/skills/latex2aurora"
    echo "Linked skill to $HOME/.agents/skills/latex2aurora and $HOME/.claude/skills/latex2aurora"
fi

if [ "$REGISTER_CLAUDE_MCP" -eq 1 ]; then
    echo
    echo "== Registering latex2aurora-mcp in Claude Code =="
    if command -v claude >/dev/null 2>&1; then
        claude mcp add latex2aurora -- latex2aurora-mcp || true
    else
        echo "Note: 'claude' CLI not found in PATH; register latex2aurora-mcp in your client config manually."
    fi
fi

if [ "$INSTALL_SKILL" -eq 0 ] || [ "$REGISTER_CLAUDE_MCP" -eq 0 ]; then
    echo
    echo "== MCP setup (Claude Code / .mcp.json) =="
    echo "Claude Code CLI:"
    echo "  claude mcp add latex2aurora -- latex2aurora-mcp"
    echo
    echo "Or .mcp.json:"
    cat <<'EOF'
{
  "mcpServers": {
    "latex2aurora": {
      "command": "latex2aurora-mcp"
    }
  }
}
EOF

    if [ "$INSTALL_SKILL" -eq 0 ]; then
        echo
        echo "== Optional: install accompanying AI Skill =="
        echo "  mkdir -p ~/.agents/skills && ln -sfn \"${REPO_DIR}/skills/latex2aurora\" ~/.agents/skills/latex2aurora"
        echo "  mkdir -p ~/.claude/skills && ln -sfn \"${REPO_DIR}/skills/latex2aurora\" ~/.claude/skills/latex2aurora"
    fi
fi

echo
echo "== Running latex2aurora --doctor =="
if command -v latex2aurora >/dev/null 2>&1; then
    latex2aurora --doctor || true
else
    "$PYTHON_BIN" -m latex2aurora --doctor || true
fi
