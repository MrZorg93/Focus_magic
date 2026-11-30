from calendar import monthrange
from datetime import date, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Any

from app.models.focus import Focus, FocusLevel
from app.models.user import User


# noinspection PyClassHasNoInit
class AnalyticsService:

    @staticmethod
    async def get_calendar(
        db: AsyncSession,
        user_id: int,
        year: int,
        month: int,
        daily_budget_minutes: int = 90,
    ) -> dict[str, Any]:
        days_in_month = monthrange(year, month)[1]
        first_day = date(year, month, 1)
        last_day = date(year, month, days_in_month)

        # 0. Получаем бюджет пользователя из БД (если не передан явно)
        user_res = await db.execute(select(User.daily_budget_minutes).where(User.id == user_id))
        db_budget = user_res.scalar_one_or_none()
        budget = db_budget if db_budget is not None else daily_budget_minutes

        # 1. Загружаем все фокусы пользователя за выбранный месяц
        stmt = (
            select(Focus)
            .where(
                Focus.user_id == user_id,
                Focus.target_date >= first_day,
                Focus.target_date <= last_day,
            )
            .order_by(Focus.scheduled_hour.asc().nulls_last(), Focus.id.asc())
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

        # 3. Предзаполняем ВСЕ дни месяца по порядку
        daily: dict[date, dict[str, Any]] = {
            first_day + timedelta(days=offset): {
                "total": 0,
                "completed": 0,
                "completion_rate": 0,
                "duration_hours": 0.0,
                "planned_minutes": 0,
                "actual_minutes": 0,
                "items": [],
            }
            for offset in range(days_in_month)
        }

        for f in by_level[FocusLevel.DAY]:
            day_entry = daily[f.target_date]
            day_entry["total"] += 1
            day_entry["planned_minutes"] += f.planned_minutes or 60

            if f.is_completed:
                day_entry["completed"] += 1
            if f.duration_hours:
                day_entry["duration_hours"] += f.duration_hours
                day_entry["actual_minutes"] += round(f.duration_hours * 60)

            day_entry["items"].append({
                "id": f.id,
                "title": f.title,
                "is_completed": f.is_completed,
                "planned_minutes": f.planned_minutes or 60,
                "scheduled_hour": f.scheduled_hour,
            })

        # 4. Подсчитываем суточные и сводные метрики CJM (Экраны 07, 14, 16)
        planned_minutes_total = 0
        actual_minutes_total = 0
        active_days = 0
        within_budget_days = 0

        for stats in daily.values():
            stats["duration_hours"] = round(stats["duration_hours"], 2)
            if stats["total"] > 0:
                stats["completion_rate"] = round(stats["completed"] / stats["total"] * 100)
                active_days += 1
                if stats["planned_minutes"] <= budget:
                    within_budget_days += 1

            planned_minutes_total += stats["planned_minutes"]
            actual_minutes_total += stats["actual_minutes"]

        completed_day_focuses = [f for f in by_level[FocusLevel.DAY] if f.is_completed]
        if completed_day_focuses:
            total_logged_mins = sum(
                round((f.duration_hours or 0) * 60) or (f.planned_minutes or 60)
                for f in completed_day_focuses
            )
            avg_focus_minutes = round(total_logged_mins / len(completed_day_focuses))
        else:
            avg_focus_minutes = 0

        budget_adherence_rate = (
            round(within_budget_days / active_days * 100) if active_days > 0 else 100
        )

        return {
            "year": year,
            "month": month,
            "daily_budget_minutes": budget,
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
                # Новые сводные показатели для Экранов 14 и 16
                "planned_minutes_total": planned_minutes_total,
                "actual_minutes_total": actual_minutes_total,
                "avg_focus_minutes": avg_focus_minutes,
                "budget_adherence_rate": budget_adherence_rate,
            },
            "daily": daily,
        }
