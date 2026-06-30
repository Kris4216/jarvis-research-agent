# Jarvis — Personal AI Research Agent

Local AI agent for research, running on [Hermes](https://hermes-agent.nousresearch.com/) (Nous Research framework). Uses Grok as the primary model for native X/Twitter access, delegates report writing to Claude Sonnet. Delivers results to Telegram and saves structured reports to an Obsidian-compatible vault.

## Architecture

```
User prompt (Telegram / CLI)
        │
        ▼
  Grok 4 (primary)
  ├── x_search — scrapes X/Twitter in real-time
  ├── web search (Tavily) + web extract (Firecrawl)
  └── delegate_task ──► Claude Sonnet 4.6
                              └── writes structured report
                                  └── saves to vault/knowledge/research/
```

**Why two models?**
- Grok has native X/Twitter search — real-time data, no API limits
- Claude Sonnet writes cleaner reports and holds format better on long outputs
- Delegation is built into Hermes — one skill file wires the whole pipeline

## Key skill: x-research-report

The `skills/x-research-report/SKILL.md` defines the full multi-model research workflow:

1. Grok collects raw tweets + links on the topic
2. Grok saves raw data to `vault/knowledge/research/YYYY-MM-DD-raw-*.md`
3. Grok delegates synthesis to Claude Sonnet via `delegate_task`
4. Claude writes a structured report to `vault/knowledge/research/YYYY-MM-DD-*.md`

Result: two files per research run — raw signal + synthesized report.

## Optional Hermes Tweet companion

This repo also includes `skills/hermes-tweet/SKILL.md` for Hermes sessions that
need the native Hermes Tweet plugin route for X/Twitter search, tweet details,
replies, user lookup, monitors, or approved follow-up actions.

```bash
hermes plugins install Xquik-dev/hermes-tweet --enable
cp -r skills/hermes-tweet data/skills/
hermes tools list
```

Keep `XQUIK_API_KEY` in the Hermes runtime environment. Keep write actions
disabled unless the session explicitly enables
`HERMES_TWEET_ENABLE_ACTIONS=true`.

## Setup

### 1. Install Hermes

```bash
# Follow official Hermes installation
# https://hermes-agent.nousresearch.com/docs
```

### 2. Configure

```bash
cp .env.example data/.env
# Fill in XAI_API_KEY, ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN
```

Copy the example files:
```bash
cp soul.example.md data/soul.md
cp config.yaml data/config.yaml
```

Copy skills to your data folder:
```bash
cp -r skills/ data/skills/
```

### 3. Run

**Interactive mode (CLI):**
```bash
docker compose run --rm jarvis
```

**Gateway mode (Telegram bot, always-on):**
```bash
docker compose up -d jarvis-gateway
```

## Scripts

| Script | What it does |
|--------|-------------|
| `scripts/founders_scrape.py` | Scrapes all Founders Podcast transcripts from podscripts.co into vault |
| `scripts/founders_knowledge_graph.py` | Builds a wikilink graph from the transcript vault |

```bash
pip install requests beautifulsoup4
python scripts/founders_scrape.py
```

## Vault structure

Research reports land in:
```
vault/
└── knowledge/
    └── research/
        ├── YYYY-MM-DD-raw-[topic].md     ← raw X data
        └── YYYY-MM-DD-[topic].md         ← synthesized report
```

Compatible with Obsidian — open `vault/` as a vault to get wikilinks and graph view.

## Deployment

This repo runs locally (Mac, Docker). A second instance of the same agent runs 24/7 on a VPS (Hostinger KVM2, Ubuntu 24.04) using Claude Sonnet as the primary model instead of Grok — always-on, accessible from anywhere via Telegram. Same Hermes framework, different model routing.

```
Local (this repo)           VPS (always-on)
─────────────────           ───────────────
primary: Grok 4             primary: Claude Sonnet 4.6
use: deep X research        use: daily briefs, quick queries, outreach
runs: on demand             runs: 24/7 gateway mode
```

## Built on

[Hermes](https://hermes-agent.nousresearch.com/) by Nous Research / Nate Herk — LLM agent framework with skills, memory, crons, and multi-platform gateway (Telegram, Discord, Slack).
