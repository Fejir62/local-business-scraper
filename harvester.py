import sqlite3
import os
import requests
from bs4 import BeautifulSoup
import time
import random
import urllib.parse
import json
import urllib3

# Suppress SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- KONFIGURATION ---
TASKS_DB = "tasks.db"
RESULTS_DB = "results.db"


def load_env(env_file=".env"):
    """Parses a simple KEY=VALUE .env file into a dict (also merges os.environ)."""
    env = dict(os.environ)
    if os.path.exists(env_file):
        with open(env_file, "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                env[key.strip()] = val.strip().strip('"')
    return env


ENV = load_env()

# Search URL template of the directory site to scrape. Configure via .env.
# Use {branche} and {city} placeholders; pagination appends "?page=N".
SEARCH_BASE_URL = ENV.get(
    "SEARCH_BASE_URL", "https://www.example-directory.com/search/{branche}/{city}"
)

# Proxy credentials are read from the environment (.env). If no user/password
# is provided, the harvester runs without a proxy.
PROXY_HOST = ENV.get("PROXY_HOST", "")
PROXY_PORT = ENV.get("PROXY_PORT", "")
PROXY_USER = ENV.get("PROXY_USER", "")
PROXY_PASS = ENV.get("PROXY_PASS", "")

if PROXY_USER and PROXY_PASS and PROXY_HOST and PROXY_PORT:
    PROXY_URL = f"http://{PROXY_USER}:{PROXY_PASS}@{PROXY_HOST}:{PROXY_PORT}"
else:
    PROXY_URL = None
    print("⚠️ Kein Proxy konfiguriert (.env) – Anfragen laufen ohne Proxy.")

HEADLESS_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
    'Accept-Language': 'de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7',
}

def get_tasks_connection():
    conn = sqlite3.connect(TASKS_DB, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn

def get_results_connection():
    conn = sqlite3.connect(RESULTS_DB, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn

def setup_results_table():
    """Erstellt oder aktualisiert die Tabelle für Ergebnisse."""
    conn = get_results_connection()
    c = conn.cursor()
    
    # 1. Tabelle erstellen falls nicht existiert
    c.execute('''CREATE TABLE IF NOT EXISTS results 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  task_id INTEGER,
                  name TEXT, 
                  address TEXT,
                  phone TEXT,
                  email TEXT,
                  website TEXT,
                  category TEXT,
                  page_number INTEGER,
                  source_url TEXT,
                  status TEXT DEFAULT 'RAW')''')
    
    # 2. Prüfen ob neue Spalten existieren (für Migration)
    c.execute("PRAGMA table_info(results)")
    columns = [info[1] for info in c.fetchall()]
    
    if 'email' not in columns:
        print("🔧 Migriere Datenbank: Füge 'email' Spalte hinzu...")
        c.execute("ALTER TABLE results ADD COLUMN email TEXT")
    
    if 'website' not in columns:
        print("🔧 Migriere Datenbank: Füge 'website' Spalte hinzu...")
        c.execute("ALTER TABLE results ADD COLUMN website TEXT")

    if 'category' not in columns:
        print("🔧 Migriere Datenbank: Füge 'category' Spalte hinzu...")
        c.execute("ALTER TABLE results ADD COLUMN category TEXT")

    if 'page_number' not in columns:
        print("🔧 Migriere Datenbank: Füge 'page_number' Spalte hinzu...")
        c.execute("ALTER TABLE results ADD COLUMN page_number INTEGER")
        
    conn.commit()
    conn.close()

import math

# ... (Imports remain the same)

def scrape_page(url, is_first_page=False):
    """Scrapes a single page and returns (list_of_results, total_hits)."""
    
    max_retries = 3
    for attempt in range(max_retries):
        if attempt > 0:
            print(f"   🔄 Retry {attempt+1}/{max_retries} für: {url}")
        else:
            print(f"   🌍 Rufe ab: {url}")
        
        try:
            proxies = {"http": PROXY_URL, "https": PROXY_URL} if PROXY_URL else None
            # Timeout slightly increased for proxy latency, verify=False to avoid SSL/Proxy handshake issues
            response = requests.get(url, headers=HEADLESS_HEADERS, proxies=proxies, timeout=25, verify=False)
            
            if response.status_code == 404:
                # Page not found -> Stop pagination immediately
                return [], 0
            
            if response.status_code != 200:
                print(f"   ⚠️ Fehler: Status Code {response.status_code}")
                time.sleep(random.uniform(1, 3))
                continue
                
            soup = BeautifulSoup(response.content, 'html.parser')
            results = []
            total_hits = 0
            
            # 1. Extract Hit Count (Only needed on first page usually, but good to have)
            if is_first_page:
                hit_span = soup.find('span', id='hit-count')
                if hit_span:
                    try:
                        raw_count = hit_span.text.strip().replace('.', '')
                        total_hits = int(raw_count)
                        print(f"   📊 Gesamtanzahl Treffer: {total_hits}")
                    except:
                        print("   ⚠️ Konnte Trefferzahl nicht parsen.")

            # 2. Parse JSON-LD
            scripts = soup.find_all('script', type='application/ld+json')
            
            for script in scripts:
                try:
                    data = json.loads(script.string)
                    if data.get('@type') == 'SearchResultsPage' and 'mainEntity' in data:
                        item_list = data['mainEntity'].get('itemListElement', [])
                        
                        for list_item in item_list:
                            item = list_item.get('item', {})
                            
                            name = item.get('name')
                            if not name: continue
                            
                            addr_obj = item.get('address', {})
                            if isinstance(addr_obj, dict):
                                address = f"{addr_obj.get('streetAddress', '')} {addr_obj.get('postalCode', '')} {addr_obj.get('addressLocality', '')}".strip()
                            else:
                                address = str(addr_obj)
                                
                            phone = item.get('telephone')
                            email = item.get('email')
                            profile_url = item.get('url')
                            
                            website = ""
                            if not website and email and "@" in email:
                                try:
                                    domain = email.split("@")[1]
                                    if domain not in ["gmx.de", "web.de", "t-online.de", "gmail.com", "yahoo.de", "hotmail.com", 
                                                      "outlook.com", "outlook.de", "live.de", "live.com", "icloud.com", "me.com", 
                                                      "aol.com", "aol.de", "freenet.de", "arcor.de", "kabelmail.de", "vodafone.de", "o2online.de","yahoo.com"]:
                                        website = f"www.{domain}"
                                except:
                                    pass

                            results.append({
                                'name': name,
                                'address': address,
                                'phone': phone,
                                'email': email,
                                'website': website,
                                'url': profile_url if profile_url else url
                            })
                except:
                    continue

            return results, total_hits

        except Exception as e:
            print(f"   ❌ Netzwerkfehler: {e}")
            time.sleep(random.uniform(1, 3))
            continue
            
    print("   ❌ Alle Versuche fehlgeschlagen. Gebe auf.")
    return [], 0

def run_harvester():
    setup_results_table()
    
    print("🚜 Harvester V2 startet (Separate DB Mode, Pagination Enabled)...")

    while True:
        try:
            # 1. Verbindung zur TASK DB
            conn_tasks = get_tasks_connection()
            c_tasks = conn_tasks.cursor()
            
            # Hole nächsten Task (Priorisiert nach 'priority' ASC, dann zufällig innerhalb der Prio)
            c_tasks.execute("SELECT id, query, city, branche FROM tasks WHERE status='TODO' ORDER BY priority ASC, RANDOM() LIMIT 1")
            task = c_tasks.fetchone()
            
            if not task:
                print("💤 Keine Aufgaben mehr. Warte 30 Sekunden...")
                conn_tasks.close()
                time.sleep(30)
                continue
                
            task_id, query, city, branche = task
            print(f"\nProcessing Task ID {task_id}: {query}")
            
            # Status update
            c_tasks.execute("UPDATE tasks SET status='PROCESSING' WHERE id=?", (task_id,))
            conn_tasks.commit()
            conn_tasks.close() # Schließen, während wir scrapen
            
            # 2. Pagination Loop
            page = 1
            has_more_pages = True
            safe_city = urllib.parse.quote(city)
            safe_branche = urllib.parse.quote(branche)
            base_url = SEARCH_BASE_URL.format(branche=safe_branche, city=safe_city)
            
            total_items_found = 0
            
            while has_more_pages:
                current_url = base_url
                if page > 1:
                    current_url = f"{base_url}?page={page}"
                
                print(f"   📄 Seite {page} wird verarbeitet...")
                results, total_hits = scrape_page(current_url, is_first_page=(page==1))
                
                if results:
                    # Speichern
                    conn_results = get_results_connection()
                    c_results = conn_results.cursor()
                    count_new = 0
                    for data in results:
                        c_results.execute('''INSERT INTO results (task_id, category, page_number, name, address, phone, email, website, source_url) 
                                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''', 
                                     (task_id, branche, page, data['name'], data['address'], data['phone'], data['email'], data['website'], data['url']))
                        count_new += 1
                    conn_results.commit()
                    conn_results.close()
                    
                    total_items_found += len(results)
                    print(f"      ✅ {len(results)} Einträge gespeichert.")
                    
                    # Pagination Logic
                    # Wenn wir auf Seite 1 sind, berechnen wir wie viele Seiten wir brauchen
                    if page == 1 and total_hits > 0:
                        total_pages = math.ceil(total_hits / 50)
                        print(f"      📚 Geplante Seiten: {total_pages}")
                        if total_pages > page:
                            page += 1
                        else:
                            has_more_pages = False
                    elif page > 1:
                        # Auf Folgeseiten: Wenn wir Ergebnisse haben, machen wir weiter
                        # Wir haben kein 'total_pages' hier gespeichert, aber wir könnten
                        # Einfache Logik: Wenn Ergebnisse < 50, sind wir wahrscheinlich am Ende? 
                        # Oder wir verlassen uns auf den 404/Empty check
                        page += 1
                    else:
                        has_more_pages = False
                        
                    # Pagination Limit (Max 3 pages requested by user)
                    if page >= 4:
                        has_more_pages = False

                    # Anti-Block Pause zwischen Seiten
                    if has_more_pages:
                        sleep_time = random.uniform(0.5, 1.5)
                        time.sleep(sleep_time)
                else:
                    print("      🤷 Seite leer oder Fehler. Stoppe Pagination.")
                    has_more_pages = False

            # task Done
            conn_tasks = get_tasks_connection()
            c_tasks = conn_tasks.cursor()
            status = 'DONE' if total_items_found > 0 else 'DONE_EMPTY'
            c_tasks.execute("UPDATE tasks SET status=? WHERE id=?", (status, task_id,))
            conn_tasks.commit()
            conn_tasks.close()
            
            print(f"   🏁 Task fertig. Total: {total_items_found} Einträge.")
            
        except Exception as e:
            print(f"🔥 Kritischer Fehler im Loop: {e}")
            time.sleep(5)


if __name__ == "__main__":
    run_harvester()