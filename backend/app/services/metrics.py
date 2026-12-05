"""Approved core metrics only; no legacy repair or output writes."""
from ..schemas import Metric, Sample, Pagination, Page
from ..errors import APIError
from .policy import CORE_DEFINITION_VERSION


def count(metric_id, value, sample_count, sample_unit="matches", unit="count"):
    return Metric[float](metric_id=metric_id, value=value, unit=unit, status="available",
        reason_code=None, sample=Sample(unit=sample_unit, count=int(sample_count)),
        source_ids=["analytics"], definition_version=CORE_DEFINITION_VERSION)


def ratio(metric_id, numerator, denominator, *, scale=1, unit, minimum=0,
          sample_unit="legal_balls", blocked=False, sample_count=None):
    population = denominator if sample_count is None else sample_count
    status = ("withheld" if blocked else "undefined" if denominator == 0 else
              "insufficient_sample" if population < minimum else "available")
    reason = {"withheld": "M03_REQUIRES_SEPARATE_VERIFICATION", "undefined": "ZERO_DENOMINATOR",
              "insufficient_sample": "MINIMUM_SAMPLE_NOT_MET"}.get(status)
    return Metric[float](metric_id=metric_id, value=round(numerator / denominator * scale, 2) if status == "available" else None,
        unit=unit, status=status, reason_code=reason,
        sample=Sample(unit=sample_unit, count=int(population), minimum=minimum or None),
        numerator=None if blocked else numerator, denominator=None if blocked else denominator,
        source_ids=["analytics"], definition_version=CORE_DEFINITION_VERSION)


def paginate(rows, query):
    if query.view == "qualified_rate":
        rows = [r for r in rows if getattr(r.metrics, query.sort).status == "available"]
    available, missing = [], []
    for row in rows:
        metric = getattr(row.metrics, query.sort)
        (available if metric.value is not None and metric.status == "available" else missing).append(row)
    available.sort(key=lambda r: r.player.person_id)
    available.sort(key=lambda r: getattr(r.metrics, query.sort).value, reverse=query.order == "desc")
    missing.sort(key=lambda r: r.player.person_id)
    ordered = available + missing
    total = len(ordered)
    pages = (total + query.page_size - 1) // query.page_size
    start = (query.page - 1) * query.page_size
    return Page(items=ordered[start:start+query.page_size], pagination=Pagination(
        page=query.page, page_size=query.page_size, total_items=total, total_pages=pages,
        has_next=query.page < pages, has_previous=bool(total and query.page > 1)))
