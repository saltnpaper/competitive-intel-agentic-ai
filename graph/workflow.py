from langgraph.graph import StateGraph, END, START

from graph.state import CIState
from agents.company_profile import run_company_profile
from agents.news import run_news
from agents.financial_analyst import run_financial_analyst
from agents.synthesis import run_synthesis
from agents.validator import run_validator
from utils.logger import get_logger

logger = get_logger()


# ---------------------------------------------------------------------------
# HITL node — returns partial state
# ---------------------------------------------------------------------------

def hitl_node(state: CIState) -> dict:
    company_name = state.get("company_name", "Unknown")
    competitors = state.get("competitors", [])

    print("\n=== HUMAN REVIEW REQUIRED ===")
    print(f"Company: {company_name}")
    print(f"Identified competitors: {competitors}")
    answer = input("Are these competitors valid? (y/n/edit): ").strip().lower()

    if answer == "y":
        return {"competitors_confirmed": True}

    print("Please enter correct competitors (comma separated): ")
    raw = input("> ").strip()
    new_competitors = [c.strip() for c in raw.split(",") if c.strip()]
    logger.log(f"[HITL] Competitors updated to: {new_competitors}")
    return {"competitors": new_competitors, "competitors_confirmed": True}


# ---------------------------------------------------------------------------
# Merge node — no-op fan-in point
# ---------------------------------------------------------------------------

def merge_parallel(state: CIState) -> dict:
    """No-op: LangGraph already merged state from both parallel branches."""
    return {}


# ---------------------------------------------------------------------------
# Conditional router for validator output
# ---------------------------------------------------------------------------

def route_after_validator(state: CIState) -> str:
    route = state.get("_route", "end")
    if route == "synthesis":
        return "synthesis"
    if isinstance(route, str) and route.startswith("rerun_worker:"):
        agent = route.split(":", 1)[1]
        return f"rerun_{agent}"
    return "end"


# ---------------------------------------------------------------------------
# Build the graph
# ---------------------------------------------------------------------------

def build_graph():
    graph = StateGraph(CIState)

    graph.add_node("company_profile_node", run_company_profile)
    graph.add_node("news_node", run_news)
    graph.add_node("merge_node", merge_parallel)
    graph.add_node("financial_analyst_node", run_financial_analyst)
    graph.add_node("hitl_node", hitl_node)
    graph.add_node("synthesis_node", run_synthesis)
    graph.add_node("validator_node", run_validator)

    # Phase 1: parallel dispatch from START
    graph.add_edge(START, "company_profile_node")
    graph.add_edge(START, "news_node")

    # Fan-in both parallel nodes to merge_node
    graph.add_edge("company_profile_node", "merge_node")
    graph.add_edge("news_node", "merge_node")

    # Phase 2: sequential chain
    graph.add_edge("merge_node", "financial_analyst_node")
    graph.add_edge("financial_analyst_node", "hitl_node")
    graph.add_edge("hitl_node", "synthesis_node")
    graph.add_edge("synthesis_node", "validator_node")

    # Validator conditional routing
    graph.add_conditional_edges(
        "validator_node",
        route_after_validator,
        {
            "synthesis": "synthesis_node",
            "rerun_financial_analyst": "financial_analyst_node",
            "rerun_company_profile": "company_profile_node",
            "rerun_news": "news_node",
            "end": END,
        },
    )

    return graph.compile()


compiled_graph = None


def get_graph():
    global compiled_graph
    if compiled_graph is None:
        compiled_graph = build_graph()
    return compiled_graph
