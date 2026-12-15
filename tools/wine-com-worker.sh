#!/usr/bin/env bash
# Linux frontend to a 32-bit Windows Python with multisim-mcp 1.3.1 installed.
set -euo pipefail

export WINEPREFIX="${MSIM_WINE_PREFIX:-$HOME/.multisim143}"
export WINEDEBUG="${WINEDEBUG:--all}"
if [[ -z "${WAYLAND_DISPLAY:-}" && -z "${DISPLAY:-}" ]]; then
    export DISPLAY="${MSIM_WINE_DISPLAY:-:88}"
fi
unset MULTISIM_MCP_EWD MULTISIM_MCP_EWE
if [[ -n "${MSIM_WINE_EWD:-}" ]]; then export MULTISIM_MCP_EWD="$MSIM_WINE_EWD"; fi
if [[ -n "${MSIM_WINE_EWE:-}" ]]; then export MULTISIM_MCP_EWE="$MSIM_WINE_EWE"; fi

# The Linux PID is outside Wine's process namespace. The worker exits on EOF.
exec wine "${MSIM_WINE_PYTHON:-C:\\Python312-32\\python.exe}" \
    -m multisim_mcp.com_worker --parent-pid 0
