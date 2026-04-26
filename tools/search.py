import os
from dotenv import load_dotenv

load_dotenv()

_tavily_api_key = os.getenv("TAVILY_API_KEY")


def tavily_search(query: str, max_results: int = 5) -> list[dict]:
    """Search using Tavily API. Returns list of dicts with title, url, content."""
    try:
        from tavily import TavilyClient
        client = TavilyClient(api_key=_tavily_api_key)
        response = client.search(query=query, max_results=max_results)
        results = []
        for r in response.get("results", []):
            results.append({
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "content": r.get("content", ""),
            })
        return results
    except Exception as e:
        print(f"[Tavily] Search failed: {e}")
        return []


def wikipedia_search(query: str) -> dict:
    """Search Wikipedia. Returns dict with summary and url."""
    try:
        import wikipediaapi
        wiki = wikipediaapi.Wikipedia(
            language="en",
            user_agent="CompetitiveIntelAgent/1.0 (research tool)"
        )
        page = wiki.page(query)
        if page.exists():
            return {
                "summary": page.summary[:3000],
                "url": page.fullurl,
            }
        # Try a slightly different query
        page = wiki.page(query.split()[0])
        if page.exists():
            return {
                "summary": page.summary[:3000],
                "url": page.fullurl,
            }
        return {"summary": "Page not found.", "url": ""}
    except Exception as e:
        raise RuntimeError(f"Wikipedia search failed: {e}") from e


def duckduckgo_search(query: str) -> str:
    """Search using DuckDuckGo as backup. Returns plain text string."""
    try:
        from langchain_community.tools import DuckDuckGoSearchRun
        tool = DuckDuckGoSearchRun()
        return tool.run(query)
    except Exception as e:
        return f"DuckDuckGo search failed: {e}"
