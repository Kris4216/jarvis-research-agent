#!/usr/bin/env python3
"""
Founders Podcast — Knowledge Graph Builder
Czyta transkrypty z vault/knowledge/podcasts/founders/,
ekstraktuje metadane przez Claude Haiku i zapisuje:
  - ## Powiązania section w każdym pliku (Obsidian [[wiki-links]])
  - _index-founderzy.md — wszystkie founderzy alfabetycznie
  - _index-tematy.md   — tematy z listą odcinków
  - _index-era.md      — odcinki pogrupowane wg epoki

Uruchomienie:
    pip install anthropic
    export ANTHROPIC_API_KEY=...
    python founders_knowledge_graph.py

Koszt: ~$10-15 (408 odcinków × ~1500 tokenów Haiku → ~$0.03/ep)
Resumowalny — przerwij w dowolnym momencie.
"""

import json
import os
import re
import time
from pathlib import Path

import anthropic

# ── Konfiguracja ───────────────────────────────────────────────────────────────

VAULT_DIR = Path(__file__).parent.parent / "vault" / "knowledge" / "podcasts" / "founders"
METADATA_CACHE = Path(__file__).parent / ".founders_metadata.json"
DELAY = 0.3  # sekund między requestami Haiku (szybki model)

# Haiku — tani i szybki do ekstrakcji struktury
MODEL = "claude-haiku-4-5-20251001"

# Ile pierwszych znaków transkryptu wysyłamy do ekstrakcji
TRANSCRIPT_SAMPLE = 4000

# ── Prompty ────────────────────────────────────────────────────────────────────

EXTRACT_PROMPT = """Extract structured metadata from this Founders podcast episode transcript.

Return ONLY valid JSON, no markdown, no explanation.

Required fields:
- founder_name: string (main person the episode is about)
- company: string (main company, or "N/A")
- era: string (decade of main business activity, e.g. "1960s", "2000s", "N/A")
- themes: array of 3-6 strings from this list:
  ["obsession", "persistence", "contrarian thinking", "product craft", "distribution",
   "capital efficiency", "talent", "culture", "focus", "first principles", "storytelling",
   "long-term thinking", "risk", "simplicity", "speed", "pricing", "competition",
   "partnership", "failure", "reinvention", "monopoly", "systems", "learning",
   "vision", "resilience", "frugality", "sales", "marketing", "operations"]
- one_sentence: string (one sentence summary of the founder's key insight from this episode)

Episode title: {title}
Transcript excerpt:
{transcript}

JSON:"""


# ── Parsing ────────────────────────────────────────────────────────────────────

def extract_episode_number(filename: str) -> int:
    m = re.match(r"ep(\d+)-", filename)
    return int(m.group(1)) if m else 0


def read_episode(path: Path) -> tuple[str, str]:
    """Returns (title, transcript_body)."""
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    title = lines[0].lstrip("# ").strip() if lines else path.stem
    # Skip header (title + source + ---), grab rest
    body_start = 0
    for i, line in enumerate(lines):
        if line.strip() == "---":
            body_start = i + 1
            break
    transcript = "\n".join(lines[body_start:body_start + 200])
    return title, transcript


# ── API ────────────────────────────────────────────────────────────────────────

def extract_metadata(client: anthropic.Anthropic, title: str, transcript: str) -> dict:
    prompt = EXTRACT_PROMPT.format(
        title=title,
        transcript=transcript[:TRANSCRIPT_SAMPLE],
    )
    msg = client.messages.create(
        model=MODEL,
        max_tokens=512,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = msg.content[0].text.strip()
    # Strip markdown code block if present
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
    return json.loads(raw)


# ── Wiki links ─────────────────────────────────────────────────────────────────

def find_related(slug: str, all_meta: dict[str, dict], top_n: int = 5) -> list[str]:
    """Find top_n most thematically related episodes by theme overlap."""
    my_themes = set(all_meta[slug].get("themes", []))
    if not my_themes:
        return []

    scores: list[tuple[int, str]] = []
    for other_slug, meta in all_meta.items():
        if other_slug == slug:
            continue
        overlap = len(my_themes & set(meta.get("themes", [])))
        if overlap > 0:
            scores.append((overlap, other_slug))

    scores.sort(key=lambda x: (-x[0], x[1]))
    return [s for _, s in scores[:top_n]]


def slug_to_wikilink(slug: str) -> str:
    """ep418-phil-knight-founder-of-nike → [[ep418-phil-knight-founder-of-nike]]"""
    return f"[[{slug}]]"


def slug_to_display(slug: str, all_meta: dict) -> str:
    """Return display name for wiki link."""
    meta = all_meta.get(slug, {})
    founder = meta.get("founder_name", "")
    ep_num = slug.split("-")[0].replace("ep", "#")
    if founder:
        return f"[[{slug}|{ep_num} {founder}]]"
    return f"[[{slug}]]"


# ── File updates ───────────────────────────────────────────────────────────────

POWIAZANIA_HEADER = "## Powiązania"


def update_file_with_links(path: Path, slug: str, meta: dict, related: list[str], all_meta: dict):
    text = path.read_text(encoding="utf-8")

    # Remove existing Powiązania section if present
    if POWIAZANIA_HEADER in text:
        text = text[:text.index(POWIAZANIA_HEADER)].rstrip() + "\n"

    lines = [
        "",
        POWIAZANIA_HEADER,
        "",
        f"**Founder:** {meta.get('founder_name', 'N/A')}  ",
        f"**Firma:** {meta.get('company', 'N/A')}  ",
        f"**Era:** {meta.get('era', 'N/A')}  ",
        f"**Tematy:** {', '.join(meta.get('themes', []))}",
        "",
        f"> {meta.get('one_sentence', '')}",
        "",
    ]

    if related:
        lines.append("**Podobne odcinki:**")
        for r_slug in related:
            lines.append(f"- {slug_to_display(r_slug, all_meta)}")
        lines.append("")

    path.write_text(text.rstrip() + "\n" + "\n".join(lines), encoding="utf-8")


# ── Index files ────────────────────────────────────────────────────────────────

def build_indexes(all_meta: dict[str, dict], files: list[Path]):
    slug_to_file = {p.stem: p for p in files}

    # ── Index founderzy ──
    by_founder: dict[str, list[str]] = {}
    for slug, meta in all_meta.items():
        f = meta.get("founder_name", "Nieznany")
        by_founder.setdefault(f, []).append(slug)

    lines = ["# Founders — Indeks Founderów", ""]
    for founder in sorted(by_founder.keys()):
        slugs = sorted(by_founder[founder], key=extract_episode_number)
        ep_links = ", ".join(slug_to_display(s, all_meta) for s in slugs)
        lines.append(f"- **{founder}** — {ep_links}")

    (VAULT_DIR / "_index-founderzy.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("  Zapisano _index-founderzy.md")

    # ── Index tematy ──
    by_theme: dict[str, list[str]] = {}
    for slug, meta in all_meta.items():
        for theme in meta.get("themes", []):
            by_theme.setdefault(theme, []).append(slug)

    lines = ["# Founders — Indeks Tematów", ""]
    for theme in sorted(by_theme.keys()):
        slugs = sorted(by_theme[theme], key=extract_episode_number)
        lines.append(f"### {theme} ({len(slugs)})")
        for s in slugs:
            m = all_meta.get(s, {})
            lines.append(f"- {slug_to_display(s, all_meta)} — {m.get('founder_name', '')}")
        lines.append("")

    (VAULT_DIR / "_index-tematy.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("  Zapisano _index-tematy.md")

    # ── Index era ──
    by_era: dict[str, list[str]] = {}
    for slug, meta in all_meta.items():
        era = meta.get("era", "N/A")
        by_era.setdefault(era, []).append(slug)

    lines = ["# Founders — Indeks Epoki", ""]
    for era in sorted(by_era.keys()):
        slugs = sorted(by_era[era], key=extract_episode_number)
        lines.append(f"### {era} ({len(slugs)})")
        for s in slugs:
            m = all_meta.get(s, {})
            lines.append(f"- {slug_to_display(s, all_meta)} — {m.get('founder_name', '')} ({m.get('company', '')})")
        lines.append("")

    (VAULT_DIR / "_index-era.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("  Zapisano _index-era.md")


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise SystemExit("Brak ANTHROPIC_API_KEY w środowisku")

    client = anthropic.Anthropic(api_key=api_key)

    # Wczytaj cache metadanych
    all_meta: dict[str, dict] = {}
    if METADATA_CACHE.exists():
        all_meta = json.loads(METADATA_CACHE.read_text())
    print(f"Cache metadanych: {len(all_meta)} odcinków\n")

    # Pobierz listę plików (bez index plików)
    files = sorted(
        [p for p in VAULT_DIR.glob("ep*.md")],
        key=lambda p: extract_episode_number(p.stem),
    )
    print(f"Pliki w vault: {len(files)}\n")

    if not files:
        print("Brak plików ep*.md w vault. Najpierw uruchom founders_scrape.py")
        return

    # ── Faza 1: Ekstrakcja metadanych ──────────────────────────────────────────
    errors = []
    for i, path in enumerate(files, 1):
        slug = path.stem
        if slug in all_meta:
            print(f"[{i}/{len(files)}] SKIP {slug[:50]}")
            continue

        title, transcript = read_episode(path)
        print(f"[{i}/{len(files)}] Ekstraktuję: {slug[:60]}...", end=" ", flush=True)

        try:
            meta = extract_metadata(client, title, transcript)
            all_meta[slug] = meta
            METADATA_CACHE.write_text(json.dumps(all_meta, ensure_ascii=False, indent=2))
            print(f"✓ {meta.get('founder_name', '?')} / {meta.get('era', '?')}")
            time.sleep(DELAY)
        except json.JSONDecodeError as e:
            print(f"JSON ERROR: {e}")
            errors.append(slug)
        except Exception as e:
            print(f"BŁĄD: {e}")
            errors.append(slug)
            time.sleep(2)

    print(f"\nMetadane: {len(all_meta)} odcinków, błędy: {len(errors)}\n")

    # ── Faza 2: Budowanie powiązań i aktualizacja plików ──────────────────────
    print("Buduję powiązania i aktualizuję pliki...\n")
    for i, path in enumerate(files, 1):
        slug = path.stem
        if slug not in all_meta:
            continue
        meta = all_meta[slug]
        related = find_related(slug, all_meta)
        update_file_with_links(path, slug, meta, related, all_meta)
        if i % 50 == 0:
            print(f"  [{i}/{len(files)}] zaktualizowano...")

    print(f"Zaktualizowano {len(files)} plików\n")

    # ── Faza 3: Indeksy ────────────────────────────────────────────────────────
    print("Buduję indeksy...\n")
    build_indexes(all_meta, files)

    print(f"\n{'='*50}")
    print(f"Gotowe! {len(all_meta)} odcinków z metadanymi i powiązaniami.")
    if errors:
        print(f"Błędy ({len(errors)}): {errors[:5]}")


if __name__ == "__main__":
    main()
