"""Dashboard statistics endpoint modeled after Apache DolphinScheduler."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..deps import AppState, AuthContext, get_app_state, require_admin, serialize_run

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


def _resolve_window(
    *,
    range_key: str,
    start_date: str | None,
    end_date: str | None,
    timezone: str,
) -> tuple[datetime, datetime, str]:
    zone = ZoneInfo(timezone)
    today_local = datetime.now(UTC).astimezone(zone).date()

    if start_date and end_date:
        try:
            start_d = date.fromisoformat(start_date)
            end_d = date.fromisoformat(end_date)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="日期格式必须为 YYYY-MM-DD",
            ) from exc
        if start_d > end_d:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="开始日期不能晚于结束日期",
            )
        if (end_d - start_d).days > 180:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="自定义查询区间不能超过 180 天",
            )
        effective_range = "custom"
    else:
        days_map = {"today": 1, "7d": 7, "14d": 14, "30d": 30}
        if range_key not in days_map:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="range 仅支持 today、7d、14d、30d",
            )
        span = days_map[range_key]
        end_d = today_local
        start_d = today_local - timedelta(days=span - 1)
        effective_range = range_key

    start_utc = datetime.combine(start_d, time.min, tzinfo=zone).astimezone(UTC)
    end_utc = datetime.combine(end_d, time.max, tzinfo=zone).astimezone(UTC)
    return start_utc, end_utc, effective_range


@router.get("/overview")
def dashboard_overview(
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
    range_key: str = Query(default="7d", alias="range"),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
) -> dict[str, object]:
    settings = state.repo.get_settings()
    start_utc, end_utc, effective_range = _resolve_window(
        range_key=range_key,
        start_date=start_date,
        end_date=end_date,
        timezone=settings.timezone,
    )
    stats = state.repo.get_dashboard_stats(
        start_utc=start_utc,
        end_utc=end_utc,
        timezone=settings.timezone,
    )
    zone = ZoneInfo(settings.timezone)
    return {
        "range": effective_range,
        "timezone": settings.timezone,
        "start_date": start_utc.astimezone(zone).date().isoformat(),
        "end_date": end_utc.astimezone(zone).date().isoformat(),
        "scheduler": state.scheduler.get_status_snapshot(),
        "kpis": stats["kpis"],
        "workflow_state_stats": stats["workflow_state_stats"],
        "step_state_stats": stats["step_state_stats"],
        "daily_series": stats["daily_series"],
        "definition_by_account": stats["definition_by_account"],
        "workflow_run_ranking": stats["workflow_run_ranking"],
        "upcoming_schedules": state.scheduler.get_upcoming_schedules(hours=24, limit=12),
        "recent_runs": [serialize_run(item) for item in stats["recent_runs"]],
        "account_health": [
            {
                "id": acc.id,
                "display_name": acc.display_name or acc.id,
                "identity_label": acc.identity_label,
                "session_status": acc.session_status,
                "last_verified_at": acc.last_verified_at.isoformat()
                if acc.last_verified_at
                else None,
            }
            for acc in stats["account_health"]
        ],
    }
