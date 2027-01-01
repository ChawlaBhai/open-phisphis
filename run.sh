#!/bin/bash
# Checks the Python environment, starts Ollama if it is installed, and runs the menu bar app.

cd "$(dirname "$0")" || exit 1

if [ ! -x ".venv/bin/python" ]; then
    echo "No Python environment found in $(pwd)/.venv"
    echo ""
    echo "Set it up once with these two commands:"
    echo ""
    echo "    python3.11 -m venv .venv"
    echo "    .venv/bin/python -m pip install -r requirements.txt"
    echo ""
    echo "No python3.11? Get it with 'brew install python@3.11' or from https://www.python.org/downloads/macos/"
    exit 1
fi

if ! pgrep -xi "ollama" > /dev/null; then
    if [ -d "/Applications/Ollama.app" ]; then
        echo "Starting Ollama..."
        open -a Ollama
        sleep 3
    else
        echo "Ollama is not running. phisphis will paste the raw transcript until it is."
        echo "Get it from https://ollama.com, or run 'ollama serve' if you installed it with Homebrew."
    fi
fi

echo "Starting phisphis. Look for its icon in the menu bar."
exec .venv/bin/python phisphis.py
