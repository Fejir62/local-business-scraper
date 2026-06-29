"""Quick helper to verify your proxy configuration from .env works."""
import os

import requests


def load_env(env_file=".env"):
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


env = load_env()
host = env.get("PROXY_HOST", "")
port = env.get("PROXY_PORT", "")
user = env.get("PROXY_USER", "")
password = env.get("PROXY_PASS", "")

if not all([host, port, user, password]):
    raise SystemExit("❌ Proxy credentials missing in .env (PROXY_HOST/PORT/USER/PASS).")

proxy_url = f"http://{user}:{password}@{host}:{port}"
proxies = {"http": proxy_url, "https": proxy_url}

response = requests.get("https://api.ip.cc", proxies=proxies, timeout=15)
print("Outbound IP via proxy:", response.text.strip())
