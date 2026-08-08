
echo "Starting Caspian-Monitoring-System"

cd "$(dirname "$0")"

lsof -ti:5000 | xargs kill -9 2>/dev/null

pip3 install -r requirements.txt -q

python3 emulator.py