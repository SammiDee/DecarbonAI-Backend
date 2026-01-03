#!/bin/bash
set -e

echo "🚀 Starting DecarbonAI Scaffolding..."

# 1. Initialize uv project
if [ ! -f "pyproject.toml" ]; then
    echo "📦 Initializing uv project..."
    uv init
else
    echo "✅ pyproject.toml already exists."
fi

# 2. Add Dependencies
echo "📚 Adding dependencies..."
# Core
uv add fastapi uvicorn pydantic
# Graph & Logic
uv add networkx
# Note: langgraph might need specific handling if it's new/proprietary, but assuming standard registry
uv add langgraph
# GCP
uv add google-cloud-storage google-cloud-aiplatform google-cloud-documentai
# Data & Utils
uv add pandas rich python-dotenv
# Dev
uv add --dev pytest

# 3. Create Directory Structure
echo "📂 Creating directory structure..."

# Data
if [ ! -d "data" ]; then
    mkdir -p data
    echo "   Created data/"
else
    echo "   data/ exists"
fi

# Src structure
DIRS=(
    "src/api"
    "src/core"
    "src/domain"
    "src/agents"
    "src/utils"
    "scripts"
    "tests"
)

for dir in "${DIRS[@]}"; do
    if [ ! -d "$dir" ]; then
        mkdir -p "$dir"
        # Add __init__.py to src subdirectories to make them packages
        if [[ "$dir" == src* ]]; then
            touch "$dir/__init__.py"
        fi
        echo "   Created $dir (and __init__.py if applicable)"
    else
        echo "   $dir exists"
    fi
done

# Ensure src/__init__.py exists
if [ ! -f "src/__init__.py" ]; then
    touch "src/__init__.py"
    echo "   Created src/__init__.py"
fi

# Check for ARCHITECTURE.md
if [ -f "ARCHITECTURE.md" ]; then
    echo "✅ ARCHITECTURE.md preserved."
else
    echo "⚠️  ARCHITECTURE.md missing!"
fi

echo "🎉 Scaffolding complete!"
