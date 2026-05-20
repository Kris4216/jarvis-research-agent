#!/usr/bin/env python3
"""
Founders Podcast — pobieranie transkryptów z podscripts.co
Zapisuje każdy odcinek jako osobny plik .md do vault/knowledge/podcasts/founders/

Uruchomienie:
    pip install requests beautifulsoup4
    python founders_scrape.py

Resumowalny — przerwij w dowolnym momencie, przy kolejnym uruchomieniu
pomija już pobrane odcinki.
"""

import json
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

# ── Konfiguracja ───────────────────────────────────────────────────────────────

VAULT_DIR = Path(__file__).parent.parent / "vault" / "knowledge" / "podcasts" / "founders"
CHECKPOINT = Path(__file__).parent / ".founders_done.json"
BASE_URL = "https://podscripts.co"
DELAY = 3.0  # sekund między requestami
MAX_RETRIES = 5  # przy 429 — retry z backoffem

# ── Scraping ───────────────────────────────────────────────────────────────────

def get_all_episodes() -> list[dict]:
    """Zbiera listę wszystkich odcinków z paginacji. Deduplikuje po numerze."""
    seen_nums: dict[str, dict] = {}  # ep_num -> best episode entry
    page = 1

    while True:
        url = f"{BASE_URL}/podcasts/founders?page={page}"
        print(f"  Strona {page}...", end=" ", flush=True)

        resp = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            print(f"HTTP {resp.status_code} — stop")
            break

        soup = BeautifulSoup(resp.text, "html.parser")

        # Tylko linki z numerem ORAZ tytułem (np. /podcasts/founders/418-phil-knight...)
        links = soup.find_all("a", href=re.compile(r"^/podcasts/founders/\d+-[a-z]"))

        if not links:
            print("brak odcinków — koniec")
            break

        new_this_page = 0
        for link in links:
            href = link["href"]
            slug = href.replace("/podcasts/founders/", "")
            ep_num = slug.split("-")[0]
            title = link.get_text(strip=True)

            # Pomiń linki z pustym tytułem lub kategoriami
            if not title or title.lower() in ("business", "technology", "science"):
                continue

            # Zachowaj najlepszy wpis dla danego numeru (najdłuższy slug = pełny tytuł)
            if ep_num not in seen_nums or len(slug) > len(seen_nums[ep_num]["slug"]):
                seen_nums[ep_num] = {
                    "num": ep_num,
                    "slug": slug,
                    "title": title,
                    "url": f"{BASE_URL}{href}",
                }
                new_this_page += 1

        print(f"{new_this_page} nowych")
        page += 1
        time.sleep(DELAY)

    episodes = sorted(seen_nums.values(), key=lambda e: int(e["num"]), reverse=True)
    return episodes


def get_transcript(url: str) -> tuple[str, str]:
    """
    Pobiera tytuł i pełny transkrypt z strony odcinka.
    Zwraca (title, transcript_text). Retry przy 429.
    """
    for attempt in range(MAX_RETRIES):
        resp = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code == 429:
            wait = 30 * (2 ** attempt)  # 30s, 60s, 120s, 240s, 480s
            print(f"429 rate limit — czekam {wait}s (próba {attempt+1}/{MAX_RETRIES})...", end=" ", flush=True)
            time.sleep(wait)
            continue
        resp.raise_for_status()
        break
    else:
        raise Exception(f"429 po {MAX_RETRIES} próbach: {url}")

    soup = BeautifulSoup(resp.text, "html.parser")

    # Tytuł
    title_tag = soup.find("h1")
    title = title_tag.get_text(strip=True) if title_tag else url

    # Transkrypt — szukaj po typowych selektorach
    transcript = ""
    for selector in [
        {"class": re.compile(r"transcript", re.I)},
        {"id": re.compile(r"transcript", re.I)},
        {"class": re.compile(r"content", re.I)},
    ]:
        div = soup.find("div", selector)
        if div:
            transcript = div.get_text(separator="\n", strip=True)
            if len(transcript) > 500:
                break

    # Fallback — main/article
    if len(transcript) < 500:
        main = soup.find("main") or soup.find("article")
        if main:
            transcript = main.get_text(separator="\n", strip=True)

    return title, transcript


def make_filename(num: str, slug: str) -> str:
    # ep418-phil-knight-founder-of-nike.md
    return f"ep{num.zfill(3)}-{slug[len(num)+1:]}.md"


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    VAULT_DIR.mkdir(parents=True, exist_ok=True)

    # Wczytaj checkpoint
    done: set[str] = set()
    if CHECKPOINT.exists():
        done = set(json.loads(CHECKPOINT.read_text()))
    print(f"Już pobrane: {len(done)} odcinków\n")

    # Pobierz listę odcinków
    print("Pobieram listę odcinków...")
    episodes = get_all_episodes()
    print(f"\nŁącznie odcinków: {len(episodes)}\n")

    errors = []

    for i, ep in enumerate(episodes, 1):
        slug = ep["slug"]

        if slug in done:
            print(f"[{i}/{len(episodes)}] SKIP {ep['num']} — {ep['title'][:50]}")
            continue

        print(f"[{i}/{len(episodes)}] {ep['num']} — {ep['title'][:60]}...", end=" ", flush=True)

        try:
            title, transcript = get_transcript(ep["url"])

            if len(transcript) < 300:
                print(f"OSTRZEŻENIE: krótki transkrypt ({len(transcript)} znaków)")
                errors.append(slug)
                continue

            # Zapisz jako markdown
            filename = make_filename(ep["num"], slug)
            content = f"# {title}\n\n**Źródło:** {ep['url']}\n\n---\n\n{transcript}\n"
            (VAULT_DIR / filename).write_text(content, encoding="utf-8")

            done.add(slug)
            CHECKPOINT.write_text(json.dumps(list(done)))

            print(f"✓ ({len(transcript):,} znaków)")
            time.sleep(DELAY)

        except Exception as e:
            print(f"BŁĄD: {e}")
            errors.append(slug)
            time.sleep(3)

    print(f"\n{'='*50}")
    print(f"Gotowe: {len(done)} odcinków w {VAULT_DIR}")
    if errors:
        print(f"Błędy ({len(errors)}): {errors[:5]}...")


if __name__ == "__main__":
    main()
