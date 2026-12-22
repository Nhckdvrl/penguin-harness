#!/usr/bin/env python3
"""Prints the gateway balance in CNY (a free query). The key is read from the env file, sent only to the
gateway, and never printed. Usage: balance.py [label] >> balance.log"""
import json, re, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path
key = re.search(r"PENGUIN_GO_API_KEY=(\S+)", (Path.home() / ".config/penguin-go-170.env").read_text()).group(1)
req = urllib.request.Request("https://go.penguin.ooo/api/me/by-key", headers={"Authorization": "Bearer " + key, "User-Agent": "curl/8.5.0"})
try:
    d = json.load(urllib.request.urlopen(req, timeout=30))
except urllib.error.HTTPError as e:
    sys.exit(f"HTTP {e.code} {e.read()[:200]!r}")
b = d["balance"]
print(datetime.now(timezone.utc).strftime("%FT%TZ"), " ".join(sys.argv[1:]) or "-", f"{int(b['units']) / 1e12:.6f}", b["currency"])
