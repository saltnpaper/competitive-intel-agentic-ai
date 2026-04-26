# Multi-Agent Competitive Intelligence System

A production-grade multi-agent system built with LangGraph and Google Gemini 2.5 Flash that automatically researches any company and generates a structured, source-grounded competitive intelligence brief. Given a company name, the system dispatches parallel research agents, retrieves live web and financial data, identifies top competitors, and synthesizes everything into a 6-section analyst-quality brief — with a human-in-the-loop review step and a self-correcting validator that catches hallucinations before the output is finalized.

## Architecture

The system uses a two-phase supervisor-worker topology implemented as a LangGraph `StateGraph`.

**Phase 1 — Parallel worker dispatch:** Two worker agents (`company_profile` and `news`) are launched simultaneously from `START` using LangGraph's fan-out pattern. Each agent independently fetches data from Tavily, Wikipedia, and DuckDuckGo, then writes only its own keys back to shared state. A `merge_node` acts as the fan-in synchronization point, waiting for both workers to complete before advancing.

**Phase 2 — Sequential pipeline with feedback loops:** Control passes to `financial_analyst` (which receives the merged company profile to build a semantically-aware competitor query), then to a **Human-in-the-Loop (HITL) node** that prompts the user to confirm or correct the identified competitors, then to `synthesis` which writes the 6-section brief, and finally to `validator`. The validator performs four automated checks — section completeness, financial number grounding against raw source data, source URL presence per section, and worker data sanity — and conditionally re-routes execution: `SYNTHESIS:` flags loop back to the synthesis node (up to 3 retries), `WORKER:` flags re-run the specific worker agent that produced bad data. After max retries, a disclaimer is appended and the brief is finalized.

```
START
 ├── company_profile_node ──┐
 └── news_node ─────────────┤
                        merge_node
                            │
                   financial_analyst_node
                            │
                        hitl_node  ←── Human reviews competitors
                            │
                      synthesis_node ◄──────────────┐
                            │                        │ (SYNTHESIS flags, up to 3x)
                      validator_node ────────────────┘
                            │
                           END
```

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure API keys

Edit `.env` with your keys:

```
GOOGLE_API_KEY=your_google_api_key_here
TAVILY_API_KEY=your_tavily_api_key_here
```

- **Google API Key** — [Google AI Studio](https://aistudio.google.com/)
- **Tavily API Key** — [Tavily](https://tavily.com/)

### 3. Verify keys before running

```bash
python test_keys.py
```

Expected output:
```
Tavily result: Snowflake Inc. - Wikipedia
Tavily: PASS
Gemini response: Hello!
Gemini: PASS
```

## How to Run

### Standard run

```bash
python main.py --company "Snowflake"
```

The HITL prompt will appear mid-run:
```
=== HUMAN REVIEW REQUIRED ===
Company: Snowflake
Identified competitors: ['Databricks', 'Google BigQuery', 'Microsoft Fabric']
Are these competitors valid? (y/n/edit):
```
- Enter `y` to accept
- Enter `n` or `edit` to provide your own comma-separated list

### Fallback test mode

Forces Wikipedia to fail on first call and Tavily to return empty on first call, explicitly triggering all retry and fallback paths:

```bash
python main.py --company "Snowflake" --test-fallback
```

Expected fallback log messages:
```
[TestFallback] Patches applied: Wikipedia fail on call #1, Tavily empty on call #1
[CompanyProfile] Wikipedia failed. Retrying with DuckDuckGo...
[FinancialAnalyst] yfinance returned no data. Falling back to Tavily search...
```

## Output Files

| File | Description |
|------|-------------|
| `output_{company}.txt` | The final competitive intelligence brief |
| `run_log_{company}.txt` | Full timestamped execution log for every agent, retry, and flag |

## Brief Structure

Every generated brief contains exactly 6 sections, each with source citations:

1. **Company Overview** — founding year, HQ, headcount, business model
2. **Products & Services** — offerings, target customers, value proposition
3. **Financial Snapshot** — revenue, growth rate, funding, valuation (or "data unavailable")
4. **Top 3 Competitors** — name, why they compete, one key differentiator each
5. **Recent Developments** — last 12 months: funding rounds, launches, partnerships, news
6. **Strategic Assessment** — strengths, risks, market position

## Project Structure

```
competitive-intel/
│
├── main.py                      # Entry point: argparse, test-fallback patches, graph runner
│
├── agents/
│   ├── company_profile.py       # Researches company overview via Tavily + Wikipedia + DuckDuckGo
│   ├── news.py                  # Fetches recent news (last 12 months) via Tavily
│   ├── financial_analyst.py     # Gets financials (yfinance/Tavily) + identifies top 3 competitors
│   ├── synthesis.py             # Writes the 6-section CI brief from all collected state data
│   └── validator.py             # Checks brief for hallucinations; routes retries or finalizes
│
├── graph/
│   ├── state.py                 # CIState TypedDict with Annotated reducers for parallel fan-in
│   ├── llm.py                   # Shared Gemini 2.5 Flash instances (temp 0.2 / 0.4)
│   └── workflow.py              # LangGraph StateGraph: nodes, edges, HITL, conditional routing
│
├── tools/
│   ├── search.py                # tavily_search(), wikipedia_search(), duckduckgo_search()
│   └── finance.py               # get_financials(): yfinance → Tavily fallback → unavailable
│
├── utils/
│   └── logger.py                # Timestamped logger writing to terminal + run_log_{company}.txt
│
├── test_keys.py                 # Smoke-tests Tavily and Gemini API keys before a full run
├── requirements.txt             # All Python dependencies
├── .env                         # API keys (not committed)
└── .gitignore
```

## Error Handling

Every agent wraps its logic in `try/except` and retries up to 3 times before storing `"data unavailable"` and continuing. The validator adds an automated retry loop on top of agent-level retries:

| Flag prefix | Meaning | Action |
|-------------|---------|--------|
| `SYNTHESIS:` | Brief has a missing section, ungrounded number, or missing citation | Re-run synthesis (up to 3×) |
| `WORKER:` | Raw data from a worker agent is suspicious | Re-run that specific worker (up to 3×) |

If max retries are exhausted on any path, a disclaimer is appended to the brief and the run completes gracefully — the graph never crashes.
