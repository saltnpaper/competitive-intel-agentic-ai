import argparse
import sys
import os

# ---------------------------------------------------------------------------
# Ensure project root is on the path so relative imports work
# ---------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from utils.logger import init_logger
from graph.state import CIState
from graph.workflow import get_graph


def _apply_test_fallback_patches():
    """
    Monkey-patch search tools so retry/fallback logic is explicitly triggered.
    - Wikipedia raises on first call (company_profile agent catches this and
      falls back to DuckDuckGo).
    - Tavily returns empty on the very first call (financial_analyst falls back
      to yfinance/empty path).
    """
    import tools.search as search_module
    import tools.finance as finance_module

    # Track call counts
    _wiki_calls = {"count": 0}
    _tavily_calls = {"count": 0}

    original_wikipedia = search_module.wikipedia_search
    original_tavily = search_module.tavily_search

    def patched_wikipedia(query: str) -> dict:
        _wiki_calls["count"] += 1
        if _wiki_calls["count"] == 1:
            print("[TestFallback] Forcing Wikipedia failure on first call...")
            raise RuntimeError("Wikipedia forced failure for test mode")
        return original_wikipedia(query)

    def patched_tavily(query: str, max_results: int = 5) -> list[dict]:
        _tavily_calls["count"] += 1
        if _tavily_calls["count"] == 1:
            print("[TestFallback] Forcing Tavily to return empty on first call...")
            return []
        return original_tavily(query, max_results=max_results)

    search_module.wikipedia_search = patched_wikipedia
    search_module.tavily_search = patched_tavily

    # Also patch inside finance module since it imported tavily_search directly
    finance_module.tavily_search = patched_tavily

    print("[TestFallback] Patches applied: Wikipedia fail on call #1, Tavily empty on call #1")


def build_initial_state(company_name: str) -> CIState:
    return CIState(
        company_name=company_name,
        company_profile={"text": "", "sources": []},
        news={"text": "", "sources": []},
        financials={"text": "", "sources": [], "raw_numbers": {}},
        competitors=[],
        competitors_confirmed=False,
        brief_draft="",
        validation_flags=[],
        retry_counts={
            "company_profile": 0,
            "news": 0,
            "financial_analyst": 0,
            "synthesis": 0,
        },
        final_brief="",
        error_log=[],
    )


def main():
    parser = argparse.ArgumentParser(description="Competitive Intelligence Agent")
    parser.add_argument("--company", required=True, help="Company name to research")
    parser.add_argument(
        "--test-fallback",
        action="store_true",
        help="Enable fallback testing mode (forces Wikipedia/Tavily failures)",
    )
    args = parser.parse_args()

    company_name = args.company.strip()

    # Initialize logger first (so all subsequent logs go to the right file)
    logger = init_logger(company_name)
    logger.log(f"[Main] Starting Competitive Intelligence run for: {company_name}")

    if args.test_fallback:
        logger.log(f"[Main] Test-fallback mode enabled.")
        _apply_test_fallback_patches()

    initial_state = build_initial_state(company_name)

    graph = get_graph()

    logger.log(f"[Main] Running graph...")
    try:
        final_state = graph.invoke(initial_state)
    except Exception as e:
        logger.log(f"[Main] Graph execution error: {e}")
        raise

    final_brief = final_state.get("final_brief", "")

    if not final_brief:
        # Fallback: use brief_draft if final_brief somehow not set
        final_brief = final_state.get("brief_draft", "No brief generated.")
        logger.log("[Main] Warning: final_brief was empty, using brief_draft as fallback.")

    print("\n" + "=" * 70)
    print(f"COMPETITIVE INTELLIGENCE BRIEF: {company_name}")
    print("=" * 70)
    print(final_brief)
    print("=" * 70 + "\n")

    # Save to file
    output_filename = f"output_{company_name.replace(' ', '_')}.txt"
    try:
        with open(output_filename, "w", encoding="utf-8") as f:
            f.write(f"COMPETITIVE INTELLIGENCE BRIEF: {company_name}\n")
            f.write("=" * 70 + "\n\n")
            f.write(final_brief)
            f.write("\n\n" + "=" * 70 + "\n")
        logger.log(f"[Main] Brief saved to {output_filename}")
    except Exception as e:
        logger.log(f"[Main] Could not save output file: {e}")

    logger.log(f"[Main] Run complete.")
    logger.close()


if __name__ == "__main__":
    main()
