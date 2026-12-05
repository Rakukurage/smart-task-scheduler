#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能任務排程器 - Streamlit 網頁版
"""

import streamlit as st
import json
import csv
import uuid
import io
from dataclasses import dataclass, asdict, field
from datetime import datetime, timedelta, date, time
from pathlib import Path
from typing import List, Optional, Dict, Any
from enum import Enum

# -------------------------------------------------
# 資料結構
# -------------------------------------------------
class Chronotype(str, Enum):
    MORNING = "morning"
    EVENING = "evening"
    FLEX = "flex"


@dataclass
class Task:
    id: str
    name: str
    hours: float
    difficulty: int
    is_group: bool
    deadline: Optional[str] = None
    notes: str = ""
    completed_hours: float = 0.0
    status: str = "pending"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    @property
    def remaining_hours(self) -> float:
        return max(0.0, self.hours - self.completed_hours)

    @property
    def progress(self) -> float:
        if self.hours <= 0:
            return 1.0
        return min(1.0, self.completed_hours / self.hours)

    def calculate_priority(self, today: date) -> float:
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
        if self.status == "in_progress":
            score += 60
        return score


DATA_FILE = Path("tasks_data.json")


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
    return [Task(**t) for t in data.get("tasks", [])]


def generate_schedule(tasks: List[Task], daily_hours: float, chronotype: str, start_date: date, days: int = 14):
    active = [t for t in tasks if t.status != "done" and t.remaining_hours > 0.05]
    if not active:
        return []

    scored = sorted(active, key=lambda t: t.calculate_priority(start_date), reverse=True)
    remaining = {t.id: t.remaining_hours for t in scored}
    schedule = []
    current = start_date

    for _ in range(days):
        day_left = daily_hours
        day_plan = []

        if chronotype == "morning":
            ordered = sorted(scored, key=lambda t: (-t.difficulty, -t.calculate_priority(current)))
        elif chronotype == "evening":
            ordered = sorted(scored, key=lambda t: (t.difficulty, -t.calculate_priority(current)))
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


def make_ics(schedule: List[Dict]) -> str:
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
            current_time = end + timedelta(minutes=15)
    lines.append("END:VCALENDAR")
    return "\n".join(lines)


def make_markdown(tasks: List[Task], schedule: List[Dict]) -> str:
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
    return "\n".join(lines)


# -------------------------------------------------
# Streamlit UI
# -------------------------------------------------
st.set_page_config(
    page_title="智能任務排程器",
    page_icon="📅",
    layout="wide"
)

st.title("📅 智能任務排程器")
st.caption("根據難易度、時間、個人/小組、截止日期 + 作息偏好，自動產生合理時間表")

# 載入資料
if "data" not in st.session_state:
    st.session_state.data = load_data()

data = st.session_state.data
tasks = tasks_from_data(data)

# Sidebar 設定
with st.sidebar:
    st.header("⚙️ 設定")
    chronotype = st.radio(
        "你是什麼類型？",
        options=["morning", "evening", "flex"],
        format_func=lambda x: {
            "morning": "🌅 早上型（高難度排早上）",
            "evening": "🌙 晚上型（高難度排晚上）",
            "flex": "🔄 彈性"
        }[x],
        index=["morning", "evening", "flex"].index(data.get("chronotype", "flex"))
    )
    daily_hours = st.slider("每天可用小時數", 1.0, 12.0, float(data.get("daily_hours", 6.0)), 0.5)

    if st.button("儲存設定"):
        data["chronotype"] = chronotype
        data["daily_hours"] = daily_hours
        save_data(data)
        st.session_state.data = data
        st.success("設定已儲存")

    st.divider()
    st.markdown("### 快速操作")
    if st.button("🔄 重新載入資料"):
        st.session_state.data = load_data()
        st.rerun()

# 總進度
if tasks:
    total = sum(t.hours for t in tasks)
    done = sum(t.completed_hours for t in tasks)
    pct = (done / total) if total > 0 else 0
    st.progress(pct, text=f"總進度：{done:.1f} / {total:.1f} 小時 ({pct*100:.0f}%)")

# Tabs
tab1, tab2, tab3, tab4 = st.tabs(["📋 任務管理", "📅 時間表", "➕ 新增任務", "📤 匯出"])

# ---------- 任務管理 ----------
with tab1:
    if not tasks:
        st.info("目前沒有任務，請到「新增任務」頁面加入。")
    else:
        for t in tasks:
            col1, col2, col3, col4 = st.columns([3, 1, 1, 1])
            with col1:
                status_icon = {"done": "✅", "in_progress": "🔄", "pending": "⏳"}.get(t.status, "")
                st.markdown(f"**{status_icon} {t.name}**")
                st.caption(f"ID: `{t.id}` | 難度 {t.difficulty}/5 | {'👥 小組' if t.is_group else '👤 個人'} | 截止: {t.deadline or '無'}")
                st.progress(t.progress, text=f"{t.completed_hours:.1f}/{t.hours:.1f}h")
            with col2:
                add_h = st.number_input("完成小時", min_value=0.0, max_value=t.remaining_hours + 0.1, value=0.0, step=0.5, key=f"add_{t.id}")
            with col3:
                if st.button("更新進度", key=f"upd_{t.id}"):
                    t.completed_hours = min(t.hours, t.completed_hours + add_h)
                    if t.completed_hours >= t.hours:
                        t.status = "done"
                    else:
                        t.status = "in_progress"
                    data["tasks"] = [asdict(x) for x in tasks]
                    save_data(data)
                    st.session_state.data = data
                    st.rerun()
            with col4:
                if st.button("刪除", key=f"del_{t.id}"):
                    tasks = [x for x in tasks if x.id != t.id]
                    data["tasks"] = [asdict(x) for x in tasks]
                    save_data(data)
                    st.session_state.data = data
                    st.rerun()
            st.divider()

# ---------- 時間表 ----------
with tab2:
    if not tasks:
        st.info("請先新增任務")
    else:
        schedule = generate_schedule(tasks, daily_hours, chronotype, date.today())
        if not schedule:
            st.success("所有任務都已完成或沒有剩餘時數！")
        else:
            type_name = {
                "morning": "早上型（高難度優先排早上）",
                "evening": "晚上型（高難度優先排晚上）",
                "flex": "彈性"
            }[chronotype]
            st.info(f"目前作息偏好：{type_name}")

            for day in schedule:
                with st.expander(f"📅 {day['date']} (星期{day['weekday']})", expanded=(day['date'] == date.today().isoformat())):
                    for p in day["plans"]:
                        tag = "👥 小組" if p["is_group"] else "👤 個人"
                        st.write(f"- **{p['name']}** — {p['hours']} 小時  {tag}  (難度 {p['difficulty']}/5)")

# ---------- 新增任務 ----------
with tab3:
    with st.form("new_task"):
        name = st.text_input("任務名稱", value="")
        hours = st.number_input("預估小時", min_value=0.5, max_value=80.0, value=2.0, step=0.5)
        difficulty = st.slider("難易度", 1, 5, 3)
        is_group = st.checkbox("這是小組任務")
        deadline = st.date_input("截止日期（可選）", value=None)
        notes = st.text_area("備註", value="")
        submitted = st.form_submit_button("新增任務")

        if submitted and name:
            new_task = Task(
                id=str(uuid.uuid4())[:8],
                name=name,
                hours=hours,
                difficulty=difficulty,
                is_group=is_group,
                deadline=deadline.isoformat() if deadline else None,
                notes=notes
            )
            tasks.append(new_task)
            data["tasks"] = [asdict(t) for t in tasks]
            data["chronotype"] = chronotype
            data["daily_hours"] = daily_hours
            save_data(data)
            st.session_state.data = data
            st.success(f"已新增「{name}」")
            st.rerun()

# ---------- 匯出 ----------
with tab4:
    if not tasks:
        st.info("沒有任務可匯出")
    else:
        schedule = generate_schedule(tasks, daily_hours, chronotype, date.today())

        col1, col2, col3 = st.columns(3)

        with col1:
            md = make_markdown(tasks, schedule)
            st.download_button(
                "📄 下載 Markdown",
                data=md,
                file_name="schedule.md",
                mime="text/markdown"
            )

        with col2:
            # CSV
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(["ID", "任務名稱", "預估小時", "已完成小時", "剩餘小時", "進度%", "難度", "類型", "狀態", "截止日期", "備註"])
            for t in tasks:
                writer.writerow([
                    t.id, t.name, t.hours, t.completed_hours, t.remaining_hours,
                    f"{t.progress*100:.0f}", t.difficulty,
                    "小組" if t.is_group else "個人", t.status,
                    t.deadline or "", t.notes
                ])
            st.download_button(
                "📊 下載 CSV",
                data=output.getvalue(),
                file_name="tasks.csv",
                mime="text/csv"
            )

        with col3:
            ics = make_ics(schedule)
            st.download_button(
                "📅 下載 .ics (Google Calendar)",
                data=ics,
                file_name="schedule.ics",
                mime="text/calendar"
            )
            st.caption("下載後可直接匯入 Google Calendar / Outlook / Apple Calendar")
