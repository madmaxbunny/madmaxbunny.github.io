#!/usr/bin/env python3
"""
Madmaxbunny (madmaxbunny.github.io) Automated Blog Post Validator & Publisher
Usage:
  1. Validate all posts:
     python3 tools/publish_post.py --verify
  2. Next available post number:
     python3 tools/publish_post.py --next-id
  3. Validate and auto-publish (git commit & push):
     python3 tools/publish_post.py --publish "Commit summary message"
"""

import argparse
import glob
import os
import re
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSTS_DIR = os.path.join(BASE_DIR, "_posts")

VALID_TAXONOMY = {
    "Backend & Enterprise": {
        "Java & Spring",
        "Enterprise Integration",
        "Architecture & Patterns",
    },
    "Infrastructure & DevOps": {
        "Cloud & Linux",
        "Containers & CI/CD",
        "Observability & Monitoring",
        "Network & Security",
    },
    "Database & Data Engineering": {
        "RDBMS & Performance",
        "Search & Time-Series",
    },
    "AI & Mobile Engineering": {
        "AI & Agent Systems",
        "Mobile & Android",
    },
}

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F600-\U0001F64F"
    "\U0001F300-\U0001F5FF"
    "\U0001F680-\U0001F6FF"
    "\U0001F1E0-\U0001F1FF"
    "\U00002702-\U000027B0"
    "\U0001F900-\U0001F9FF"
    "]+",
    flags=re.UNICODE,
)


def get_next_post_id() -> int:
    max_id = 200
    for path in glob.glob(os.path.join(POSTS_DIR, "*.md")):
        bn = os.path.basename(path)
        m = re.match(r"^\d{4}-\d{2}-\d{2}-(\d+)-", bn)
        if m:
            pid = int(m.group(1))
            if pid > max_id:
                max_id = pid
    return max_id + 1


def verify_all_posts() -> bool:
    posts = sorted(glob.glob(os.path.join(POSTS_DIR, "*.md")))
    errors = []

    for path in posts:
        bn = os.path.basename(path)
        content = open(path, encoding="utf-8").read()
        if not content.startswith("---\n"):
            errors.append(f"{bn}: Missing YAML front matter start")
            continue

        parts = content.split("---", 2)
        if len(parts) < 3:
            errors.append(f"{bn}: Malformed YAML front matter")
            continue

        fm, body = parts[1], parts[2].strip()

        for key in ("title:", "date:", "categories:", "tags:", "description:"):
            if key not in fm:
                errors.append(f"{bn}: Missing required front matter field '{key}'")

        # Enforce concise title length (<= 48 chars)
        title_m = re.search(r"^title:\s*(.+)$", fm, re.MULTILINE)
        if title_m:
            t_str = title_m.group(1).strip().strip("'\"")
            if len(t_str) > 48:
                errors.append(f"{bn}: Title too long ({len(t_str)} chars > 48 limit): '{t_str}'")

        # Check informal Korean endings (~해요, ~예요, ~네요, ~어요)
        informal_matches = re.findall(r"[가-힣]+(?:해요|예요|네요|어요|할게요|볼게요)\.", body)
        if informal_matches:
            errors.append(f"{bn}: Informal sentence ending detected: {informal_matches[:3]}")

        # Check potential leaked private keys, internal hostnames, personal/company identifiers, or non-standard IPs
        if "BEGIN RSA PRIVATE KEY" in content or "BEGIN OPENSSH PRIVATE KEY" in content:
            errors.append(f"{bn}: Private key header detected!")

        # Disallow personal/company usernames, internal hostnames, and local home paths
        forbidden_tokens = re.findall(
            r"(?i)\b(?:yorsild|khlim|hkatw[a-z0-9]*|msfa|mtsfa|sfa2_mt\d+|lcssfa[a-z0-9]*|hyundai|autoever|img2gw)\b|/Users/[a-zA-Z0-9_.-]+|/home/(?:yorsild|khlim|msfa)\b",
            content,
        )
        if forbidden_tokens:
            errors.append(
                f"{bn}: Sensitive internal/personal identifier detected {list(set(forbidden_tokens))[:3]} "
                "(migrate to generic examples like deploy, app-node-01, example.com)"
            )

        # Disallow raw private LAN IPs (10.x.x.x, 192.168.x.x, 172.16-31.x.x) or real public IPs;
        # enforce RFC 5737 documentation IPs (192.0.2.x, 198.51.100.x, 203.0.113.x) or loopback (127.0.0.1 / 0.0.0.0)
        for ip in re.findall(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}|13\.60\.\d{1,3}\.\d{1,3}|54\.180\.\d{1,3}\.\d{1,3})\b", body):
            errors.append(
                f"{bn}: Raw private/public IP '{ip}' detected "
                "(migrate to RFC 5737 documentation IP: 192.0.2.x or 203.0.113.x)"
            )

        cats = [c.strip().strip("'\"") for c in re.findall(r"^\s*-\s*(.+)$", fm.split("tags:")[0], re.MULTILINE)]
        if len(cats) < 2:
            errors.append(f"{bn}: Must specify [Top Category, Sub Category], found {cats}")
        else:
            top_cat, sub_cat = cats[0], cats[1]
            if top_cat not in VALID_TAXONOMY:
                errors.append(f"{bn}: Invalid top category '{top_cat}'")
            elif sub_cat not in VALID_TAXONOMY[top_cat]:
                errors.append(f"{bn}: Invalid sub category '{sub_cat}' under '{top_cat}'")

        if "> **[핵심 요약]**" not in body:
            errors.append(f"{bn}: Missing '> **[핵심 요약]**' executive summary block")

        if ("{{" in body or "{%" in body) and "{% raw %}" not in body:
            errors.append(f"{bn}: Unescaped Liquid syntax '{{{{' or '{{%' found without {{% raw %}}")

        if EMOJI_PATTERN.search(content):
            errors.append(f"{bn}: Emoji character detected (violates no-emoji style rule)")

        # Check Mermaid edge labels containing parentheses or slashes without quotes
        for m_block in re.findall(r"```mermaid\n(.*?)```", body, re.DOTALL):
            for edge_label in re.findall(r"\|([^|\n]+)\|", m_block):
                lbl = edge_label.strip()
                if not (lbl.startswith('"') and lbl.endswith('"')) and any(ch in lbl for ch in "()/"):
                    errors.append(f"{bn}: Unquoted Mermaid edge label '|{lbl}|' contains '(', ')', or '/' (use '|\"{lbl}\"|')")

        for img in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", body):
            if not img.startswith("http") and not img.startswith("/"):
                errors.append(f"{bn}: Relative image path '{img}' (use '/assets/img/...' instead)")
            elif img.startswith("/"):
                full_img = os.path.join(BASE_DIR, img.lstrip("/"))
                if not os.path.exists(full_img):
                    errors.append(f"{bn}: Referenced image does not exist: '{img}'")

    if errors:
        print(f"[FAILED] Found {len(errors)} validation error(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return False

    print(f"[OK] All {len(posts)} posts passed Madmaxbunny senior engineering validation.")
    return True


def publish_changes(message: str) -> int:
    if not verify_all_posts():
        return 1

    subprocess.run(["git", "add", "_posts/", "_tabs/", "assets/", "tools/"], cwd=BASE_DIR, check=True)
    status = subprocess.check_output(["git", "status", "--porcelain"], cwd=BASE_DIR, text=True).strip()
    if not status:
        print("[INFO] Working tree clean. Nothing to publish.")
        return 0

    subprocess.run(["git", "commit", "-m", message], cwd=BASE_DIR, check=True)
    subprocess.run(["git", "push", "origin", "main"], cwd=BASE_DIR, check=True)
    print("[SUCCESS] Pushed to origin/main. GitHub Actions pages-deploy triggered.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Madmaxbunny Blog Validator & Auto-Publisher")
    parser.add_argument("--verify", action="store_true", help="Validate all posts against style & taxonomy rules")
    parser.add_argument("--next-id", action="store_true", help="Print the next available post sequence number")
    parser.add_argument("--publish", type=str, metavar="MSG", help="Verify, commit, and push changes to GitHub Pages")
    args = parser.parse_args()

    if args.next_id:
        print(get_next_post_id())
        return 0
    if args.publish:
        return publish_changes(args.publish)
    return 0 if verify_all_posts() else 1


if __name__ == "__main__":
    sys.exit(main())
