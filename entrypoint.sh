#!/bin/bash
# entrypoint.sh

# 1. Decode Google Token (if the variable exists)
if [ -n "$GOOGLE_TOKEN_BASE64" ]; then
    echo "Decoding Google Token..."
    mkdir -p data
    echo "$GOOGLE_TOKEN_BASE64" | base64 -d > data/token.json
else
    echo "WARNING: GOOGLE_TOKEN_BASE64 is not set."
fi

# 2. Run the Assistant
echo "Starting Jarvis..."
python main.py --schedule
