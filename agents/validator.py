import re
from graph.state import CIState
from utils.logger import get_logger

logger = get_logger()

REQUIRED_SECTIONS = [
    "Company Overview",
    "Products & Services",
    "Financial Snapshot",
    "Top 3 Competitors",
    "Recent Developments",
    "Strategic Assessment",
]

URL_PATTERN = re.compile(r"https?://\S+")
NUMBER_PATTERN = re.compile(
    r"[~≈]?\s*(?:approximately|about|roughly)?\s*"
    r"[$€£¥]?[\d,]+(?:\.\d+)?\s*(?:trillion|billion|million|thousand|[TBMKtbmk])?\s*%?"
    r"|[$€£¥][\d,]+(?:\.\d+)?[TBMKtbmk]?"
    r"|\d+(?:\.\d+)?\s*(?:trillion|billion|million|thousand)\s*(?:dollars)?",
    re.IGNORECASE,
)

_SUFFIX_MAP = {
    "t": 1_000_000_000_000, "trillion": 1_000_000_000_000,
    "b": 1_000_000_000,     "billion":  1_000_000_000,
    "m": 1_000_000,         "million":  1_000_000,
    "k": 1_000,             "thousand": 1_000,
}


def _normalize_number(text: str) -> float | None:
    """
    Normalize a financial number string to a plain float.
    Handles: currency symbols, commas, suffix abbreviations (K/M/B/T and words),
    percentage signs, and approximate markers.
    Returns None if the string cannot be parsed as a number.
    """
    s = text.strip().lower()

    # Strip approximate markers
    s = re.sub(r"[~≈]", "", s)
    s = re.sub(r"\b(approximately|about|roughly)\b", "", s)

    # Strip currency symbols and percent
    s = re.sub(r"[$€£¥%]", "", s)

    # Strip commas
    s = s.replace(",", "")

    s = s.strip()

    # Match: numeric part + optional suffix
    m = re.match(
        r"^([\d]+(?:\.[\d]+)?)\s*(trillion|billion|million|thousand|[tbmk])?$",
        s,
    )
    if not m:
        return None

    value = float(m.group(1))
    suffix = m.group(2) or ""
    multiplier = _SUFFIX_MAP.get(suffix.lower(), 1)
    return value * multiplier


def run_validator(state: CIState) -> dict:
    logger.log(f"[Validator] Checking brief against raw data...")

    flags = []
    retry_counts = dict(state.get("retry_counts", {}))
    retry_counts.setdefault("synthesis", 0)

    brief = state.get("brief_draft", "")
    financials = state.get("financials", {})
    raw_numbers = financials.get("raw_numbers", {})
    fin_sources = financials.get("sources", [])

    # Split brief into sections once — used by CHECK 2 and CHECK 3
    sections_in_brief = _split_into_sections(brief)

    # CHECK 1 - Section completeness
    for section in REQUIRED_SECTIONS:
        if section.lower() not in brief.lower():
            flags.append(f"SYNTHESIS: missing section {section}")

    # CHECK 2 - Financial grounding (with normalization)
    # Only check numbers inside the Financial Snapshot section — numbers in
    # other sections (e.g. "$200M partnership" in Recent Developments) are
    # validated by source URL presence, not by raw_numbers grounding.
    fin_snapshot_text = sections_in_brief.get("Financial Snapshot", "")
    numbers_in_snapshot = NUMBER_PATTERN.findall(fin_snapshot_text)

    # Build normalized set of known values from raw_numbers.
    # tavily_extracted is a list of raw strings — expand it alongside scalar fields.
    _skip = {"data unavailable", "see sources", "public company (see market cap)"}
    raw_normalized: set[float] = set()
    for k, v in raw_numbers.items():
        if k == "tavily_extracted":
            # v is a list of number strings scraped directly from Tavily text
            for item in (v or []):
                n = _normalize_number(str(item))
                if n is not None:
                    raw_normalized.add(n)
        elif v and v not in _skip:
            n = _normalize_number(str(v))
            if n is not None:
                raw_normalized.add(n)

    # "yfinance" counts as a valid source identifier
    fin_source_text = " ".join(fin_sources) + " yfinance"

    for num in numbers_in_snapshot:
        clean_num = num.strip()

        # Skip bare 4-digit years
        if re.match(r"^\d{4}$", clean_num.replace(",", "")):
            continue

        # Skip "12 months" / "6 months" etc. — time period, not financial
        if re.search(r"\d+\s*m(?:onths?)\b", clean_num, re.IGNORECASE):
            continue

        # Must look like a financial figure to be worth checking
        if not re.search(r"[$€£¥%]|billion|million|thousand|[bBmMkKtT]", clean_num):
            continue

        norm = _normalize_number(clean_num)
        if norm is None:
            continue

        # Accept if normalized value matches any raw number (within 1% tolerance)
        found_in_raw = any(
            abs(norm - rv) <= max(1.0, 0.01 * rv)
            for rv in raw_normalized
        )

        # Accept if the raw numeric string appears anywhere in source text
        found_in_sources = clean_num.lower() in fin_source_text.lower()

        if not found_in_raw and not found_in_sources:
            flags.append(f"SYNTHESIS: number '{clean_num}' not found in source data")

    # CHECK 3 - Source URL or named source presence per section
    for section_name, section_content in sections_in_brief.items():
        if section_name == "preamble":
            continue
        urls_in_section = URL_PATTERN.findall(section_content)
        has_named_source = bool(re.search(r"\byfinance\b", section_content, re.IGNORECASE))
        if not urls_in_section and not has_named_source:
            flags.append(f"SYNTHESIS: section {section_name} has no source citation")

    # CHECK 4 - Worker data sanity
    revenue_str = raw_numbers.get("revenue", "")
    if revenue_str and revenue_str not in ("data unavailable", "see sources", "public company (see market cap)"):
        digits = re.findall(r"[\d]+", revenue_str.replace(",", ""))
        for d in digits:
            try:
                if float(d) > 1_000_000_000_000:
                    flags.append(f"WORKER:financial_analyst: suspicious revenue value {revenue_str}")
                    break
            except ValueError:
                pass

    employees_str = raw_numbers.get("employees", "")
    if employees_str and employees_str not in ("data unavailable", "see sources"):
        try:
            if int(employees_str.replace(",", "")) < 0:
                flags.append(f"WORKER:financial_analyst: suspicious employees value {employees_str}")
        except ValueError:
            pass

    # --- Routing logic ---
    if not flags:
        logger.log(f"[Validator] PASS. Brief is clean.")
        return {
            "validation_flags": [],
            "final_brief": brief,
            "retry_counts": retry_counts,
            "error_log": [],
            "_route": "end",
        }

    for f in flags:
        logger.log(f"[Validator] Flag: {f}")

    synthesis_flags = [f for f in flags if f.startswith("SYNTHESIS:")]
    worker_flags = [f for f in flags if f.startswith("WORKER:")]

    # Worker flags take priority
    if worker_flags:
        for wf in worker_flags:
            parts = wf.split(":", 2)
            if len(parts) >= 2:
                agent_name = parts[1].strip()
                retry_counts.setdefault(agent_name, 0)
                if retry_counts[agent_name] < 3:
                    retry_counts[agent_name] += 1
                    logger.log(
                        f"[Validator] WORKER hallucination detected in {agent_name}. "
                        f"Re-running that agent. Attempt {retry_counts[agent_name]}/3"
                    )
                    return {
                        "validation_flags": flags,
                        "retry_counts": retry_counts,
                        "error_log": [],
                        "_route": f"rerun_worker:{agent_name}",
                    }

    # Synthesis-only flags
    if synthesis_flags and not worker_flags:
        if retry_counts["synthesis"] < 3:
            retry_counts["synthesis"] += 1
            logger.log(
                f"[Validator] SYNTHESIS issues found. Routing back to Synthesis. "
                f"Attempt {retry_counts['synthesis']}/3"
            )
            return {
                "validation_flags": flags,
                "retry_counts": retry_counts,
                "error_log": [],
                "_route": "synthesis",
            }

    # Max retries — pass with disclaimer
    logger.log(f"[Validator] Max retries reached. Passing with disclaimer.")
    disclaimer = (
        "\n\n---\nNOTE: Some sections could not be fully verified. "
        "Treat flagged claims with caution.\nUnresolved flags:\n"
        + "\n".join(f"- {f}" for f in flags)
    )
    final = brief + disclaimer
    return {
        "validation_flags": flags,
        "final_brief": final,
        "brief_draft": final,
        "retry_counts": retry_counts,
        "error_log": [],
        "_route": "end",
    }


def _split_into_sections(brief: str) -> dict[str, str]:
    sections = {}
    current_section = "preamble"
    current_lines = []

    for line in brief.split("\n"):
        matched = False
        for section in REQUIRED_SECTIONS:
            if section.lower() in line.lower() and (
                line.strip().startswith("#")
                or re.match(r"^\d+[\.\)]\s*\*{0,2}", line.strip())
                or line.strip().startswith("**")
            ):
                if current_lines:
                    sections[current_section] = "\n".join(current_lines)
                current_section = section
                current_lines = [line]
                matched = True
                break
        if not matched:
            current_lines.append(line)

    if current_lines:
        sections[current_section] = "\n".join(current_lines)

    return sections
