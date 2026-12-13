"""Pure dependency evaluation; callers supply independently validated evidence."""
from enum import Enum

class Status(str, Enum):
    VALIDATED = "validated"
    MISSING = "missing"
    STALE = "stale"
    CONFLICTING = "conflicting"
    RESTRICTED = "restricted"
    NOT_APPLICABLE = "not_applicable"

DEPENDENCIES = {
    "cagr": ("nav_history",),
    "rolling_returns": ("nav_history",),
    "volatility": ("nav_history",),
    "maximum_drawdown": ("nav_history",),
    "var": ("nav_history",),
    "beta": ("nav_history", "benchmark_mapping", "benchmark_tri"),
    "jensen_alpha": ("nav_history", "benchmark_mapping", "benchmark_tri", "risk_free_history"),
    "sharpe": ("nav_history", "risk_free_history"),
    "sortino": ("nav_history", "target_return"),
    "tracking_error": ("nav_history", "benchmark_mapping", "benchmark_tri"),
    "information_ratio": ("nav_history", "benchmark_mapping", "benchmark_tri"),
    "weighted_overlap": ("fund_holdings", "comparison_holdings"),
    "active_share": ("fund_holdings", "benchmark_holdings"),
    "sector_exposure": ("fund_holdings", "sector_classification"),
    "market_cap_exposure": ("fund_holdings", "market_cap_classification"),
    "expense_trend": ("ter_history",),
    "aum_growth": ("aum_history",),
    "estimated_flows": ("aum_history", "nav_history"),
    "manager_returns": ("manager_history", "nav_history"),
    "real_return": ("nav_history", "inflation_history"),
    "debt_duration": ("bond_cashflows", "bond_yields"),
    "credit_exposure": ("fund_holdings", "credit_ratings"),
    "stock_attribution": ("historical_holdings", "stock_total_returns"),
}

def evaluate(evidence):
    """Report dependency readiness, not numerical correctness or publication rights.

    Validated means sufficient history, alignment and quality for the intended
    calculation window. Restricted evidence must not be marked validated for
    public use. Investor-specific cash flows are intentionally excluded.
    """
    result = {}
    for metric, required in DEPENDENCIES.items():
        states = {}
        for key in required:
            raw = evidence.get(key, Status.MISSING)
            try:
                states[key] = Status(raw).value
            except (ValueError, TypeError):
                states[key] = Status.MISSING.value
        blockers = {k: v for k, v in states.items() if v != Status.VALIDATED.value}
        result[metric] = {
            "ready": not blockers,
            "dependencies": states,
            "blockers": blockers,
        }
    return result
