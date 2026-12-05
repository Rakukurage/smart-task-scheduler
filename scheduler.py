#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能任務排程器 (Smart Task Scheduler)
根據難易度、時間、個人/小組、截止日期自動產生較好的時間表
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, date
from typing import List, Optional
import math


@dataclass
class Task:
    name: str
    hours: float
    difficulty: int          # 1~5
    is_group: bool
    deadline: Optional[date] = None
    notes: str = ""
    priority_score: float = field(default=0.0, init=False)

    def calculate_priority(self, today: date) -> float:
        """計算優先分數（越高越應該先做）"""
        score = 0.0

        # 1. 截止日期緊迫度（最重要）
        if self.deadline:
            days_left = (self.deadline - today).days
            if days_left < 0:
                score += 1000          # 已過期，最高優先
            elif days_left == 0:
                score += 800
            elif days_left <= 2:
                score += 500
            elif days_left <= 5:
                score += 300
            elif days_left <= 10:
                score += 150
            else:
                score += max(0, 100 - days_left)
        else:
            score += 50               # 沒有截止日期給中等分數

        # 2. 難易度：高難度任務需要較多專注力，建議早點排
        score += self.difficulty * 25

        # 3. 時間長度：長時間任務優先排，避免被切碎
        score += min(self.hours * 8, 80)

        # 4. 小組任務需要協調，稍微提高優先級並建議預留緩衝
        if self.is_group:
            score += 40

        self.priority_score = score
        return score


def get_int(prompt: str, min_val: int = 1, max_val: int = 100) -> int:
    while True:
        try:
            val = int(input(prompt).strip())
            if min_val <= val <= max_val:
                return val
            print(f"請輸入 {min_val} ~ {max_val} 之間的數字")
        except ValueError:
            print("請輸入有效數字")


def get_float(prompt: str, min_val: float = 0.5, max_val: float = 100) -> float:
    while True:
        try:
            val = float(input(prompt).strip())
            if min_val <= val <= max_val:
                return val
            print(f"請輸入 {min_val} ~ {max_val} 之間的數字")
        except ValueError:
            print("請輸入有效數字")


def get_yes_no(prompt: str) -> bool:
    while True:
        ans = input(prompt + " (y/n): ").strip().lower()
        if ans in ("y", "yes", "是", "好"):
            return True
        if ans in ("n", "no", "否", "不"):
            return False
        print("請輸入 y 或 n")


def parse_date(prompt: str) -> Optional[date]:
    print(prompt)
    print("  格式範例：2026-12-15  或直接按 Enter 表示無截止日期")
    while True:
        s = input("  截止日期：").strip()
        if not s:
            return None
        try:
            return datetime.strptime(s, "%Y-%m-%d").date()
        except ValueError:
            print("  格式錯誤，請用 YYYY-MM-DD")


def collect_tasks() -> List[Task]:
    print("\n" + "=" * 50)
    print("  智能任務排程器")
    print("=" * 50)

    n = get_int("\n請問你現在有多少個任務需要排程？ ", 1, 50)
    tasks = []

    for i in range(1, n + 1):
        print(f"\n--- 任務 {i}/{n} ---")
        name = input("任務名稱：").strip() or f"任務{i}"

        hours = get_float("預估需要多少小時？ ", 0.5, 80)
        difficulty = get_int("難易度 (1=很簡單 ~ 5=非常困難)：", 1, 5)
        is_group = get_yes_no("這是小組任務嗎？")
        deadline = parse_date("截止日期（可選）")
        notes = input("備註（可選，直接 Enter 跳過）：").strip()

        task = Task(
            name=name,
            hours=hours,
            difficulty=difficulty,
            is_group=is_group,
            deadline=deadline,
            notes=notes
        )
        tasks.append(task)

    return tasks


def suggest_schedule(tasks: List[Task], daily_hours: float = 6.0, start_date: Optional[date] = None):
    """簡單但實用的排程邏輯"""
    if not tasks:
        print("沒有任務可排程")
        return

    today = start_date or date.today()

    # 計算優先分數並排序
    for t in tasks:
        t.calculate_priority(today)

    sorted_tasks = sorted(tasks, key=lambda t: t.priority_score, reverse=True)

    print("\n" + "=" * 60)
    print("  優先順序建議（分數越高越建議先做）")
    print("=" * 60)

    for idx, t in enumerate(sorted_tasks, 1):
        group_tag = "【小組】" if t.is_group else "【個人】"
        deadline_str = t.deadline.strftime("%Y-%m-%d") if t.deadline else "無截止日期"
        print(f"{idx:2d}. {t.name}  {group_tag}")
        print(f"    難度:{t.difficulty}/5  時間:{t.hours}h  截止:{deadline_str}  分數:{t.priority_score:.0f}")
        if t.notes:
            print(f"    備註: {t.notes}")
        print()

    # 產生簡易日曆式排程
    print("=" * 60)
    print("  建議時間表（假設每天可用約 {:.1f} 小時）".format(daily_hours))
    print("=" * 60)

    remaining = {t.name: t.hours for t in sorted_tasks}
    current_day = today
    day_count = 0
    max_days = 30  # 最多排 30 天

    schedule = []  # list of (date, [(task_name, hours)])

    while any(h > 0 for h in remaining.values()) and day_count < max_days:
        day_hours_left = daily_hours
        day_plan = []

        for t in sorted_tasks:
            if remaining[t.name] <= 0:
                continue
            if day_hours_left <= 0:
                break

            allocate = min(remaining[t.name], day_hours_left)
            # 小組任務建議一次至少 1 小時比較有效
            if t.is_group and allocate < 1.0 and remaining[t.name] >= 1.0:
                continue

            day_plan.append((t.name, allocate, t.is_group))
            remaining[t.name] -= allocate
            day_hours_left -= allocate

        if day_plan:
            schedule.append((current_day, day_plan))

        current_day += timedelta(days=1)
        day_count += 1

    for d, plans in schedule:
        weekday = ["一", "二", "三", "四", "五", "六", "日"][d.weekday()]
        print(f"\n📅 {d.strftime('%Y-%m-%d')} (星期{weekday})")
        for name, hrs, is_group in plans:
            tag = "👥 小組" if is_group else "👤 個人"
            print(f"   • {name}  —  {hrs:.1f} 小時  {tag}")

    # 檢查是否還有沒排完的
    leftover = {k: v for k, v in remaining.items() if v > 0.1}
    if leftover:
        print("\n⚠️  以下任務在預設天數內無法完全排完（建議增加每日可用時數或延長期限）：")
        for name, hrs in leftover.items():
            print(f"   - {name}: 還剩 {hrs:.1f} 小時")

    # 額外建議
    print("\n" + "=" * 60)
    print("  小建議")
    print("=" * 60)

    high_diff = [t for t in sorted_tasks if t.difficulty >= 4]
    if high_diff:
        print("• 高難度任務建議安排在你精神最好的時段（通常是早上）")
        for t in high_diff:
            print(f"  → {t.name}")

    group_tasks = [t for t in sorted_tasks if t.is_group]
    if group_tasks:
        print("• 小組任務記得提前跟組員約時間，建議預留 20~30 分鐘緩衝")
        for t in group_tasks:
            print(f"  → {t.name}")

    urgent = [t for t in sorted_tasks if t.deadline and (t.deadline - today).days <= 3]
    if urgent:
        print("• 這些任務很緊急，建議今天就開始：")
        for t in urgent:
            print(f"  → {t.name} (截止 {t.deadline})")

    print("\n排程完成！祝你順利完成所有任務 💪")


def main():
    print("歡迎使用智能任務排程器！")
    print("這個工具會根據難易度、時間、是否小組任務、截止日期來幫你排一個比較合理的時間表。\n")

    tasks = collect_tasks()

    print("\n每天你大約可以投入多少小時在這些任務上？")
    daily = get_float("每日可用小時數（建議 4~8）：", 1.0, 16.0)

    start = date.today()
    custom = get_yes_no("要從今天開始排嗎？")
    if not custom:
        d = parse_date("請輸入開始日期")
        if d:
            start = d

    suggest_schedule(tasks, daily_hours=daily, start_date=start)

    print("\n（程式結束）")


if __name__ == "__main__":
    main()
