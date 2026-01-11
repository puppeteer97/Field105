import requests
import time
import random
import os
import threading
import re
from datetime import datetime
from flask import Flask, jsonify

# -----------------------------------
# Configuration
# -----------------------------------
TOKEN = os.environ.get("AUTH_TOKEN", "").strip()
BOT_A_ID = '853629533855809596'

# Scan channels (2 channels from different servers)
SCAN_SERVERS = [
    {
        'name': 'Scan Server 1',
        'guild_id': os.environ.get("SCAN_GUILD_ID_1", "1452333704062959677").strip(),
        'channel_id': os.environ.get("SCAN_CHANNEL_ID_1", "1452336850415915133").strip()
    },
    {
        'name': 'Scan Server 2',
        'guild_id': os.environ.get("SCAN_GUILD_ID_2", "1455921009487122579").strip(),
        'channel_id': os.environ.get("SCAN_CHANNEL_ID_2", "1455923242534699072").strip()
    }
]

# SD Configuration (3rd separate server/channel)
SD_GUILD = os.environ.get("SD_GUILD_ID", "1416026295090938008").strip()
SD_CHANNEL = os.environ.get("SD_CHANNEL_ID", "1455994978323923145").strip()
SD_MESSAGES = ['SD', 'sd', 'Sd', 'sD']

# Delays (in seconds)
SD_MIN = 510   # 9 minutes
SD_MAX = 760   # 11 minutes
SCAN_INTERVAL = 3  # Scan all channels every 3 seconds

MAX_RETRIES = 3
RETRY_DELAY = 10

# -----------------------------------
# Setup
# -----------------------------------
app = Flask(__name__)
message_counts = {'sd': 0, 'clicks': 0, 'click_fails': 0, 'scans': 0}
processed_messages = {}  # Track processed messages per channel

def get_session():
    s = requests.Session()
    s.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept-Language': 'en-US,en;q=0.9',
    })
    return s

def log(msg):
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)

# -----------------------------------
# Keep-Alive Service
# -----------------------------------
def keep_alive():
    """Internal keep-alive: pings itself every 10 minutes"""
    service_url = os.environ.get("RENDER_EXTERNAL_URL", "http://localhost:10000")
    
    # Wait for service to start
    time.sleep(60)
    
    while True:
        try:
            time.sleep(600)  # 10 minutes
            
            # Ping our own /ping endpoint
            response = requests.get(f"{service_url}/ping", timeout=10)
            
            if response.status_code == 200:
                log("💓 Keep-alive ping successful")
            else:
                log(f"⚠️ Keep-alive ping returned {response.status_code}")
                
        except Exception as e:
            log(f"⚠️ Keep-alive ping failed: {e}")

# -----------------------------------
# Send Message
# -----------------------------------
def send_message(channel_id, msg):
    url = f"https://discord.com/api/v9/channels/{channel_id}/messages"
    session = get_session()
    headers = {
        "Authorization": TOKEN,
        "Content-Type": "application/json"
    }
    data = {"content": msg}

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = session.post(url, headers=headers, json=data, timeout=15)
            
            if r.status_code in [200, 201, 204]:
                log(f"✅ Sent '{msg}'")
                try:
                    return r.json()
                except:
                    return {"id": "unknown"}
            elif r.status_code == 429:
                retry_after = 300
                try:
                    retry_after = int(r.headers.get('Retry-After', 300))
                except:
                    pass
                log(f"⚠ Rate limited. Waiting {retry_after}s...")
                time.sleep(retry_after)
                return None
            else:
                log(f"⚠ Status {r.status_code}")
                
        except Exception as e:
            log(f"❌ Send error: {str(e)[:100]}")

        if attempt < MAX_RETRIES:
            wait = RETRY_DELAY * (2 ** (attempt - 1))
            time.sleep(wait)

    return None

# -----------------------------------
# Get Messages
# -----------------------------------
def get_messages(channel_id):
    url = f"https://discord.com/api/v9/channels/{channel_id}/messages?limit=10"
    session = get_session()
    headers = {"Authorization": TOKEN}
    
    try:
        r = session.get(url, headers=headers, timeout=15)
        if r.status_code == 200:
            return r.json()
    except:
        pass
    return []

# -----------------------------------
# Extract G-values from message content
# -----------------------------------
def extract_g_values(content):
    g_values = []
    lines = content.split('\n')
    
    for line in lines:
        # Simple string parsing
        if '.' in line and 'G' in line:
            # Extract line number
            dot_index = line.find('.')
            if dot_index > 0:
                before_dot = line[dot_index - 1:dot_index]
                try:
                    line_num = int(before_dot)
                    
                    if 1 <= line_num <= 3:
                        # Extract G value - find first number after 'G'
                        g_index = line.find('G')
                        after_g = line[g_index + 1:]
                        num_match = re.search(r'(\d+)', after_g)
                        
                        if num_match:
                            g_value = int(num_match.group(1))
                            g_values.append({'line_num': line_num, 'g_value': g_value})
                except:
                    pass
    
    return g_values

# -----------------------------------
# Click Button
# -----------------------------------
def click_button(message_id, server, custom_id, button_num, g_value):
    url = "https://discord.com/api/v9/interactions"
    session = get_session()
    
    headers = {
        "Authorization": TOKEN,
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    payload = {
        "type": 3,
        "guild_id": server['guild_id'],
        "channel_id": server['channel_id'],
        "message_id": message_id,
        "application_id": BOT_A_ID,
        "session_id": "1234567890abcdef",
        "data": {
            "component_type": 2,
            "custom_id": custom_id
        }
    }
    
    log(f"🔘 [{server['name']}] Clicking button {button_num} (G={g_value})")
    
    try:
        delay = random.uniform(1.5, 3.5)
        time.sleep(delay)
        
        r = session.post(url, headers=headers, json=payload, timeout=15)
        
        if r.status_code in [200, 204]:
            log(f"✅ [{server['name']}] Button clicked successfully!")
            return True
        else:
            log(f"❌ [{server['name']}] Click failed: {r.status_code}")
            
    except Exception as e:
        log(f"❌ [{server['name']}] Click error: {e}")
    
    return False

# -----------------------------------
# Scan Channel for Drops
# -----------------------------------
def scan_channel(server, server_index):
    try:
        channel_id = server['channel_id']
        
        # Initialize processed messages set for this channel
        if channel_id not in processed_messages:
            processed_messages[channel_id] = set()
        
        messages = get_messages(channel_id)
        
        for msg in messages:
            msg_id = msg.get('id')
            author_id = msg.get('author', {}).get('id')
            content = msg.get('content', '')
            
            # Skip if not from the bot
            if author_id != BOT_A_ID:
                continue
            
            # Skip if not a drop message
            if 'dropping' not in content.lower():
                continue
            
            # Skip if already processed
            if msg_id in processed_messages[channel_id]:
                continue
            
            # Mark as processed
            processed_messages[channel_id].add(msg_id)
            
            components = msg.get('components', [])
            if not components:
                continue
            
            # Extract G-values
            g_values = extract_g_values(content)
            
            if not g_values:
                continue
            
            # Display all G-values
            g_str = ' '.join([f"{gv['line_num']}:{gv['g_value']}" for gv in g_values])
            log(f"🎴 S{server_index} | {g_str}")
            
            # Filter for G-values less than 100
            low_g_values = [gv for gv in g_values if gv['g_value'] < 100]
            
            if not low_g_values:
                continue
            
            # Find the lowest G-value
            target = min(low_g_values, key=lambda x: x['g_value'])
            log(f"🎯 S{server_index} | CLICK {target['line_num']}:{target['g_value']}")
            
            # Get buttons
            buttons = components[0].get('components', [])
            if not buttons or len(buttons) < target['line_num']:
                continue
            
            # Button index is line_number - 1
            button_index = target['line_num'] - 1
            target_button = buttons[button_index]
            custom_id = target_button.get('custom_id', '')
            
            if not custom_id:
                continue
            
            success = click_button(
                msg_id,
                server,
                custom_id,
                target['line_num'],
                target['g_value']
            )
            
            if success:
                message_counts['clicks'] += 1
            else:
                message_counts['click_fails'] += 1
            
    except Exception as e:
        pass  # Silent error handling

# -----------------------------------
# Scanner Loop (scans 2 channels)
# -----------------------------------
def scanner_loop():
    log("🔍 Scanner starting...")
    time.sleep(5)
    
    while True:
        message_counts['scans'] += 1
        
        # Scan all servers
        for idx, server in enumerate(SCAN_SERVERS):
            scan_channel(server, idx + 1)
        
        time.sleep(SCAN_INTERVAL)

# -----------------------------------
# SD Loop (sends SD to 3rd server)
# -----------------------------------
def sd_loop():
    cycle = 0
    initial = random.randint(5, 30)
    log(f"🔵 SD starting in {initial}s")
    time.sleep(initial)
    
    while True:
        cycle += 1
        msg = random.choice(SD_MESSAGES)
        
        log(f"🔵 SD #{cycle}: '{msg}' to SD Channel")
        sent = send_message(SD_CHANNEL, msg)
        
        if sent:
            message_counts['sd'] += 1
        
        wait = random.randint(SD_MIN, SD_MAX)
        wait += random.randint(-int(wait*0.1), int(wait*0.1))
        
        log(f"🔵 Next SD in {wait}s ({wait//60}m)\n")
        time.sleep(wait)

# -----------------------------------
# Flask
# -----------------------------------
@app.route("/ping")
def ping():
    return "pong"

@app.route("/")
def status():
    return jsonify({'status': 'ok', 'stats': message_counts})

def run_server():
    port = int(os.environ.get('PORT', 10000))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)

# -----------------------------------
# Main
# -----------------------------------
if __name__ == "__main__":
    log("🚀 Discord Bot Farm Starting")
    log(f"📍 SD Channel: {SD_CHANNEL}")
    log(f"🔍 Scanning: {len(SCAN_SERVERS)} channels")
    log("🎯 Target: G-values < 100\n")
    
    if not TOKEN:
        log("❌ No token!")
        exit(1)
    
    log(f"✅ Token OK ({len(TOKEN)} chars)")
    
    # Display configuration
    for idx, server in enumerate(SCAN_SERVERS):
        log(f"   Scan {idx+1}: {server['channel_id']}")
    log(f"   SD Channel: {SD_CHANNEL}\n")
    
    threading.Thread(target=run_server, daemon=True).start()
    time.sleep(2)
    
    # Start keep-alive service
    threading.Thread(target=keep_alive, daemon=True).start()
    
    # Start SD loop (sends to 3rd server)
    threading.Thread(target=sd_loop, daemon=True).start()
    
    # Start scanner loop (scans 2 channels)
    threading.Thread(target=scanner_loop, daemon=True).start()
    
    log("✅ Bot running with keep-alive!\n")
    
    while True:
        time.sleep(300)
        log(f"💓 SD:{message_counts['sd']} | Scans:{message_counts['scans']} | ✅:{message_counts['clicks']} | ❌:{message_counts['click_fails']}")
