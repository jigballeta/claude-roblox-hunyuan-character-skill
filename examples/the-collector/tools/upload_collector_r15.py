"""Uploads the R15 Collector rig and the Collector portal as Models owned by the iDontSleep group and records the
asset ids in tools/collector_r15_upload_results.json.

  "D:\\Blender\\5.3\\python\\bin\\python.exe" -I tools/upload_collector_r15.py collector portal
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "tools/collector_r15_upload_results.json"
FILES = {
    "collector": ("assets/fbx/entity_collector_r15.fbx", "Cursed Descent The Collector (R15)",
                  "THE COLLECTOR entity, R15 skeleton with feet"),
    "portal": ("assets/fbx/CollectorPortal.fbx", "Cursed Descent Collector Portal",
               "Crimson portal the Collector uses to enter and leave rooms"),
}

env = {}
for line in (ROOT / ".env.local").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip("\"'")
API_KEY = env.get("ROBLOX_API_KEY")
GROUP_ID = env.get("ROBLOX_GROUP_ID", "62693720")
if not API_KEY:
    raise SystemExit("ROBLOX_API_KEY missing in .env.local")


def curl(*args: str) -> dict:
    out = subprocess.run(["curl.exe", "-sS", *args, "-H", f"x-api-key: {API_KEY}"], capture_output=True, text=True,
                         timeout=300)
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError:
        return {"error": out.stdout[:300] or out.stderr[:300]}


def upload(kind: str) -> int:
    rel, name, description = FILES[kind]
    request = {
        "assetType": "Model",
        "displayName": name,
        "description": description,
        "creationContext": {"creator": {"groupId": GROUP_ID}},
    }
    fd, req_path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(request, f)
    try:
        resp = curl(
            "-X", "POST", "https://apis.roblox.com/assets/v1/assets",
            "-F", f"request=<{req_path};type=application/json",
            "-F", f"fileContent=@{ROOT / rel};type=model/fbx",
        )
    finally:
        os.remove(req_path)
    if "path" not in resp:
        raise SystemExit(f"{kind}: upload rejected: {resp}")
    for _ in range(150):
        time.sleep(2)
        op = curl(f"https://apis.roblox.com/assets/v1/{resp['path']}")
        if op.get("done"):
            asset_id = int(op.get("response", {}).get("assetId", 0))
            if not asset_id:
                raise SystemExit(f"{kind}: operation failed: {op}")
            return asset_id
    raise SystemExit(f"{kind}: timed out waiting for {resp['path']}")


results = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
for kind in sys.argv[1:]:
    results[kind] = upload(kind)
    print(kind, results[kind], flush=True)
    RESULTS.write_text(json.dumps(results, indent=2) + "\n")
