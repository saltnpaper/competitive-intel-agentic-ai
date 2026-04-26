from tools.search import tavily_search


def get_financials(company_name: str) -> dict:
    """
    Fetch financial data for a company.
    Tries yfinance first, falls back to Tavily, then returns unavailable.
    Never fabricates numbers.
    """
    result = _try_yfinance(company_name)
    if result:
        return result

    print(f"[FinancialAnalyst] yfinance returned no data (private company or ticker not found). Falling back to Tavily search...")
    result = _try_tavily_financials(company_name)
    if result:
        return result

    return {
        "revenue": "data unavailable",
        "growth_rate": "data unavailable",
        "funding": "data unavailable",
        "valuation": "data unavailable",
        "employees": "data unavailable",
        "data_source": "unavailable",
    }


def _ticker_identity_matches(info: dict, company_name: str) -> bool:
    """
    Return True if longName or shortName contains company_name as a
    case-insensitive substring.
    """
    needle = company_name.lower().strip()
    long_name = (info.get("longName") or "").lower()
    short_name = (info.get("shortName") or "").lower()
    return needle in long_name or needle in short_name


def _try_yfinance(company_name: str) -> dict | None:
    """
    Attempt to retrieve financials via yfinance ticker lookup.
    Includes a strict ticker identity validation gate — discards data
    if the returned company name does not match the queried name.
    """
    try:
        import yfinance as yf

        ticker_candidates = _guess_ticker(company_name)
        for ticker_sym in ticker_candidates:
            try:
                ticker = yf.Ticker(ticker_sym)
                info = ticker.info
                if not info or (
                    info.get("regularMarketPrice") is None
                    and info.get("totalRevenue") is None
                ):
                    continue

                # --- Identity validation gate ---
                long_name = info.get("longName") or info.get("shortName") or ticker_sym
                if not _ticker_identity_matches(info, company_name):
                    print(
                        f"[FinancialAnalyst] yfinance ticker mismatch: queried "
                        f"'{company_name}' but got '{long_name}'. "
                        f"Discarding. Falling back to Tavily."
                    )
                    continue  # try next candidate or fall through to Tavily

                revenue = info.get("totalRevenue")
                employees = info.get("fullTimeEmployees")
                market_cap = info.get("marketCap")
                revenue_growth = info.get("revenueGrowth")

                # Require at least revenue or market cap
                if revenue is None and market_cap is None:
                    continue

                print(
                    f"[FinancialAnalyst] yfinance ticker identity confirmed: "
                    f"'{long_name}' matches '{company_name}'"
                )
                return {
                    "revenue": f"${revenue:,.0f}" if revenue else "data unavailable",
                    "growth_rate": f"{revenue_growth * 100:.1f}%" if revenue_growth else "data unavailable",
                    "funding": "public company (see market cap)",
                    "valuation": f"${market_cap:,.0f}" if market_cap else "data unavailable",
                    "employees": str(employees) if employees else "data unavailable",
                    "data_source": "yfinance",
                }
            except Exception:
                continue
        return None
    except Exception as e:
        print(f"[Finance] yfinance error: {e}")
        return None


def _try_tavily_financials(company_name: str) -> dict | None:
    """Attempt to retrieve financials via Tavily search."""
    try:
        query = (
            f"{company_name} revenue ARR funding raised valuation 2024 2025 "
            f"site:crunchbase.com OR site:techcrunch.com OR site:forbes.com"
        )
        results = tavily_search(query, max_results=5)
        if not results:
            return None

        combined_text = " ".join(r.get("content", "") for r in results)
        sources = [r.get("url", "") for r in results if r.get("url")]

        if not combined_text.strip():
            return None

        return {
            "revenue": "see sources",
            "growth_rate": "see sources",
            "funding": "see sources",
            "valuation": "see sources",
            "employees": "see sources",
            "data_source": "tavily_fallback",
            "_raw_text": combined_text[:4000],
            "_sources": sources,
        }
    except Exception as e:
        print(f"[Finance] Tavily financials error: {e}")
        return None


def _guess_ticker(company_name: str) -> list[str]:
    """Generate candidate ticker symbols from company name."""
    name = company_name.upper().strip()
    words = name.split()
    candidates = []

    # Try exact acronym
    candidates.append("".join(w[0] for w in words if w))

    # Try first word
    if words:
        candidates.append(words[0][:4])

    # Try known mappings
    known = {
        "SNOWFLAKE": "SNOW",
        "DATABRICKS": None,  # private
        "OPENAI": None,       # private
        "STRIPE": None,       # private
        "MICROSOFT": "MSFT",
        "GOOGLE": "GOOGL",
        "ALPHABET": "GOOGL",
        "AMAZON": "AMZN",
        "APPLE": "AAPL",
        "META": "META",
        "NETFLIX": "NFLX",
        "SALESFORCE": "CRM",
        "ORACLE": "ORCL",
        "SAP": "SAP",
        "WORKDAY": "WDAY",
        "SERVICENOW": "NOW",
        "PALANTIR": "PLTR",
        "DATADOG": "DDOG",
        "MONGODB": "MDB",
        "CONFLUENT": "CFLT",
        "DBTLABS": None,
        "FIVETRAN": None,
    }
    mapped = known.get(name.upper())
    if mapped:
        candidates.insert(0, mapped)

    return [c for c in candidates if c]
