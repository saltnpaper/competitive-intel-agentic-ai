import operator
from typing import TypedDict, Annotated


def _merge_dicts(a: dict, b: dict) -> dict:
    """Merge two dicts; b's values win on conflict."""
    return {**a, **b}


def _keep_last(a, b):
    return b


class CIState(TypedDict):
    company_name: str
    company_profile: dict          # keys: text (str), sources (list of URLs)
    news: dict                     # keys: text (str), sources (list of URLs)
    financials: dict               # keys: text (str), sources (list of URLs), raw_numbers (dict)
    competitors: list              # list of str, populated by financial analyst
    competitors_confirmed: bool
    brief_draft: str
    # Annotated fields support fan-in merging from parallel nodes
    validation_flags: Annotated[list, operator.add]   # each flag is a string
    retry_counts: Annotated[dict, _merge_dicts]        # keys: company_profile, news, financial_analyst, synthesis
    final_brief: str
    error_log: Annotated[list, operator.add]           # list of error strings
    _route: str                                        # internal routing signal from validator
