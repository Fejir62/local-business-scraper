import sqlite3
import csv
import random

# Konfiguration
DB_NAME = "tasks.db"
# Deine Kategorien aus dem Upload
TOP_BRANCHEN = ["Restaurant", "Handwerk", "Arzt", "KFZ", "Finanzen", "Gesundheit", "Recht"]

def setup_database():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    # Status: TODO, PROCESSING, DONE, ERROR
    c.execute('''CREATE TABLE IF NOT EXISTS tasks 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  query TEXT, 
                  city TEXT,
                  branche TEXT,
                  priority INTEGER,
                  status TEXT DEFAULT 'TODO')''')
    conn.commit()
    return conn

def fill_tasks():
    conn = setup_database()
    c = conn.cursor()
    
    tasks_to_insert = []
    
    # Datei muss de_cities.csv heißen und Spalten haben: rank,city,district,population,area_km2
    try:
        with open('de_cities.csv', mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            print("🚀 Starte Generierung...")
            
            for row in reader:
                city = row['city']
                
                # Zahl bereinigen (Punkte entfernen falls vorhanden) und in Integer wandeln
                try:
                    raw_pop = row['population'].replace('.', '')
                    pop = int(raw_pop)
                except ValueError:
                    print(f"   ⚠️ Fehler bei Einwohnerzahl für {city}: {row['population']}")
                    pop = 0

                # --- DIE GEWICHTUNGS-LOGIK ---
                if pop > 500000:
                    priority = 1  # Metropolen (Sofort)
                elif pop > 100000:
                    priority = 2  # Großstädte (Danach)
                else:
                    priority = 3  # Der Rest (Später)
                
                for branche in TOP_BRANCHEN:
                    query = f"{branche} {city}"
                    tasks_to_insert.append((query, city, branche, priority))
    except FileNotFoundError:
        print("❌ Fehler: 'de_cities.csv' nicht gefunden! Bitte Datei erstellen.")
        return

    # Mischen für geografische Streuung (innerhalb der Prios relevant)
    random.shuffle(tasks_to_insert)
    
    c.executemany("INSERT INTO tasks (query, city, branche, priority) VALUES (?, ?, ?, ?)", tasks_to_insert)
    conn.commit()
    print(f"✅ {len(tasks_to_insert)} Aufgaben wurden erstellt und gemischt!")
    conn.close()

if __name__ == "__main__":
    fill_tasks()