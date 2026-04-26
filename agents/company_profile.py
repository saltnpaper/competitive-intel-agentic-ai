from graph.state import CIState
from graph.llm import llm
from tools.search import tavily_search, wikipedia_search, duckduckgo_search
from utils.logger import get_logger

logger = get_logger()


def run_company_profile(state: CIState) -> dict:
    company_name = state["company_name"]
    logger.log(f"[CompanyProfile] Starting research for {company_name}...")

    current_retries = state.get("retry_counts", {}).get("company_profile", 0)

    def _do_research(use_fallback: bool = False) -> tuple[str, list[str]]:
        sources = []
        combined_text = ""

        if use_fallback:
            logger.log(f"[CompanyProfile] Wikipedia failed. Retrying with DuckDuckGo...")
            ddg_result = duckduckgo_search(f"{company_name} company overview products customers founded")
            combined_text = ddg_result
        else:
            tavily_results = tavily_search(
                f"{company_name} company overview products customers founded",
                max_results=5,
            )
            for r in tavily_results:
                combined_text += f"\nTitle: {r['title']}\nURL: {r['url']}\nContent: {r['content']}\n"
                if r.get("url"):
                    sources.append(r["url"])

            try:
                wiki_result = wikipedia_search(company_name)
                if wiki_result.get("summary") and wiki_result["summary"] != "Page not found.":
                    combined_text += f"\nWikipedia Summary:\n{wiki_result['summary']}\n"
                    if wiki_result.get("url"):
                        sources.append(wiki_result["url"])
            except Exception as wiki_err:
                logger.log(f"[CompanyProfile] Wikipedia search failed: {wiki_err}. Retrying with DuckDuckGo...")
                ddg_result = duckduckgo_search(f"{company_name} company overview products customers founded")
                combined_text += f"\nDuckDuckGo fallback:\n{ddg_result}\n"

        return combined_text, sources

    try:
        text_data, sources = _do_research(use_fallback=False)

        if not text_data.strip():
            raise ValueError("No data retrieved from primary sources")

        prompt = f"""You are a research analyst. Based on the following sources about {company_name},
extract and summarize:
- Company overview
- Founding year
- HQ location
- Employee count
- Main products/services
- Target customer segment
- Core value proposition

Only report what you find in the provided sources.
If a field is not found, write 'not found'.
Always include source URLs for every claim.

Source data:
{text_data[:6000]}
"""
        response = llm.invoke(prompt)
        profile_text = response.content if hasattr(response, "content") else str(response)

        logger.log(f"[CompanyProfile] Done.")
        return {
            "company_profile": {"text": profile_text, "sources": sources},
            "retry_counts": {"company_profile": current_retries},
            "error_log": [],
        }

    except Exception as e:
        new_retry = current_retries + 1
        error_msg = f"[CompanyProfile] Error (attempt {new_retry}): {e}"
        logger.log(error_msg)

        if new_retry < 3:
            try:
                text_data, sources = _do_research(use_fallback=True)
                prompt = f"""You are a research analyst. Based on the following sources about {company_name},
extract and summarize the company overview, founding year, HQ location, employee count,
main products/services, target customer segment, and core value proposition.
Only report what you find in the provided sources. If a field is not found, write 'not found'.

Source data:
{text_data[:6000]}
"""
                response = llm.invoke(prompt)
                profile_text = response.content if hasattr(response, "content") else str(response)
                logger.log(f"[CompanyProfile] Done (via fallback).")
                return {
                    "company_profile": {"text": profile_text, "sources": sources},
                    "retry_counts": {"company_profile": new_retry},
                    "error_log": [error_msg],
                }
            except Exception as e2:
                error_msg2 = f"[CompanyProfile] Fallback also failed: {e2}"
                logger.log(error_msg2)
                return {
                    "company_profile": {"text": "data unavailable", "sources": []},
                    "retry_counts": {"company_profile": new_retry + 1},
                    "error_log": [error_msg, error_msg2],
                }

        logger.log(f"[CompanyProfile] Max retries reached. Storing 'data unavailable'.")
        return {
            "company_profile": {"text": "data unavailable", "sources": []},
            "retry_counts": {"company_profile": new_retry},
            "error_log": [error_msg],
        }
