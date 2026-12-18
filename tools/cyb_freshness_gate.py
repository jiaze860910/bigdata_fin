"""Pure freshness-gate decision logic for the ChiNext workflow."""


def evaluate_freshness(status, china_now):
    """Return whether strategy refresh is allowed and the audit fields."""
    freshness = status.get("freshness_status")
    update_status = status.get("status")
    fresh = freshness == "current" and update_status in ("updated", "already_current")
    if fresh:
        phase = "current"
    elif china_now.hour < 18:
        phase = "awaiting_close"
    elif freshness == "stale":
        phase = "stale_after_close"
    else:
        phase = "calendar_or_source_unverified"
    return {
        "fresh": fresh,
        "freshness_gate": "passed" if fresh else "blocked",
        "strategy_refresh": "allowed" if fresh else "skipped_preserve_last_valid",
        "gate_phase": phase,
    }
