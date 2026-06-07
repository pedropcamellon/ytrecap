# Overview — Problem Statement & Goals

## Problem Statement

YouTube does not expose an official API for personal watch history. There are two practical ways to obtain this data:

1. **Live scrape** — Playwright automates an authenticated browser session against `youtube.com/feed/history`. Real-time, requires network + Google login, covers the last N days as shown in the UI.
2. **Google Takeout** — The user exports their data at [takeout.google.com](https://takeout.google.com) and receives a ZIP containing `watch-history.html` (default) or `watch-history.json` (if JSON is selected). Offline, no browser required, covers the full account history.

Both ingestion paths normalize to the same `VideoRecord` schema and write identical weekly JSON files. The `render` command is source-agnostic.

## Goals

- Support two ingestion paths: live Playwright scrape and Google Takeout file import.
- Normalize both paths to the same weekly JSON store (`journal/YYYY-Www.json`).
- Deduplicate across sources — a video watched once that appears in both live and Takeout data is stored once.
- Render any week's JSON as a clean Markdown file ready to paste into any knowledge base.
- Provide a rich, informative CLI experience.

## Non-Goals

- Server / SaaS deployment.
- Storing watch history in a database (JSON files are the store).
- Uploading output to Notion automatically (user pastes manually).
- LLM-generated summaries (outputs are structured data; any agent can summarize the JSON or Markdown externally).
- Scraping data for any account other than the authenticated user's own.
- Bypassing or circumventing YouTube ToS in ways beyond normal browser use.
