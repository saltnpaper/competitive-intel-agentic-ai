from graph.state import CIState
from graph.llm import llm_synthesis
from utils.logger import get_logger

logger = get_logger()


def run_synthesis(state: CIState) -> dict:
    logger.log(f"[Synthesis] Writing competitive intelligence brief...")

    company_name = state.get("company_name", "Unknown")
    profile = state.get("company_profile", {})
    news = state.get("news", {})
    financials = state.get("financials", {})
    competitors = state.get("competitors", [])
    validation_flags = state.get("validation_flags", [])

    profile_text = profile.get("text", "data unavailable")
    profile_sources = profile.get("sources", [])
    news_text = news.get("text", "no recent news found")
    news_sources = news.get("sources", [])
    fin_text = financials.get("text", "data unavailable")
    fin_sources = financials.get("sources", [])
    raw_numbers = financials.get("raw_numbers", {})
    competitors_str = "\n".join(f"- {c}" for c in competitors) if competitors else "Not identified"

    synthesis_flags = [f for f in validation_flags if f.startswith("SYNTHESIS:")]
    fix_instructions = ""
    if synthesis_flags:
        fix_instructions = (
            "\n\nPrevious draft had these issues that you MUST fix:\n"
            + "\n".join(f"- {f}" for f in synthesis_flags)
            + "\nFix them in this version.\n"
        )

    prompt = f"""You are a senior strategy analyst writing a competitive intelligence brief.
Write a structured brief with EXACTLY these 6 sections:

1. Company Overview (founding, HQ, size, business model)
2. Products & Services (main offerings, target customers, value proposition)
3. Financial Snapshot (revenue/ARR, growth rate, funding raised, valuation.
   If data is unavailable, state that clearly. Never fabricate numbers.)
4. Top 3 Competitors (for each: name, why they compete, one key differentiator)
5. Recent Developments (last 12 months: funding, launches, news)
6. Strategic Assessment (strengths, risks, market position)

Rules:
- Total length: 400-800 words
- Every factual claim must come from the provided source data
- If a number has no source, do not include it
- Write 'data unavailable' for missing financial data
- Include source URLs at the end of each section
{fix_instructions}

=== SOURCE DATA ===

COMPANY: {company_name}

COMPANY PROFILE:
{profile_text}
Sources: {', '.join(profile_sources) if profile_sources else 'none'}

FINANCIAL DATA:
{fin_text}
Raw Numbers: {raw_numbers}
Sources: {', '.join(fin_sources) if fin_sources else 'none'}

TOP COMPETITORS (confirmed):
{competitors_str}

RECENT NEWS:
{news_text}
Sources: {', '.join(news_sources) if news_sources else 'none'}
"""

    try:
        response = llm_synthesis.invoke(prompt)
        brief_text = response.content if hasattr(response, "content") else str(response)
        logger.log(f"[Synthesis] Draft complete.")
        return {
            "brief_draft": brief_text,
            "retry_counts": {},
            "error_log": [],
        }

    except Exception as e:
        error_msg = f"[Synthesis] Error: {e}"
        logger.log(error_msg)
        return {
            "brief_draft": "Brief generation failed. Please retry.",
            "retry_counts": {},
            "error_log": [error_msg],
        }
