from calendar import monthrange
from datetime import date, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Any

from app.models.focus import Focus, FocusLevel


# noinspection PyClassHasNoInit
class AnalyticsService:

    @staticmethod
    async def get_calendar(
            db: AsyncSession, user_id: int, year: int, month: int
    ) -> dict[str, Any]:
        days_in_month = monthrange(year, month)[1]
        first_day = date(year, month, 1)
        last_day = date(year, month, days_in_month)

        # 1. Загружаем все фокусы пользователя за выбранный месяц
        stmt = select(Focus).where(
            Focus.user_id == user_id,
            Focus.target_date >= first_day,
            Focus.target_date <= last_day,
            )
        result = await db.execute(stmt)
        focuses = list(result.scalars().all())

        # 2. Группируем по уровням
        by_level: dict[FocusLevel, list[Focus]] = {
            FocusLevel.MONTH: [],
            FocusLevel.WEEK: [],
            FocusLevel.DAY: [],
        }
        for f in focuses:
            by_level[f.level].append(f)

        def level_stats(items: list[Focus]) -> tuple[int, int, int]:
            total = len(items)
            completed = sum(1 for i in items if i.is_completed)
            rate = round(completed / total * 100) if total else 0
            return completed, total, rate

        m_comp, m_tot, m_rate = level_stats(by_level[FocusLevel.MONTH])
        w_comp, w_tot, w_rate = level_stats(by_level[FocusLevel.WEEK])
        d_comp, d_tot, d_rate = level_stats(by_level[FocusLevel.DAY])

        # 3. Предзаполняем ВСЕ дни месяца по порядку, чтобы сетка календаря была полной
        daily: dict[date, dict[str, Any]] = {
            first_day + timedelta(days=offset): {
                "total": 0,
                "completed": 0,
                "completion_rate": 0,
                "duration_hours": 0.0,
            }
            for offset in range(days_in_month)
        }

        for f in by_level[FocusLevel.DAY]:
            day_entry = daily[f.target_date]
            day_entry["total"] += 1
            if f.is_completed:
                day_entry["completed"] += 1
            if f.duration_hours:
                day_entry["duration_hours"] += f.duration_hours

        for stats in daily.values():
            stats["duration_hours"] = round(stats["duration_hours"], 2)
            if stats["total"] > 0:
                stats["completion_rate"] = round(
                    stats["completed"] / stats["total"] * 100
                )

        return {
            "year": year,
            "month": month,
            "summary": {
                "month_completed": m_comp,
                "month_total": m_tot,
                "month_completion_rate": m_rate,
                "week_completed": w_comp,
                "week_total": w_tot,
                "week_completion_rate": w_rate,
                "day_completed": d_comp,
                "day_total": d_tot,
                "day_completion_rate": d_rate,
            },
            "daily": daily,
        }
