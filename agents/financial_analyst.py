import re
from graph.state import CIState
from graph.llm import llm
from tools.search import tavily_search
from tools.finance import get_financials
from utils.logger import get_logger

logger = get_logger()


def _extract_keywords(text: str, max_words: int = 8) -> str:
    if not text or text == "data unavailable":
        return ""
    stop = {"the", "a", "an", "and", "or", "for", "to", "of", "in", "is", "are",
            "its", "it", "their", "with", "as", "by", "on", "at", "from", "not"}
    words = re.findall(r"[A-Za-z]+", text)
    keywords = [w for w in words if w.lower() not in stop and len(w) > 3]
    return " ".join(keywords[:max_words])


_NUMBER_RE = re.compile(
    r"\$[\d,]+(?:\.\d+)?\s*(?:trillion|billion|million|thousand|[TBMKtbmk])?"
    r"|\b\d[\d,]*(?:\.\d+)?\s*(?:trillion|billion|million|thousand)\b"
    r"|\b\d[\d,]+\b"           # bare numbers with commas (e.g. 30,000)
    r"|\b\d+(?:\.\d+)?%",      # percentages
    re.IGNORECASE,
)


def _extract_numbers_from_text(text: str) -> list[str]:
    """Return deduplicated list of financial number strings found in text."""
    return list(dict.fromkeys(m.strip() for m in _NUMBER_RE.findall(text)))


def run_financial_analyst(state: CIState) -> dict:
    company_name = state["company_name"]
    logger.log(f"[FinancialAnalyst] Starting financial and competitor analysis...")

    current_retries = state.get("retry_counts", {}).get("financial_analyst", 0)
    errors = []

    for attempt in range(3):
        try:
            fin_data = get_financials(company_name)
            data_source = fin_data.get("data_source", "unavailable")

            raw_numbers = {
                "revenue": fin_data.get("revenue", "data unavailable"),
                "growth_rate": fin_data.get("growth_rate", "data unavailable"),
                "funding": fin_data.get("funding", "data unavailable"),
                "valuation": fin_data.get("valuation", "data unavailable"),
                "employees": fin_data.get("employees", "data unavailable"),
            }

            fin_sources = []
            if data_source == "tavily_fallback":
                raw_text = fin_data.get("_raw_text", "")
                fin_sources = fin_data.get("_sources", [])
                # Extract numbers from raw Tavily text so the validator can
                # ground them without needing a raw_numbers dict from yfinance.
                raw_numbers["tavily_extracted"] = _extract_numbers_from_text(raw_text)
                fin_prompt = f"""You are a financial analyst. Extract key financial metrics for {company_name}
from the following sources. Report only numbers that are explicitly stated.
Write 'data unavailable' for anything not found. Never fabricate numbers.

Sources:
{raw_text[:4000]}
"""
                fin_response = llm.invoke(fin_prompt)
                financials_text = fin_response.content if hasattr(fin_response, "content") else str(fin_response)
            else:
                financials_text = (
                    f"Revenue: {raw_numbers['revenue']}\n"
                    f"Growth Rate: {raw_numbers['growth_rate']}\n"
                    f"Funding: {raw_numbers['funding']}\n"
                    f"Valuation: {raw_numbers['valuation']}\n"
                    f"Employees: {raw_numbers['employees']}\n"
                    f"Data Source: {data_source}"
                )

            # Competitor identification
            profile_text = state.get("company_profile", {}).get("text", "")
            value_prop_keywords = _extract_keywords(profile_text, max_words=8)

            competitor_query = (
                f"{company_name} competitors alternative {value_prop_keywords} 2024 2025"
                if value_prop_keywords
                else f"{company_name} top competitors 2024 2025"
            )

            comp_results = tavily_search(competitor_query, max_results=6)
            comp_sources = [r["url"] for r in comp_results if r.get("url")]
            comp_text = ""
            for r in comp_results:
                comp_text += f"\nTitle: {r['title']}\nURL: {r['url']}\nContent: {r['content']}\n"

            comp_prompt = f"""You are a competitive analyst. Based on what {company_name} does and who it serves,
identify the top 3 direct competitors.

Company profile context:
{profile_text[:2000]}

Competitor research sources:
{comp_text[:4000]}

For each competitor provide:
1. Competitor name
2. Why they compete (same product/service/customer segment - be specific)
3. One key differentiator (what they do differently or better)

Only include companies competing on the same product and customer segment.
Do not include tangentially related companies.
Format as a numbered list.
"""
            comp_response = llm.invoke(comp_prompt)
            competitors_text = comp_response.content if hasattr(comp_response, "content") else str(comp_response)

            competitors = _parse_competitor_names(competitors_text)
            all_sources = list(set(fin_sources + comp_sources))

            logger.log(f"[FinancialAnalyst] Done. Identified competitors: {competitors}")
            return {
                "financials": {
                    "text": financials_text + "\n\n--- Competitor Analysis ---\n" + competitors_text,
                    "sources": all_sources,
                    "raw_numbers": raw_numbers,
                },
                "competitors": competitors,
                "retry_counts": {"financial_analyst": attempt},
                "error_log": errors,
            }

        except Exception as e:
            err = f"[FinancialAnalyst] Attempt {attempt + 1} failed: {e}"
            logger.log(err)
            errors.append(err)

    logger.log(f"[FinancialAnalyst] All retries exhausted. Storing disclaimer.")
    return {
        "financials": {
            "text": "Financial data unavailable after multiple attempts.",
            "sources": [],
            "raw_numbers": {},
        },
        "competitors": [],
        "retry_counts": {"financial_analyst": 3},
        "error_log": errors,
    }


def _parse_competitor_names(text: str) -> list[str]:
    competitors = []
    lines = text.split("\n")
    for line in lines:
        line = line.strip()
        if re.match(r"^\d+[\.\)]\s+", line):
            name_part = re.sub(r"^\d+[\.\)]\s+", "", line)
            name_part = re.split(r"[-–:]", name_part)[0].strip()
            name_part = re.sub(r"[*_`]", "", name_part).strip()
            if name_part and len(name_part) < 60:
                competitors.append(name_part)
    return competitors[:3]
