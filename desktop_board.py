#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
桌面置頂小看板 (Desktop Sticky Board)
永遠浮在最上層，顯示今日任務與總進度，方便你一邊做事一邊盯著。
"""

import json
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
from datetime import date, datetime
from typing import List, Dict, Any

DATA_FILE = Path("tasks_data.json")


def load_tasks() -> List[Dict]:
    if not DATA_FILE.exists():
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("tasks", [])
    except Exception:
        return []


class StickyBoard(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("任務看板")
        self.geometry("320x420+50+50")
        self.resizable(True, True)

        # 永遠置頂
        self.attributes("-topmost", True)

        # 半透明一點比較不刺眼（Windows / macOS 支援度不同）
        try:
            self.attributes("-alpha", 0.92)
        except Exception:
            pass

        # 深色主題
        self.configure(bg="#1e1e2e")
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#1e1e2e")
        style.configure("TLabel", background="#1e1e2e", foreground="#cdd6f4")
        style.configure("Title.TLabel", font=("Microsoft JhengHei", 12, "bold"), foreground="#89b4fa")
        style.configure("Progress.TLabel", font=("Microsoft JhengHei", 10), foreground="#a6e3a1")

        self.create_widgets()
        self.refresh()
        # 每 30 秒自動刷新一次
        self.after(30000, self.auto_refresh)

    def create_widgets(self):
        header = ttk.Frame(self)
        header.pack(fill="x", padx=10, pady=(10, 5))

        ttk.Label(header, text="📌 今日任務看板", style="Title.TLabel").pack(side="left")

        btn_frame = ttk.Frame(header)
        btn_frame.pack(side="right")
        ttk.Button(btn_frame, text="刷新", width=6, command=self.refresh).pack(side="left", padx=2)
        ttk.Button(btn_frame, text="置頂", width=6, command=self.toggle_topmost).pack(side="left", padx=2)

        self.progress_label = ttk.Label(self, text="", style="Progress.TLabel")
        self.progress_label.pack(fill="x", padx=10, pady=2)

        # 可捲動區域
        canvas_frame = ttk.Frame(self)
        canvas_frame.pack(fill="both", expand=True, padx=8, pady=5)

        self.canvas = tk.Canvas(canvas_frame, bg="#1e1e2e", highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview)
        self.scrollable = ttk.Frame(self.canvas)

        self.scrollable.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        self.canvas.create_window((0, 0), window=self.scrollable, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # 滑鼠滾輪
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        footer = ttk.Label(self, text="雙擊任務可標記完成（需重開看板才同步）", font=("Microsoft JhengHei", 8), foreground="#6c7086")
        footer.pack(pady=4)

        self.topmost = True

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def toggle_topmost(self):
        self.topmost = not self.topmost
        self.attributes("-topmost", self.topmost)

    def auto_refresh(self):
        self.refresh()
        self.after(30000, self.auto_refresh)

    def refresh(self):
        # 清空舊內容
        for widget in self.scrollable.winfo_children():
            widget.destroy()

        tasks = load_tasks()
        if not tasks:
            ttk.Label(self.scrollable, text="目前沒有任務\n請先用 scheduler.py 或網頁版新增", foreground="#6c7086").pack(pady=20)
            self.progress_label.config(text="")
            return

        total = sum(t.get("hours", 0) for t in tasks)
        done = sum(t.get("completed_hours", 0) for t in tasks)
        pct = (done / total * 100) if total > 0 else 0
        self.progress_label.config(text=f"總進度 {done:.1f}/{total:.1f}h  ({pct:.0f}%)")

        # 只顯示未完成的
        active = [t for t in tasks if t.get("status") != "done"]
        active.sort(key=lambda t: -self._priority(t))

        today_str = date.today().isoformat()

        for t in active:
            frame = tk.Frame(self.scrollable, bg="#313244", padx=8, pady=6)
            frame.pack(fill="x", pady=3)

            name = t.get("name", "未命名")
            remaining = max(0, t.get("hours", 0) - t.get("completed_hours", 0))
            diff = t.get("difficulty", 3)
            is_group = t.get("is_group", False)
            deadline = t.get("deadline")
            progress = t.get("completed_hours", 0) / t.get("hours", 1) if t.get("hours") else 0

            # 標題行
            title_frame = tk.Frame(frame, bg="#313244")
            title_frame.pack(fill="x")

            tag = "👥" if is_group else "👤"
            color = "#f38ba8" if diff >= 4 else "#cdd6f4"
            tk.Label(title_frame, text=f"{tag} {name}", bg="#313244", fg=color,
                     font=("Microsoft JhengHei", 10, "bold"), anchor="w").pack(side="left", fill="x", expand=True)

            # 進度條
            bar_frame = tk.Frame(frame, bg="#313244")
            bar_frame.pack(fill="x", pady=2)
            canvas_bar = tk.Canvas(bar_frame, height=6, bg="#45475a", highlightthickness=0)
            canvas_bar.pack(fill="x")
            width = canvas_bar.winfo_reqwidth() or 280
            canvas_bar.create_rectangle(0, 0, int(width * progress), 6, fill="#a6e3a1", outline="")

            info = f"剩餘 {remaining:.1f}h  |  難度 {diff}/5"
            if deadline:
                try:
                    dl = date.fromisoformat(deadline)
                    days = (dl - date.today()).days
                    if days < 0:
                        info += f"  |  ⚠️ 已過期"
                    elif days == 0:
                        info += f"  |  🔥 今天截止"
                    elif days <= 2:
                        info += f"  |  ⏰ {days} 天後截止"
                    else:
                        info += f"  |  截止 {deadline}"
                except Exception:
                    pass

            tk.Label(frame, text=info, bg="#313244", fg="#a6adc8",
                     font=("Microsoft JhengHei", 8), anchor="w").pack(fill="x")

            # 雙擊標記完成（只改本地 json，簡單版）
            frame.bind("<Double-Button-1>", lambda e, tid=t.get("id"): self.mark_done(tid))
            for child in frame.winfo_children():
                child.bind("<Double-Button-1>", lambda e, tid=t.get("id"): self.mark_done(tid))

    def _priority(self, t: Dict) -> float:
        score = t.get("difficulty", 3) * 25
        if t.get("is_group"):
            score += 40
        if t.get("status") == "in_progress":
            score += 60
        dl = t.get("deadline")
        if dl:
            try:
                days = (date.fromisoformat(dl) - date.today()).days
                if days < 0:
                    score += 1000
                elif days <= 2:
                    score += 500
            except Exception:
                pass
        return score

    def mark_done(self, task_id: str):
        if not task_id:
            return
        if not messagebox.askyesno("確認", "要把這個任務標記為完成嗎？"):
            return
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for t in data.get("tasks", []):
                if t.get("id") == task_id:
                    t["completed_hours"] = t.get("hours", 0)
                    t["status"] = "done"
                    break
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self.refresh()
        except Exception as e:
            messagebox.showerror("錯誤", str(e))


if __name__ == "__main__":
    app = StickyBoard()
    app.mainloop()
