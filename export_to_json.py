import sqlite3
import json
import os

DB_NAME = "results.db"
EXPORT_FILE = "exported_results.json"

def get_db_connection():
    if not os.path.exists(DB_NAME):
        print(f"❌ Datenbank '{DB_NAME}' nicht gefunden!")
        return None
    return sqlite3.connect(DB_NAME)

def export_data():
    conn = get_db_connection()
    if not conn:
        return

    c = conn.cursor()
    
    # Prüfen, welche Spalten existieren (damit das Skript flexibel bleibt)
    try:
        c.execute("PRAGMA table_info(results)")
        columns_info = c.fetchall()
        columns = [col[1] for col in columns_info]
    except Exception as e:
        print(f"❌ Fehler beim Lesen der Tabellenstruktur: {e}")
        return

    print(f"📋 Gefundene Spalten: {', '.join(columns)}")

    try:
        # Alle Daten holen
        c.execute(f"SELECT {', '.join(columns)} FROM results")
        rows = c.fetchall()
        
        results_list = []
        for row in rows:
            # Dictionary erstellen: Spaltenname -> Wert
            item = {}
            for i, col_name in enumerate(columns):
                item[col_name] = row[i]
            results_list.append(item)

        # JSON speichern
        with open(EXPORT_FILE, 'w', encoding='utf-8') as f:
            json.dump(results_list, f, ensure_ascii=False, indent=2)

        print(f"✅ Export erfolgreich!")
        print(f"📊 {len(results_list)} Datensätze exportiert.")
        print(f"💾 Datei gespeichert als: {EXPORT_FILE}")
        
        # Optional: Vorschau der ersten 3 Einträge
        if len(results_list) > 0:
            print("\n👀 Vorschau (Erste 3 Einträge):")
            print(json.dumps(results_list[:3], ensure_ascii=False, indent=2))

    except Exception as e:
        print(f"❌ Fehler beim Exportieren: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    export_data()
