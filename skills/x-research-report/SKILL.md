--- 
name: x-research-report
description: "X (Twitter) + web research with multi-model split. Grok runs x_search to collect raw tweets with links, then delegates to Claude Sonnet via delegate_task to write the preliminary report. Output: 2 files in /opt/vault/knowledge/research/."
version: 2.0.1
metadata:
  hermes:
    tags: [research, x-search, multi-model, delegation]
    category: research
    requires_toolsets: [web, file, delegation]
---

# X + Web Research Skill — Multi-Model Workflow

You (Grok) collect raw data. Claude Sonnet writes the preliminary report.
This split exists because Grok has native X access (fast, free, real-time) but drifts to Polish and skips tweet links on long writing. Claude holds format and English.

**You MUST delegate the preliminary report. Do not write it yourself.**

## User-facing summary language rule (added 2026-05-17)

When the user asks research questions in Polish ("zrób research na temat...") or explicitly requests Polish output, deliver the final chat response in Polish with the two paths + key signal. The vault files (raw and prelim) remain strictly ENGLISH ONLY as before.

This was added after multiple sessions where the user requested Polish chat summaries for research tasks.

## Phase 1 — Raw Data Collection (You, Grok)
... (rest of the skill remains unchanged)