#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能任務排程器 v2 (Smart Task Scheduler)
支援：早上/晚上型、優先排程、進度追蹤、Markdown/CSV/ICS 匯出、Rich 美化介面
"""

from __future__ import annotations

import json
import csv
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, date, time
from pathlib import Path
from typing import List, Optional, Dict, Any
from enum import Enum

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt, Confirm, IntPrompt, FloatPrompt
from rich import box

# -------------------------------------------------
# 常數與設定
# -------------------------------------------------
DATA_FILE = Path("tasks_data.json")
console = Console()


class Chronotype(str, Enum):
    MORNING = "morning"   # 早上型：高難度任務排早上
    EVENING = "evening"   # 晚上型：高難度任務排晚上
    FLEX = "flex"         # 彈性


@dataclass
class Task:
    id: str
    name: str
    hours: float
    difficulty: int                 # 1~5
    is_group: bool
    deadline: Optional[str] = None  # ISO date string YYYY-MM-DD
    notes: str = ""
    completed_hours: float = 0.0
    status: str = "pending"         # pending / in_progress / done
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    @property
    def remaining_hours(self) -> float:
        return max(0.0, self.hours - self.completed_hours)

    @property
    def progress(self) -> float:
        if self.hours <= 0:
            return 1.0
        return min(1.0, self.completed_hours / self.hours)

    def calculate_priority(self, today: date, chronotype: Chronotype) -> float:
        score = 0.0
        dl = None
        if self.deadline:
            try:
                dl = date.fromisoformat(self.deadline)
            except ValueError:
                pass

        if dl:
            days_left = (dl - today).days
            if days_left < 0:
                score += 1000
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
            score += 50

        score += self.difficulty * 25
        score += min(self.hours * 8, 80)
        if self.is_group:
            score += 40

        # 已進行中的任務稍微提高優先
        if self.status == "in_progress":
            score += 60

        return score


# -------------------------------------------------
# 資料持久化
# -------------------------------------------------
def load_data() -> Dict[str, Any]:
    if DATA_FILE.exists():
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"tasks": [], "chronotype": "flex", "daily_hours": 6.0}


def save_data(data: Dict[str, Any]):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def tasks_from_data(data: Dict[str, Any]) -> List[Task]:
    tasks = []
    for t in data.get("tasks", []):
        tasks.append(Task(**t))
    return tasks


def tasks_to_data(tasks: List[Task]) -> List[Dict]:
    return [asdict(t) for t in tasks]


# -------------------------------------------------
# 輸入輔助
# -------------------------------------------------
def ask_chronotype() -> Chronotype:
    console.print(Panel(
        "[bold cyan]你是什麼類型的人？[/]\n\n"
        "1. [yellow]早上型[/] — 早上精神最好，高難度任務建議排早上\n"
        "2. [magenta]晚上型[/] — 晚上效率更高，高難度任務建議排晚上\n"
        "3. [green]彈性[/] — 沒有特別偏好",
        title="作息偏好",
        border_style="cyan"
    ))
    choice = Prompt.ask("請選擇", choices=["1", "2", "3"], default="3")
    return {
        "1": Chronotype.MORNING,
        "2": Chronotype.EVENING,
        "3": Chronotype.FLEX
    }[choice]


def collect_new_tasks() -> List[Task]:
    console.print("\n[bold]新增任務[/]")
    n = IntPrompt.ask("這次要新增加幾個任務？", default=1)
    tasks = []
    for i in range(1, n + 1):
        console.print(f"\n[cyan]--- 任務 {i}/{n} ---[/]")
        name = Prompt.ask("任務名稱", default=f"任務{i}")
        hours = FloatPrompt.ask("預估需要多少小時", default=2.0)
        difficulty = IntPrompt.ask("難易度 (1=簡單 ~ 5=非常困難)", default=3)
        is_group = Confirm.ask("這是小組任務嗎？", default=False)
        deadline_str = Prompt.ask("截止日期 (YYYY-MM-DD，直接 Enter 跳過)", default="")
        deadline = deadline_str if deadline_str else None
        notes = Prompt.ask("備註 (可選)", default="")
        tasks.append(Task(
            id=str(uuid.uuid4())[:8],
            name=name,
            hours=hours,
            difficulty=difficulty,
            is_group=is_group,
            deadline=deadline,
            notes=notes
        ))
    return tasks


# -------------------------------------------------
# 排程邏輯
# -------------------------------------------------
def generate_schedule(
    tasks: List[Task],
    daily_hours: float,
    chronotype: Chronotype,
    start_date: date,
    days: int = 14
) -> List[Dict]:
    """回傳每天的計劃列表"""
    active = [t for t in tasks if t.status != "done" and t.remaining_hours > 0.05]
    if not active:
        return []

    # 依優先分數排序
    scored = sorted(
        active,
        key=lambda t: t.calculate_priority(start_date, chronotype),
        reverse=True
    )

    remaining = {t.id: t.remaining_hours for t in scored}
    schedule = []
    current = start_date

    for _ in range(days):
        day_left = daily_hours
        day_plan = []

        # 早上型：高難度先；晚上型：低難度先（把高難度留給晚上）
        if chronotype == Chronotype.MORNING:
            ordered = sorted(scored, key=lambda t: (-t.difficulty, -t.calculate_priority(current, chronotype)))
        elif chronotype == Chronotype.EVENING:
            ordered = sorted(scored, key=lambda t: (t.difficulty, -t.calculate_priority(current, chronotype)))
        else:
            ordered = scored

        for t in ordered:
            if remaining[t.id] <= 0 or day_left <= 0:
                continue
            allocate = min(remaining[t.id], day_left)
            if t.is_group and allocate < 1.0 and remaining[t.id] >= 1.0:
                continue
            day_plan.append({
                "task_id": t.id,
                "name": t.name,
                "hours": round(allocate, 1),
                "is_group": t.is_group,
                "difficulty": t.difficulty
            })
            remaining[t.id] -= allocate
            day_left -= allocate

        if day_plan:
            schedule.append({
                "date": current.isoformat(),
                "weekday": ["一", "二", "三", "四", "五", "六", "日"][current.weekday()],
                "plans": day_plan
            })
        current += timedelta(days=1)

    return schedule


# -------------------------------------------------
# 顯示
# -------------------------------------------------
def show_tasks_table(tasks: List[Task]):
    table = Table(title="目前任務列表", box=box.ROUNDED, show_lines=True)
    table.add_column("ID", style="dim", width=8)
    table.add_column("任務名稱", style="bold")
    table.add_column("狀態")
    table.add_column("進度", justify="center")
    table.add_column("剩餘", justify="right")
    table.add_column("難度", justify="center")
    table.add_column("類型", justify="center")
    table.add_column("截止日期")

    for t in tasks:
        if t.status == "done":
            status = "[green]已完成[/]"
        elif t.status == "in_progress":
            status = "[yellow]進行中[/]"
        else:
            status = "[blue]待開始[/]"

        progress_bar = f"{t.progress*100:.0f}%"
        group = "👥 小組" if t.is_group else "👤 個人"
        deadline = t.deadline or "—"

        table.add_row(
            t.id,
            t.name,
            status,
            progress_bar,
            f"{t.remaining_hours:.1f}h",
            f"{t.difficulty}/5",
            group,
            deadline
        )
    console.print(table)


def show_schedule(schedule: List[Dict], chronotype: Chronotype):
    if not schedule:
        console.print("[yellow]目前沒有需要排程的任務。[/]")
        return

    type_name = {
        Chronotype.MORNING: "早上型（高難度優先排早上）",
        Chronotype.EVENING: "晚上型（高難度優先排晚上）",
        Chronotype.FLEX: "彈性"
    }[chronotype]

    console.print(Panel(f"作息偏好：{type_name}", border_style="cyan"))

    for day in schedule:
        table = Table(
            title=f"📅 {day['date']} (星期{day['weekday']})",
            box=box.SIMPLE,
            show_header=True,
            header_style="bold magenta"
        )
        table.add_column("任務", style="bold")
        table.add_column("時數", justify="right")
        table.add_column("類型")
        table.add_column("難度", justify="center")

        for p in day["plans"]:
            tag = "👥 小組" if p["is_group"] else "👤 個人"
            table.add_row(p["name"], f"{p['hours']}h", tag, f"{p['difficulty']}/5")
        console.print(table)
        console.print()


# -------------------------------------------------
# 匯出功能
# -------------------------------------------------
def export_markdown(tasks: List[Task], schedule: List[Dict], path: str = "schedule.md"):
    lines = ["# 智能任務排程表\n", f"產生時間：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n"]

    lines.append("## 任務總覽\n")
    lines.append("| 任務 | 狀態 | 進度 | 剩餘小時 | 難度 | 類型 | 截止日期 |")
    lines.append("|------|------|------|----------|------|------|----------|")
    for t in tasks:
        status = {"done": "✅ 完成", "in_progress": "🔄 進行中", "pending": "⏳ 待開始"}.get(t.status, t.status)
        group = "小組" if t.is_group else "個人"
        lines.append(
            f"| {t.name} | {status} | {t.progress*100:.0f}% | {t.remaining_hours:.1f} | "
            f"{t.difficulty}/5 | {group} | {t.deadline or '—'} |"
        )

    lines.append("\n## 建議時間表\n")
    for day in schedule:
        lines.append(f"### {day['date']} (星期{day['weekday']})\n")
        for p in day["plans"]:
            tag = "👥" if p["is_group"] else "👤"
            lines.append(f"- {tag} **{p['name']}** — {p['hours']} 小時 (難度 {p['difficulty']}/5)")
        lines.append("")

    Path(path).write_text("\n".join(lines), encoding="utf-8")
    console.print(f"[green]✓ Markdown 已匯出 → {path}[/]")


def export_csv(tasks: List[Task], path: str = "tasks.csv"):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["ID", "任務名稱", "預估小時", "已完成小時", "剩餘小時", "進度%", "難度", "類型", "狀態", "截止日期", "備註"])
        for t in tasks:
            writer.writerow([
                t.id, t.name, t.hours, t.completed_hours, t.remaining_hours,
                f"{t.progress*100:.0f}", t.difficulty,
                "小組" if t.is_group else "個人", t.status,
                t.deadline or "", t.notes
            ])
    console.print(f"[green]✓ CSV 已匯出 → {path}[/]")


def export_ics(schedule: List[Dict], path: str = "schedule.ics"):
    """產生標準 iCalendar 檔，可直接匯入 Google Calendar / Outlook / Apple Calendar"""
    def fmt(dt: datetime) -> str:
        return dt.strftime("%Y%m%dT%H%M%S")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Smart Task Scheduler//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]

    for day in schedule:
        d = date.fromisoformat(day["date"])
        # 預設從早上 9 點開始往後排
        current_time = datetime.combine(d, time(9, 0))
        for p in day["plans"]:
            start = current_time
            end = start + timedelta(hours=p["hours"])
            uid = f"{p['task_id']}-{day['date']}@smart-scheduler"
            summary = f"{'👥 ' if p['is_group'] else ''}{p['name']}"
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTART:{fmt(start)}",
                f"DTEND:{fmt(end)}",
                f"SUMMARY:{summary}",
                f"DESCRIPTION:難度 {p['difficulty']}/5",
                "END:VEVENT",
            ])
            current_time = end + timedelta(minutes=15)  # 小休息

    lines.append("END:VCALENDAR")
    Path(path).write_text("\n".join(lines), encoding="utf-8")
    console.print(f"[green]✓ iCalendar (.ics) 已匯出 → {path}[/]")
    console.print("  → 可直接匯入 Google Calendar / Outlook / Apple Calendar")


# -------------------------------------------------
# 進度更新
# -------------------------------------------------
def update_progress(tasks: List[Task]):
    show_tasks_table(tasks)
    tid = Prompt.ask("輸入要更新的任務 ID（直接 Enter 取消）", default="")
    if not tid:
        return
    task = next((t for t in tasks if t.id == tid), None)
    if not task:
        console.print("[red]找不到這個 ID[/]")
        return

    console.print(f"目前進度：{task.completed_hours:.1f} / {task.hours} 小時 ({task.progress*100:.0f}%)")
    add = FloatPrompt.ask("這次完成了多少小時？", default=1.0)
    task.completed_hours = min(task.hours, task.completed_hours + add)

    if task.completed_hours >= task.hours:
        task.status = "done"
        console.print(f"[bold green]🎉 「{task.name}」已完成！[/]")
    else:
        task.status = "in_progress"
        console.print(f"[yellow]已更新，「{task.name}」進度 {task.progress*100:.0f}%[/]")


# -------------------------------------------------
# 主選單
# -------------------------------------------------
def main_menu():
    data = load_data()
    tasks = tasks_from_data(data)
    chronotype = Chronotype(data.get("chronotype", "flex"))
    daily_hours = data.get("daily_hours", 6.0)

    while True:
        console.clear()
        console.print(Panel.fit(
            "[bold cyan]智能任務排程器 v2[/]\n"
            "根據難易度、時間、小組/個人、截止日期 + 作息偏好自動排程",
            border_style="cyan"
        ))

        # 簡易進度總覽
        if tasks:
            total = sum(t.hours for t in tasks)
            done = sum(t.completed_hours for t in tasks)
            pct = (done / total * 100) if total > 0 else 0
            console.print(f"總進度：{done:.1f}/{total:.1f} 小時  ([green]{pct:.0f}%[/])\n")

        console.print("[bold]選單[/]")
        console.print("  1. 新增任務")
        console.print("  2. 查看所有任務")
        console.print("  3. 產生 / 重新產生時間表")
        console.print("  4. 更新任務進度")
        console.print("  5. 匯出 (Markdown / CSV / Google Calendar)")
        console.print("  6. 設定作息偏好與每日可用時數")
        console.print("  7. 刪除任務")
        console.print("  0. 離開")

        choice = Prompt.ask("\n請選擇", choices=["0", "1", "2", "3", "4", "5", "6", "7"], default="3")

        if choice == "0":
            save_data({
                "tasks": tasks_to_data(tasks),
                "chronotype": chronotype.value,
                "daily_hours": daily_hours
            })
            console.print("[green]資料已儲存，再見！[/]")
            break

        elif choice == "1":
            new_tasks = collect_new_tasks()
            tasks.extend(new_tasks)
            console.print(f"[green]已新增 {len(new_tasks)} 個任務[/]")
            Prompt.ask("按 Enter 繼續")

        elif choice == "2":
            if not tasks:
                console.print("[yellow]目前沒有任務[/]")
            else:
                show_tasks_table(tasks)
            Prompt.ask("按 Enter 繼續")

        elif choice == "3":
            if not tasks:
                console.print("[yellow]請先新增任務[/]")
                Prompt.ask("按 Enter 繼續")
                continue
            schedule = generate_schedule(tasks, daily_hours, chronotype, date.today())
            show_schedule(schedule, chronotype)
            Prompt.ask("按 Enter 繼續")

        elif choice == "4":
            if not tasks:
                console.print("[yellow]目前沒有任務[/]")
            else:
                update_progress(tasks)
            Prompt.ask("按 Enter 繼續")

        elif choice == "5":
            if not tasks:
                console.print("[yellow]目前沒有任務可匯出[/]")
                Prompt.ask("按 Enter 繼續")
                continue
            schedule = generate_schedule(tasks, daily_hours, chronotype, date.today())
            console.print("\n要匯出哪些格式？")
            if Confirm.ask("Markdown (.md)", default=True):
                export_markdown(tasks, schedule)
            if Confirm.ask("CSV (.csv)", default=True):
                export_csv(tasks)
            if Confirm.ask("iCalendar / Google Calendar (.ics)", default=True):
                export_ics(schedule)
            Prompt.ask("按 Enter 繼續")

        elif choice == "6":
            chronotype = ask_chronotype()
            daily_hours = FloatPrompt.ask("每天大約可以投入多少小時？", default=daily_hours)
            console.print("[green]設定已更新[/]")
            Prompt.ask("按 Enter 繼續")

        elif choice == "7":
            show_tasks_table(tasks)
            tid = Prompt.ask("輸入要刪除的任務 ID（直接 Enter 取消）", default="")
            if tid:
                before = len(tasks)
                tasks = [t for t in tasks if t.id != tid]
                if len(tasks) < before:
                    console.print("[green]已刪除[/]")
                else:
                    console.print("[red]找不到該 ID[/]")
            Prompt.ask("按 Enter 繼續")

        # 每次操作後自動存檔
        save_data({
            "tasks": tasks_to_data(tasks),
            "chronotype": chronotype.value,
            "daily_hours": daily_hours
        })


def first_run_setup():
    """第一次執行時詢問作息"""
    data = load_data()
    if not data.get("tasks") and data.get("chronotype") == "flex":
        console.print(Panel(
            "[bold]歡迎使用智能任務排程器！[/]\n"
            "第一次使用，先告訴我你的作息偏好，之後排程會更貼合你。",
            border_style="green"
        ))
        chronotype = ask_chronotype()
        daily = FloatPrompt.ask("每天大約可以投入多少小時在這些任務上？", default=6.0)
        data["chronotype"] = chronotype.value
        data["daily_hours"] = daily
        save_data(data)
        console.print("[green]設定完成！[/]\n")


if __name__ == "__main__":
    try:
        first_run_setup()
        main_menu()
    except KeyboardInterrupt:
        console.print("\n[yellow]已中斷，資料已自動儲存。[/]")
