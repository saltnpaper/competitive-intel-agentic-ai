from graph.state import CIState
from graph.llm import llm
from tools.search import tavily_search
from utils.logger import get_logger

logger = get_logger()

_RECENT_YEARS = {"2024", "2025"}


def _filter_recent(results: list[dict]) -> list[dict]:
    filtered = []
    for r in results:
        url = r.get("url", "")
        title = r.get("title", "")
        combined = url + " " + title
        if any(yr in combined for yr in _RECENT_YEARS):
            filtered.append(r)
    return filtered if filtered else results


def run_news(state: CIState) -> dict:
    company_name = state["company_name"]
    logger.log(f"[News] Fetching recent news for {company_name}...")

    current_retries = state.get("retry_counts", {}).get("news", 0)
    errors = []

    queries = [
        f"{company_name} news 2024 2025 funding product launch partnership acquisition",
        f"{company_name} latest news announcement 2025",
        f"{company_name} press release recent developments",
    ]

    for attempt, query in enumerate(queries):
        try:
            results = tavily_search(query, max_results=7)
            results = _filter_recent(results)

            sources = [r["url"] for r in results if r.get("url")]
            combined_text = ""
            for r in results:
                combined_text += f"\nTitle: {r['title']}\nURL: {r['url']}\nContent: {r['content']}\n"

            if not combined_text.strip():
                raise ValueError("No news content retrieved")

            prompt = f"""You are a news analyst. Summarize the 5 most important recent developments
for {company_name} from the last 12 months:
- Funding rounds
- Product launches
- Partnerships
- Leadership changes
- Controversies

Only include events with a source URL.
Write 'no recent news found' if nothing relevant.

Source articles:
{combined_text[:6000]}
"""
            response = llm.invoke(prompt)
            news_text = response.content if hasattr(response, "content") else str(response)

            logger.log(f"[News] Done.")
            return {
                "news": {"text": news_text, "sources": sources},
                "retry_counts": {"news": attempt},
                "error_log": errors,
            }

        except Exception as e:
            err = f"[News] Attempt {attempt + 1} failed: {e}"
            logger.log(err)
            errors.append(err)
            if attempt + 1 >= 3:
                break

    logger.log(f"[News] All attempts failed. Skipping news section.")
    return {
        "news": {"text": "no recent news found", "sources": []},
        "retry_counts": {"news": 3},
        "error_log": errors,
    }
