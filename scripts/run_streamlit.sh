#!/bin/bash
# Run Streamlit app

echo "Starting Streamlit GUI..."
echo "Make sure the API is running at http://localhost:8000"
echo ""

cd "$(dirname "$0")/.."

# Activate venv if it exists
if [ -d ".venv" ]; then
    source .venv/bin/activate
elif [ -d "venv" ]; then
    source venv/bin/activate
fi

streamlit run app/streamlit_app.py --server.port 8501

