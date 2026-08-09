#!/bin/bash

echo "╔════════════════════════════════════════╗"
echo "║   SIBERIAN KL REMOTE - Elite Panel        ║"
echo "║   Starting server...                   ║"
echo "╚════════════════════════════════════════╝"
echo ""

# Check dependencies
echo "[*] Checking dependencies..."

if ! command -v python3 &> /dev/null; then
    echo "[✗] Python3 not found!"
    exit 1
fi

if ! command -v java &> /dev/null; then
    echo "[✗] Java not found!"
    exit 1
fi

echo "[✓] Python3 found"
echo "[✓] Java found"
echo ""

# Install Python dependencies
echo "[*] Installing Python dependencies..."
pip3 install -q -r requirements.txt 2>/dev/null

# Create directories if they don't exist
mkdir -p uploads outputs apk_dropper

echo "[✓] Environment prepared"
echo ""
echo "╔════════════════════════════════════════╗"
echo "║   Server started at:                   ║"
echo "║   http://localhost:5000                ║"
echo "║                                        ║"
echo "║   Default Credentials:                 ║"
echo "║   User: admin                          ║"
echo "║   Password: admin123                   ║"
echo "╚════════════════════════════════════════╝"
echo ""

# Start server
python3 app.py
