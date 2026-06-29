# Raspberry Pi Deployment Guide (Docker)

To ensure your `harvester.py` and `analyzer.py` scripts run 24/7 on your Raspberry Pi, we will use **Docker** and **Docker Compose**. This is the easiest and most robust way to manage the deployment.

## Prerequisites
1.  **Raspberry Pi** (Internet connected).
2.  **Docker** and **Docker Compose** installed on the Pi.
    -   *If not installed, run:* `curl -sSL https://get.docker.com | sh` and `sudo usermod -aG docker pi`.

## 1. Setup

1.  Copy all project files to a folder on your Raspberry Pi (e.g., `/home/pi/business-scraper`):
    -   `harvester.py`
    -   `analyzer.py`
    -   `generator.py`
    -   `requirements.txt`
    -   `Dockerfile`
    -   `docker-compose.yml`
    -   `.env` (copy from `.env.example` and fill in your own API keys!)
    -   `*.db` (If you have existing databases)
    -   `*.json` (Categories files etc.)

## 2. Start the Scrapers

Navigate to the folder and run:

```bash
docker compose up -d --build
```

### Scaling the Analyzer
To speed up processing, you can run multiple instances of the analyzer simultaneously. The script has been updated to handle this safely.

```bash
docker compose up -d --scale analyzer=3
```
This command will start 3 parallel analyzer containers. You can adjust the number as needed depending on your Pi's resources (CPU/RAM).


-   `up`: Starts the containers.
-   `-d`: Detached mode (runs in background).
-   `--build`: Rebuilds the images to ensure latest code is used.

## 3. Manage & Monitor

-   **Check Status**:
    ```bash
    docker compose ps
    ```

-   **View Logs**:
    Follow the logs for both services:
    ```bash
    docker compose logs -f
    ```
    Or for a specific service:
    ```bash
    docker compose logs -f harvester
    docker compose logs -f analyzer
    ```

-   **Stop**:
    ```bash
    docker compose down
    ```

-   **Restart**:
    ```bash
    docker compose restart
    ```

## 4. Update & Scale Guide (Schritt-für-Schritt)

Hier ist der genaue Ablauf, um Updates einzuspielen und das Scaling zu aktivieren:

### 1. Code aktualisieren
Verbinde dich auf deinen Pi und gehe in den Ordner:
```bash
cd ~/business-scraper  # Oder wo dein Ordner liegt
git pull origin main
```

### 2. Neu bauen & Skaliert starten
Du musst **nicht** vorher stoppen. Docker ist schlau genug, alte Container zu ersetzen.
Führe diesen **einen** Befehl aus, um alles neu zu bauen und z.B. **3 Analyzer** gleichzeitig zu starten:

```bash
docker compose up -d --build --scale analyzer=3
```

-   `--build`: Baut die Images neu (wichtig für Code-Updates!).
-   `--scale analyzer=3`: Startet 3 Instanzen des Analyzers.
-   `-d`: Lässt alles im Hintergrund laufen.

### 3. Logs prüfen (Multi-View)
Du kannst die Logs aller Analyzer gleichzeitig sehen. Docker mischt sie und schreibt den Namen davor (z.B. `analyzer-1`, `analyzer-2`):

```bash
docker compose logs -f analyzer
```

### 4. Container stoppen
Wenn du alles beenden willst:
```bash
docker compose down
```
*(Datenbanken bleiben erhalten, da sie via Volumes gespeichert sind)*

