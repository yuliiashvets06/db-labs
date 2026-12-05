"""ЛР3. Варіант 12. БД «Першість країни з футболу» на SQLAlchemy ORM.

Запуск:  python main.py
1) створює таблиці за ORM-моделями (попередні дані видаляються);
2) заповнює БД тестовими даними;
3) виконує 7 запитів з варіанта й виводить результати в консоль;
4) демонструє зміну складу команд і перенесення матчу.
"""
import sys
from datetime import date

from sqlalchemy.orm import Session

import queries as q
import rules  # noqa: F401  — реєструє правила предметної області (подія before_flush)
from changes import run_changes
from db import engine
from seed import populate, recreate_schema


def print_table(title: str, headers: list, rows: list) -> None:
    print(f"\n{title}")
    rows = [[str(v) for v in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h)
              for i, h in enumerate(headers)]
    line = "+".join("-" * (w + 2) for w in widths)
    print(" " + " | ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print(line)
    for r in rows:
        print(" " + " | ".join(v.ljust(w) for v, w in zip(r, widths)))
    if not rows:
        print(" (немає даних)")


def run_queries(session: Session) -> None:
    print("=" * 70)
    print("ЗАПИТИ ДО БД «ПЕРШІСТЬ КРАЇНИ З ФУТБОЛУ» (ВАРІАНТ 12) ЧЕРЕЗ ORM")
    print("=" * 70)

    print_table("1. Дати змагань команди «Шахтар», її противники та рахунок:",
                ["Дата", "Де", "Противник", "Стадіон", "Рахунок"],
                q.team_schedule(session, "Шахтар"))

    print_table("2. Гравці матчу, що проходив 2026-08-15 у місті Київ:",
                ["Команда", "Номер", "Прізвище", "Ім'я"],
                q.match_participants(session, date(2026, 8, 15), "Київ"))

    print_table("3. Ціна квитка на матч «Динамо» – «Шахтар»:",
                ["Дата", "Господар", "Гість", "Стадіон", "Місткість", "Ціна, грн"],
                q.ticket_price(session, "Динамо", "Шахтар"))

    print_table("4. Найкращий бомбардир турніру:",
                ["Гравець", "Команда", "Голів"],
                q.top_scorers(session))

    print_table("5. Команди з найкращою та найгіршою різницею м'ячів:",
                ["Різниця", "Команда", "Забито", "Пропущено", "Різниця м'ячів"],
                q.best_and_worst_goal_diff(session))

    print_table("6. Наймолодший учасник турніру:",
                ["Гравець", "Команда", "Дата народження", "Вік"],
                q.youngest_participants(session))

    print_table("7. Команди, які зайняли призові місця:",
                ["Місце", "Команда", "Ігор", "Очки", "Різниця м'ячів"],
                q.prize_winners(session))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(f"База даних: {engine.url.render_as_string(hide_password=True)}")

    recreate_schema(engine)
    with Session(engine) as session:
        populate(session)
        print("Таблиці створено, тестові дані додано через ORM.\n")
        run_queries(session)

        print("\n" + "=" * 70)
        print("ЗМІНИ ДАНИХ ОРГАНІЗАТОРАМИ")
        print("=" * 70)
        for line in run_changes(session):
            print(" " + line)


if __name__ == "__main__":
    main()
