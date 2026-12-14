#!/usr/bin/env python3
"""Upload a local file to the DiamondX10Trading repo (debug-logs/).

Usage: python3 phone-ta/gh_upload.py <local_file> <repo_path> <message>
Reads the PAT from phone-ta/config.json (github_token). Creates or
updates the file. Used by the phone agent loop so the VM side can
read phone-side results from GitHub.
"""
import base64
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    local, repo_path, message = sys.argv[1], sys.argv[2], sys.argv[3]
    cfg = json.load(open(os.path.join(HERE, "config.json")))
    token = cfg.get("github_token") or ""
    if not token:
        print("UPLOAD FAILED: no github_token in config.json")
        return 1
    data = open(local, "rb").read()
    url = (f"https://api.github.com/repos/diamondx10/"
           f"DiamondX10Trading/contents/{repo_path}")
    headers = {"Authorization": f"Bearer {token}",
               "Accept": "application/vnd.github+json",
               "User-Agent": "dx10-phone"}
    body = {"message": message,
            "content": base64.b64encode(data).decode()}
    # existing file -> need its sha to update
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as r:
            body["sha"] = json.load(r)["sha"]
    except Exception:
        pass
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="PUT",
        headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.load(r)
        print("UPLOADED:", repo_path,
              out.get("commit", {}).get("sha", "")[:8])
        return 0
    except Exception as e:
        print("UPLOAD FAILED:", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
