"""Desktop front end. Keep Tk on the main thread while FFmpeg is working."""
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

from studio import AUDIO, FONT, ROOT, SAMPLE, STILLS, VIDEO, render

BG, PANEL, EDIT = "#101827", "#1B273B", "#121D30"
WHITE, MUTED, ACCENT = "#F6F4EA", "#B7C6DC", "#FFD778"


def show_folder(path):
    if sys.platform == "win32":
        os.startfile(str(path))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def label(parent, text, size=15, color=WHITE, bold=False, **options):
    return tk.Label(parent, text=text, fg=color, bg=parent["bg"], anchor="w",
                    font=(FONT, -size, "bold" if bold else "normal"), **options)


def button(parent, title, action, primary=False):
    return tk.Button(parent, text=title, command=action, cursor="hand2", relief="flat",
                     bd=0, padx=14, pady=9, font=(FONT, -15, "bold"),
                     bg=ACCENT if primary else "#304563", fg=BG if primary else WHITE,
                     activebackground="#FFF0BB", activeforeground=BG)


class Studio:
    def __init__(self, window):
        self.window = window
        window.title("MC-KKWANGGI  ·  쇼츠 스튜디오")
        window.configure(bg=BG, padx=26, pady=20)
        window.minsize(850, 620)
        window.geometry("934x680")
        window.columnconfigure(1, weight=1)
        window.rowconfigure(1, weight=1)
        window.protocol("WM_DELETE_WINDOW", self.close)
        self.busy = False
        self.messages = Queue()
        self.output = ROOT / "output"
        self.media = {"visual": None, "music": None}
        self.buttons = []

        header = tk.Frame(window, bg=BG)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 18))
        label(header, "MC-KKWANGGI", 24, ACCENT, True).pack(side="left")
        label(header, "   쇼츠 스튜디오", 22, WHITE, True).pack(side="left")
        label(header, "1080 × 1920   /   30 fps", 15, MUTED).pack(side="right")

        panel = tk.Frame(window, bg=PANEL, padx=18, pady=16, width=305)
        panel.grid(row=1, column=0, sticky="nsew", padx=(0, 14))
        panel.pack_propagate(False)
        self.picker(panel, "visual", "영상 또는 사진", "기본 레코드 화면", STILLS | VIDEO)
        self.picker(panel, "music", "음원", "원본 소리 또는 기본 비트", AUDIO)
        label(panel, "음원을 고르면 원본 소리를 대체합니다.", 13, MUTED).pack(fill="x")
        row = tk.Frame(panel, bg=PANEL)
        row.pack(fill="x", pady=(20, 14))
        label(row, "길이  (1~60초)", 16, WHITE, True).pack(side="left")
        self.seconds = tk.StringVar(value="58")
        self.duration = tk.Spinbox(row, from_=1, to=60, textvariable=self.seconds, width=5,
                                   font=(FONT, -18), justify="center", bg=EDIT,
                                   fg=WHITE, insertbackground=WHITE, relief="flat")
        self.duration.pack(side="right")
        choose = button(panel, "저장 위치 선택", self.choose_output)
        choose.pack(fill="x")
        self.buttons.append(choose)
        self.location = label(panel, str(self.output), 13, MUTED, wraplength=262, justify="left")
        self.location.pack(fill="x", pady=6)

        editor = tk.Frame(window, bg=PANEL, padx=18, pady=16)
        editor.grid(row=1, column=1, sticky="nsew")
        heading = tk.Frame(editor, bg=PANEL)
        heading.pack(fill="x")
        label(heading, "한글 자막", 18, WHITE, True).pack(side="left")
        load = button(heading, "원고 열기", self.load_text)
        load.pack(side="right")
        save = button(heading, "원고 저장", self.save_text)
        save.pack(side="right", padx=8)
        self.buttons.extend((load, save))
        label(editor, "시작 초 | 자막     또는     자막만 한 줄씩 입력", 14, MUTED).pack(
            fill="x", pady=(8, 0))
        label(editor, "줄바꿈은 / 로 표시합니다. 한 줄에 14자씩 두 줄까지 가능합니다.",
              13, MUTED).pack(fill="x", pady=(3, 10))
        self.script = ScrolledText(editor, font=(FONT, -16), fg=WHITE, bg=EDIT,
                                   insertbackground=WHITE, padx=12, pady=10, bd=0, undo=True,
                                   width=30, height=8, wrap="word", spacing3=5)
        self.script.pack(fill="both", expand=True)
        self.script.insert("1.0", SAMPLE.read_text(encoding="utf-8"))
        self.script.edit_reset()
        self.script.edit_modified(False)

        footer = tk.Frame(window, bg=BG)
        footer.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(16, 0))
        self.status = label(footer, "예제 그대로 실행하면 58초 쇼츠가 만들어집니다.", 15, MUTED)
        self.status.pack(side="left")
        self.start = button(footer, "쇼츠 만들기", self.submit, True)
        self.start.pack(side="right")
        self.buttons.append(self.start)

    def picker(self, parent, key, title, default, extensions):
        label(parent, title, 16, WHITE, True).pack(fill="x", pady=(0, 7))
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x")

        def select(path):
            self.media[key] = path
            name = Path(path).name if path else default
            description.config(text=name if len(name) < 24 else name[:12] + "…" + name[-8:])

        def choose():
            pattern = " ".join("*" + ext for ext in sorted(extensions))
            path = filedialog.askopenfilename(title=title, filetypes=[(title, pattern)])
            if path:
                select(path)

        for title_text, action in [("파일 선택", choose), ("기본값", lambda: select(None))]:
            item = button(row, title_text, action)
            item.pack(side="left", padx=(0, 8))
            self.buttons.append(item)
        description = label(parent, default, 14, ACCENT)
        description.pack(fill="x", pady=(6, 13))

    def choose_output(self):
        path = filedialog.askdirectory(title="저장할 상위 폴더를 선택하세요")
        if path:
            self.output = Path(path)
            self.location.config(text=path)

    def load_text(self):
        path = filedialog.askopenfilename(title="UTF-8 원고 열기", filetypes=[("텍스트", "*.txt")])
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            messagebox.showerror("원고를 열 수 없습니다", str(exc))
            return
        if self.script.edit_modified() and not messagebox.askyesno("원고 열기", "현재 자막을 교체할까요?"):
            return
        self.script.delete("1.0", "end")
        self.script.insert("1.0", text)
        self.script.edit_modified(False)

    def save_text(self):
        path = filedialog.asksaveasfilename(title="원고 저장", defaultextension=".txt",
                                            filetypes=[("텍스트", "*.txt")])
        if path:
            try:
                Path(path).write_text(self.script.get("1.0", "end-1c"), encoding="utf-8")
            except OSError as exc:
                messagebox.showerror("저장 실패", str(exc))
                return
            self.script.edit_modified(False)
            self.status.config(text="원고를 저장했습니다.")

    def lock(self, active):
        self.busy = active
        for item in [*self.buttons, self.script, self.duration]:
            item.configure(state="disabled" if active else "normal")

    def submit(self):
        try:
            seconds = int(self.seconds.get())
        except ValueError:
            messagebox.showerror("영상 길이", "1~60 사이의 정수를 입력하세요.")
            return
        kwargs = dict(script=self.script.get("1.0", "end-1c"), seconds=seconds,
                      output=self.output, **self.media)
        self.lock(True)
        self.status.config(text="원고를 확인합니다.")
        Thread(target=self.worker, args=(kwargs,), daemon=True).start()
        self.window.after(150, self.poll)

    def worker(self, kwargs):
        try:
            path = render(**kwargs, report=lambda msg: self.messages.put(("status", msg)))
        except Exception as exc:
            self.messages.put(("error", str(exc)))
        else:
            self.messages.put(("done", path))

    def poll(self):
        try:
            kind, value = self.messages.get_nowait()
        except Empty:
            self.window.after(150, self.poll)
            return
        if kind == "status":
            self.status.config(text=value)
            self.window.after(150, self.poll)
            return
        self.lock(False)
        if kind == "error":
            self.status.config(text="설정을 확인한 뒤 다시 실행해 주세요.")
            messagebox.showerror("제작 실패", value)
        else:
            self.status.config(text="영상 2개와 SRT 자막을 저장했습니다.")
            if messagebox.askyesno("제작 완료", f"{value}\n\n결과 폴더를 여시겠습니까?"):
                try:
                    show_folder(value)
                except OSError:
                    messagebox.showinfo("결과 폴더", str(value))

    def close(self):
        if self.busy:
            messagebox.showinfo("제작 중", "제작이 끝나면 닫을 수 있습니다.")
        elif not self.script.edit_modified() or messagebox.askyesno("종료", "수정한 원고를 저장하지 않고 닫을까요?"):
            self.window.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    Studio(root)
    root.mainloop()
