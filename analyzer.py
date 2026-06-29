import sqlite3
import json
import os
import requests
import time
import urllib.parse
from bs4 import BeautifulSoup
from openai import OpenAI
import re
import urllib3
from pymongo import MongoClient
import datetime

# Suppress SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- CONFIG ---
ENV_FILE = ".env"
RESULTS_DB = "results.db"
CATEGORIES_FILE = "categories.json"
OUTPUT_FILE = "analyzed_debug.json"
GERMAN_LANGUAGE_ID = '650000000000000000000001'  # placeholder ObjectId for the "German" language record
FINAL_DB = "final-data.db"

# --- UTILS ---
def load_env():
    """Parses the .env file for API keys."""
    env = {}
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, 'r') as f:
            for line in f:
                if '=' in line:
                    key, val = line.split('=', 1)
                    env[key.strip()] = val.strip().strip('"')
    return env

def load_categories():
    """Loads categories from JSON."""
    if os.path.exists(CATEGORIES_FILE):
        with open(CATEGORIES_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []

# --- SETUP ---
ENV = load_env()
OPENAI_KEY = ENV.get('OPENAI_APIKEY')
MONGODB_URI = ENV.get('MONGODB_URI')

client = OpenAI(api_key=OPENAI_KEY) if OPENAI_KEY else None
mongo_client = MongoClient(MONGODB_URI) if MONGODB_URI else None
db = mongo_client.get_database() if mongo_client else None
CATEGORIES_DB = load_categories()

# --- BACKUP DB FUNCTIONS ---

def setup_final_db():
    conn = sqlite3.connect(FINAL_DB, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL;")
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS final_results 
                 (id INTEGER PRIMARY KEY, 
                  name TEXT, 
                  city TEXT, 
                  full_json TEXT,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    conn.commit()
    return conn

def save_to_final_db(data):
    try:
        conn = setup_final_db()
        c = conn.cursor()
        
        # Check if exists
        c.execute("SELECT id FROM final_results WHERE id=?", (data['raw_db_id'],))
        if c.fetchone():
            # Update
             c.execute("UPDATE final_results SET name=?, city=?, full_json=?, created_at=CURRENT_TIMESTAMP WHERE id=?", 
                       (data['name'], data['address'].get('city', ''), json.dumps(data, ensure_ascii=False), data['raw_db_id']))
        else:
            # Insert
            c.execute("INSERT INTO final_results (id, name, city, full_json) VALUES (?, ?, ?, ?)",
                      (data['raw_db_id'], data['name'], data['address'].get('city', ''), json.dumps(data, ensure_ascii=False)))
            
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"      ❌ Backup Save Failed: {e}")
        return False

# --- MONGODB FUNCTIONS ---

def company_exists(name, city):
    """Checks if company exists in MongoDB (Case-Insensitive Regex)."""
    if db is None: return False
    
    print(f"   🔍 Checking MongoDB for duplicates: '{name}' in '{city}'")
    try:
        # Escaping regex to be safe
        safe_name = re.escape(name.strip())
        safe_city = re.escape(city.strip())
        
        query = {
            "name": {"$regex": f"^{safe_name}$", "$options": "i"},
            "address.city": {"$regex": f"^{safe_city}$", "$options": "i"}
        }
        
        exists = db.companies.find_one(query)
        if exists:
            print(f"      ⏭️  Duplicate found in MongoDB! ID: {exists.get('_id')}")
            return True
        else:
            print("      ✅ No duplicate found.")
            return False
    except Exception as e:
        print(f"      ⚠️ MongoDB Check Failed: {e}")
        return False

def save_to_mongodb(company_data):
    """Saves company data to MongoDB."""
    if db is None: 
        print("      ⚠️ No MongoDB connection. Skipping upload.")
        return False
        
    try:
        # Add timestamps
        now = datetime.datetime.utcnow()
        company_data['createdAt'] = now
        company_data['updatedAt'] = now
        
        # Convert category string ID to ObjectId if needed (pymongo handles strings nicely usually, but better if we stick to schema types. 
        # However, here we might be passing string ID. Mongoose usually expects ObjectId objects or strings that look like it.
        # For raw pymongo insert, string representation of ObjectId is just a string. 
        # If the other fields like 'category' are references, they store ObjectId.
        # We can try inserting as is first.
        
        # Clean up raw_db_id before insert if not in schema
        data_to_insert = company_data.copy()
        if 'raw_db_id' in data_to_insert:
            del data_to_insert['raw_db_id']
            
        result = db.companies.insert_one(data_to_insert)
        print(f"      🚀 Uploaded to MongoDB! ID: {result.inserted_id}")
        return True
    except Exception as e:
        print(f"      ❌ MongoDB Upload Failed: {e}")
        return False

# --- ANALYSIS FUNCTIONS ---

def geocode_address_structured(street, city, country="DE"):
    """Nominatim Geocoding with structured address details."""
    address_parts = [p for p in [street, city, country] if p]
    query = ", ".join(address_parts)
    
    if not query:
        return None
        
    print(f"   🌍 Geocoding Address: '{query}'")
    try:
        # addressdetails=1 gives us road, postcode, city, state etc.
        url = f"https://nominatim.openstreetmap.org/search?q={urllib.parse.quote(query)}&format=json&limit=1&addressdetails=1"
        headers = {'User-Agent': 'BizScraper-Analyzer/1.0'}
        response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            if data:
                result = data[0]
                addr = result.get('address', {})
                formatted = f"{addr.get('road', '?')} {addr.get('house_number', '')}, {addr.get('postcode', '?')} {addr.get('city', '?')}"
                print(f"      ✅ Found: {formatted} (Lat: {result['lat']}, Lon: {result['lon']})")
                
                # Nominatim liefert 'road' und 'house_number' getrennt
                street_part = addr.get('road', '')
                number_part = addr.get('house_number', '')
                full_street = f"{street_part} {number_part}".strip()
                if not full_street:
                    full_street = street # Fallback to input if both missing
                
                return {
                    'lat': float(result['lat']),
                    'lon': float(result['lon']),
                    'street': full_street,
                    'city': addr.get('city', addr.get('town', addr.get('village', city))), # Fallback to input city
                    'postalCode': addr.get('postcode', ''),
                    'state': addr.get('state', ''),
                    'country': addr.get('country', country)
                }
            else:
                print("      ⚠️  No result from Nominatim.")
        else:
            print(f"      ❌ Nominatim Error: {response.status_code}")
    except Exception as e:
        print(f"      ⚠️ Geocoding Exception: {e}")
    
    return None

def calculate_score(company):
    """Calculates data quality score (0-100)."""
    score = 0
    print("   📊 Calculating Score...")
    
    # 1. Basics
    if company.get('website') and len(company['website']) > 5: score += 15
    if company.get('email'): score += 15
    if company.get('phoneNumber'): score += 10
    
    # 2. Details
    if company.get('openingHours') and len(company['openingHours']) > 0: score += 10
    if company.get('description') and len(company['description']) > 20: score += 10
    
    # 3. Social Media (max 20)
    social_count = len(company.get('socialMedia', []))
    score += min(social_count * 5, 20)
    
    # 4. Tags (max 20)
    tag_count = len(company.get('tags', []))
    score += min(tag_count * 2, 20)
    
    # 5. Location
    if company.get('location', {}).get('coordinates') != [0, 0]: score += 5
    
    final_score = min(score, 100)
    print(f"      ✅ Final Score: {final_score}/100")
    return final_score

def find_category_by_name(name):
    """Case-insensitive exact match."""
    print(f"   🔍 Checking Category (Direct Match): '{name}'")
    if not name: return None
    for cat in CATEGORIES_DB:
        if cat.get('name', '').lower() == name.lower():
            print(f"      ✅ Direct Match Found: '{cat.get('name')}'")
            return cat
    print("      ✖️  No Direct Match.")
    return None

def map_category_with_ai(category_name):
    """Fallback AI mapping."""
    if not client: return None
    print(f"   🤖 Asking AI for Category Mapping: '{category_name}'")
    try:
        # Simplified list for AI
        cat_list = [{'id': c['_id']['$oid'], 'name': c['name']} for c in CATEGORIES_DB]
        
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a category mapping expert. Map the input category to the best ID from the list."},
                {"role": "user", "content": f"Category: '{category_name}'.\nChoices: {json.dumps(cat_list)}\nReturn JSON: {{'kategorie_id': 'ID', 'confidence': 'high'}}"}
            ],
            response_format={"type": "json_object"}
        )
        res = json.loads(response.choices[0].message.content)
        mapped_id = res.get('kategorie_id')
        
        for cat in CATEGORIES_DB:
            if cat['_id']['$oid'] == mapped_id:
                print(f"      ✅ AI Mapped to: '{cat.get('name')}' (Confidence: {res.get('confidence')})")
                return cat
    except Exception as e:
        print(f"      ⚠️ AI Mapping Failed: {e}")
    return None

def analyze_website_content(url, category):
    """Scrapes website and extracts info via AI."""
    if not url or not client: return None
    
    if not url.startswith('http'):
        url = 'https://' + url
        
    print(f"   🌐 Analyzing Website: {url}")
    try:
        # verify=False handles legacy SSL issues
        print("      ... Fetching HTML (verify=False)")
        resp = requests.get(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}, timeout=15, verify=False)
        
        if resp.status_code != 200:
             print(f"      ❌ HTTP Error: {resp.status_code}")
             return None
             
        soup = BeautifulSoup(resp.content, 'html.parser')
        
        for script in soup(["script", "style", "nav", "footer"]):
            script.decompose()
        text = soup.get_text(separator=' ', strip=True)[:4000]
        
        print("      ... HTML extracted. Sending to AI for Extraction...")
        
        available_tags = []
        if category and 'tags' in category:
            available_tags = [{'id': t['_id']['$oid'], 'name': t['name']} for t in category['tags']]
        
        prompt = f"""
        Analyze this website text: "{text}"
        
        Available Tags: {json.dumps(available_tags)}
        
        Task:
        1. Extract description (max 200 chars).
        2. Find email if not known.
        3. Identify social media links (Facebook, Instagram, LinkedIn, etc).
        4. Select matching TAG IDs.
        5. Parse opening hours into JSON structure.
        
        Return JSON structure:
        {{
            "description": "...",
            "email": "foo@bar.com" or null,
            "socialMedia": [{{ "platform": "Facebook", "link": "..." }}],
            "zugeordnete_tag_ids": ["TAG_ID_1"],
            "oeffnungszeiten": [{{ "dayOfWeek": "Monday", "opens": "09:00", "closes": "18:00", "isClosed": false }}]
        }}
        """
        
        ai_resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a data extraction assistant returning JSON."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"}
        )
        result = json.loads(ai_resp.choices[0].message.content)
        
        # Verbose summary of AI result
        desc_len = len(result.get('description', '')) if result.get('description') else 0
        email_found = result.get('email')
        tags_count = len(result.get('zugeordnete_tag_ids', []))
        
        print(f"      ✅ AI Extraction Complete: Desc({desc_len} chars), Email({email_found}), Tags({tags_count})")
        return result
        
    except Exception as e:
        print(f"      ⚠️ Website Analysis Failed: {e}")
    return None

def append_to_json(data):
    full_data = []
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, 'r', encoding='utf-8') as f:
                full_data = json.load(f)
        except:
            full_data = []
            
    full_data.append(data)
    
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(full_data, f, ensure_ascii=False, indent=2)

def run_analyzer():
    print("🧠 Analyzer V2 started (Schema Aligned & Scored, MongoDB Enabled)...")
    
    if not MONGODB_URI:
        print("⚠️ Warning: MONGODB_URI not found in .env")
        
    conn = sqlite3.connect(RESULTS_DB, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL;")
    c = conn.cursor()
    
    processed_count = 0
    
    while True:
        try:
            conn.execute("BEGIN IMMEDIATE")
            # Prioritize lower pages first, but randomize order within the same page
            c.execute("SELECT id FROM results WHERE status='RAW' ORDER BY page_number ASC, RANDOM() LIMIT 1")
            row_id = c.fetchone()
            
            if not row_id:
                conn.commit()
                print("💤 Keine RAW Einträge... warte 5 Sekunden.")
                time.sleep(5)
                continue
                
            task_id = row_id[0]
            c.execute("UPDATE results SET status='PROCESSING' WHERE id=?", (task_id,))
            conn.commit()
            
            # Now fetch the full data for processing
            c.execute("SELECT * FROM results WHERE id=?", (task_id,))
            row = c.fetchone()
            
            if not row:
                print(f"⚠️ Error: Task {task_id} vanished?")
                continue

        except sqlite3.OperationalError:
            print("🔒 Database locked, retrying...")
            time.sleep(1)
            continue
        except Exception as e:
            print(f"❌ DB Error during claim: {e}")
            if conn.in_transaction:
                conn.rollback()
            time.sleep(5)
            continue
            
        col_names = [description[0] for description in c.description]
        item = dict(zip(col_names, row))
        
        print(f"\n🔍 Analyzing [{item['id']}] (Page {item.get('page_number', '?')}): {item['name']} ({item['category']})...")
        
        # --- 0. DUPLICATE CHECK ---
        city_for_check = item['address'] 
        # Attempt to extract city from raw address string for better check?
        # Item address is "Street 123 12345 City".
        # Regex check uses ^...$ so we need exact match. The legacy script used processed city from Apify.
        # Here we have raw address string.
        # Better strategy: Wait for geocoding to get clean city? 
        # But user wants check BEFORE geocoding to save resources.
        # We can try simple split/regex to extract city or just use the raw search city from task?
        # Actually, let's try to extract city from the scraping logic if possible, but HARVESTER saves full address string.
        # For now, let's try to match against name and check if we can skip.
        # If check fails, we proceed.
        # Wait, the legacy script checked `address.city`.
        # If we don't have clean city yet, we might miss duplicates.
        # Let's try to Geocode FIRST? User said "check if data is already on it ... and if not make normal ... and upload".
        # If we geocode first, we pay API cost.
        # Maybe we can accept geocoding cost (Nominatim is freeish) to get city for deduplication?
        # OR: Just check Name first? Name is usually unique enough combined with context.
        # Let's proceed with Duplicate Check AFTER Geocoding? 
        # NOTE: User requirement: "check if data exists ... and if not continue".
        # Let's do Geocoding first (it's fast/free), get City, THEN check Mongo.
        
        # 1. Structured Geocoding & Address
        geo_data = geocode_address_structured(item['address'], "", "DE")
        time.sleep(1.1) 
        
        current_city = geo_data.get('city', '') if geo_data else ''
        
        if current_city:
             if company_exists(item['name'], current_city):
                 c.execute("UPDATE results SET status='DUPLICATE' WHERE id=?", (item['id'],))
                 conn.commit()
                 continue
        
        # 2. Map Category
        cat_obj = find_category_by_name(item['category'])
        if not cat_obj:
            cat_obj = map_category_with_ai(item['category'])
            
        cat_id = cat_obj['_id']['$oid'] if cat_obj else None
        
        # 3. Website Analysis
        web_data = None
        if item['website'] and len(item['website']) > 5:
            web_data = analyze_website_content(item['website'], cat_obj)
        
        # 4. Construct Final Object (matches schemas/Company.js)
        
        # Prepare Address Object
        address_obj = {
            "street": geo_data.get('street', item['address']) if geo_data else item['address'],
            "city": geo_data.get('city', '') if geo_data else '',
            "postalCode": geo_data.get('postalCode', '') if geo_data else '',
            "state": geo_data.get('state', '') if geo_data else '',
            "country": geo_data.get('country', 'DE') if geo_data else 'DE'
        }
        
        final_obj = {
            "name": item['name'],
            "category": cat_id, # ObjectId string
            "tags": [], # Populated below
            "services": [], # Empty for now
            "languages": [GERMAN_LANGUAGE_ID], 
            "address": address_obj,
            "googleRating": None, # Not available in harvest yet
            "googleReviewsCount": None,
            "googleMapsUrl": item['source_url'], # Using the source listing link for now
            "description": web_data.get('description') if web_data else None,
            "location": {
                "type": "Point",
                "coordinates": [geo_data['lon'], geo_data['lat']] if geo_data else [0, 0]
            },
            "phoneNumber": item['phone'],
            "email": item['email'] or (web_data.get('email') if web_data else None),
            "website": item['website'],
            "socialMedia": web_data.get('socialMedia') if web_data else [],
            "openingHours": web_data.get('oeffnungszeiten') if web_data else [],
            "isPremium": False,
            "isVerified": True, # Scraped entries are considered verified existences? Or False? Set True as per legacy default in script? Legacy script set isVerified: true for apify
            "source": "BOT",
            "score": 0, # Calculated below
            "raw_db_id": item['id']
        }
        
        # Populate Tags
        if web_data and web_data.get('zugeordnete_tag_ids') and cat_obj:
            for tag_id in web_data['zugeordnete_tag_ids']:
                found_tag = next((t for t in cat_obj.get('tags', []) if t['_id']['$oid'] == tag_id), None)
                if found_tag:
                    final_obj['tags'].append({
                        "name": found_tag['name'],
                        "imageUrl": found_tag.get('imageUrl'),
                        "isSelected": True
                    })
                    
        # Calculate Score (Print is inside function)
        final_obj['score'] = calculate_score(final_obj)
        
        # Save Result to JSON (Debug)
        append_to_json(final_obj)
        
        # Save to Final Backup DB
        save_to_final_db(final_obj)
        print("   💾 Saved to final-data.db (Backup).")
        
        # Save to MongoDB
        if save_to_mongodb(final_obj):
             db_status = 'UPLOADED'
        else:
             db_status = 'ANALYZED' # Fallback if upload fails but analysis worked
        
        # Update Status
        c.execute("UPDATE results SET status=? WHERE id=?", (db_status, item['id'],))
        conn.commit()
        
        processed_count += 1
        
    conn.close()
    print(f"\n🏁 Finished. Processed {processed_count} entries.")

if __name__ == "__main__":
    if not OPENAI_KEY:
        print("❌ OpenAI API Key not found in .env!")
        exit(1)
        
    run_analyzer()
