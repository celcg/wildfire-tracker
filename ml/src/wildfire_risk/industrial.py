"""Apply an attribution or recurrence exclusion catalogue to FIRMS IDs."""

from datetime import datetime

import pandas as pd


REVIEW_COLUMNS = ("detection_id", "status", "evidence_ref", "available_at")
EXCLUDED_STATUSES = {"industrial_supported", "thermal_rule_excluded"}
REVIEW_STATUSES = EXCLUDED_STATUSES | {"vegetation_supported", "uncertain"}


def industrial_detection_ids(
    reviews: pd.DataFrame, *, as_of: datetime
) -> frozenset[str]:
    """Select exclusions whose evidence was available by the cutoff.

    The reviewed catalogue contains one attribution per detection per version.
    Candidate generation and the decision to corroborate a site happen upstream.
    """
    cutoff = pd.Timestamp(as_of)
    if pd.isna(cutoff) or cutoff.tzinfo is None:
        raise ValueError("The industrial policy cutoff must have a timezone")
    if missing := set(REVIEW_COLUMNS) - set(reviews.columns):
        raise ValueError(f"Industrial review is missing columns: {sorted(missing)}")

    exclusions = set()
    seen = set()
    for detection_id, status, evidence_ref, available_at in reviews.loc[
        :, list(REVIEW_COLUMNS)
    ].itertuples(index=False, name=None):
        if not isinstance(detection_id, str) or not detection_id.strip():
            raise ValueError("A reviewed detection must have an ID")
        if detection_id in seen:
            raise ValueError("Industrial review detection IDs must be unique")
        seen.add(detection_id)
        if not isinstance(status, str) or status not in REVIEW_STATUSES:
            raise ValueError("Invalid industrial review status")
        if not isinstance(evidence_ref, str) or not evidence_ref.strip():
            raise ValueError("A reviewed detection must cite evidence")
        timestamp = pd.Timestamp(available_at)
        if pd.isna(timestamp) or timestamp.tzinfo is None:
            raise ValueError("Industrial evidence availability must have a timezone")
        if status in EXCLUDED_STATUSES and timestamp <= cutoff:
            exclusions.add(detection_id)
    return frozenset(exclusions)
