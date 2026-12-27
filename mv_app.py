"""MC~꽝기 desktop music video workflow."""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from threading import Thread
import tkinter as tk
from tkinter import filedialog as files, messagebox as box, simpledialog
from tkinter.scrolledtext import ScrolledText

import providers
from music_video import analyze, render
from studio import AUDIO, VIDEO, ROOT, media_path


def edit(title, data):
    dialog = tk.Toplevel(root)
    dialog.title(title)
    area = ScrolledText(dialog, width=88, height=26, wrap="word", font=("Malgun Gothic", 11))
    area.pack(fill="both", expand=True)
    area.insert("1.0", json.dumps(data, ensure_ascii=False, indent=2))
    result = []

    def save():
        try:
            result.append(json.loads(area.get("1.0", "end")))
            dialog.destroy()
        except ValueError:
            box.showerror("수정 필요", "JSON 괄호와 쉼표를 확인하세요.", parent=dialog)
    tk.Button(dialog, text="확인하고 계속", command=save).pack(pady=10)
    dialog.grab_set()
    root.wait_window(dialog)
    return result[0] if result else None


def report(text):
    root.after(0, status.set, text)


def task(work, done):
    def finish(value, message):
        for button in buttons:
            button.configure(state="normal")
        if message:
            status.set(message)
            box.showerror("작업 중단", message)
        else:
            status.set("준비")
            done(value)

    def run():
        try:
            value = work()
        except Exception as exc:
            message = str(exc) if type(exc) in (ValueError, RuntimeError, TimeoutError) else type(exc).__name__
            root.after(0, finish, None, message)
        else:
            root.after(0, finish, value, None)
    for button in buttons:
        button.configure(state="disabled")
    Thread(target=run).start()


def create(ai):
    path = files.askopenfilename(title="원곡 선택", filetypes=[("Audio", " ".join("*"+x for x in AUDIO))])
    if not path:
        return
    song = media_path(path, AUDIO)
    clips = []
    if not ai:
        paths = files.askopenfilenames(title="장면 순서대로 영상 선택", filetypes=[("Video", " ".join("*"+x for x in VIDEO))])
        if not paths:
            return
        clips = [media_path(p, VIDEO) for p in paths]
    base = Path("D:/수노") if sys.platform == "win32" and Path("D:/").exists() else ROOT/"output"
    folder = base/song.stem/datetime.now().strftime("%Y%m%d-%H%M%S-%f")

    def review(result):
        cuts, raw = result
        rows = edit("가사 교정 · 시작 초, 종료 초, 가사", raw or [[0, min(4,cuts[-1]), "가사를 입력하세요"]])
        if rows is None:
            return

        def confirm(plan):
            plan = edit("기획 검토 · highlights는 노란색으로 표시할 가사 번호 (1부터)", plan)
            if plan is None:
                return
            if ai and (len(plan["scenes"]) != len(cuts)-1 or not box.askyesno(
                    "유료 생성 승인", f"Veo에 장면 설명을 보내 8초 영상 {len(cuts)-1}개를 유료 생성할까요?")):
                return

            plan["synthetic"] = ai or box.askyesno("합성 콘텐츠", "사실적으로 보이는 합성 영상이나 AI 생성 음원이 포함되어 있나요?")
            def build():
                folder.mkdir(parents=True)
                (folder/"project.json").write_text(json.dumps([cuts, rows, plan], ensure_ascii=False, indent=2), encoding="utf8")
                sources = providers.generate(api, folder, plan["scenes"], report) if ai else clips
                render(folder, song, cuts, sources, rows, plan, report)
                return folder
            task(build, completed)

        if ai:
            if not box.askyesno("Gemini 기획", "곡명, 시간 정보와 가사를 Google에 전송합니다. API 요금이 발생할 수 있습니다. 계속할까요?"):
                return
            key = simpledialog.askstring("Gemini", "API 키 (기존 저장 키 사용 시 빈칸)", show="*")
            if key is None:
                return
            api = providers.client(key.strip())
            status.set("스토리와 게시 문구 작성 중")
            task(lambda: providers.storyboard(api, song.stem, cuts, rows), confirm)
        else:
            lines = [r[2] for r in rows]
            confirm(dict(title=f"MC~꽝기 | {song.stem} (Music Video)",
                         description=f"MC~꽝기의 〈{song.stem}〉\n"+"\n".join(lines[:2]),
                         hashtags=["#MC꽝기", "#뮤직비디오", "#KMusic"],
                         highlights=[i+1 for i,x in enumerate(lines) if lines.count(x)>1] or [1]))
    task(lambda: analyze(song, report), review)


def completed(folder):
    status.set(str(folder))
    if sys.platform == "win32":
        os.startfile(folder)
    box.showinfo("제작 완료", f"{folder}\n영상을 확인한 후 별도로 게시를 승인하세요.")


def upload():
    path = files.askopenfilename(title="완성된 MV.mp4 선택", filetypes=[("MV", "MV.mp4")])
    if not path or Path(path).name != "MV.mp4":
        return
    folder = Path(path).parent
    metadata = folder/"youtube.json"
    if not metadata.is_file():
        box.showerror("게시 중단", "같은 폴더에 youtube.json이 필요합니다.")
        return
    plan = edit("게시 문구 검토", json.loads(metadata.read_text(encoding="utf8")))
    if not plan:
        return
    filename = files.askopenfilename(title="Google 데스크톱 OAuth JSON 선택", filetypes=[("OAuth","*.json")])
    expected = simpledialog.askstring("대상 채널", "MC~꽝기 채널 ID (UC로 시작)")
    if not filename or not expected:
        return
    privacy = simpledialog.askstring("공개 범위", "private 비공개 / unlisted 일부 공개 / public 공개", initialvalue="private")
    if not privacy:
        return

    def connected(pair):
        yt, channel = pair
        def approve(message):
            return str(root.tk.call("tk_messageBox", "-type", "yesno", "-default", "no",
                             "-title", "최종 게시 승인", "-message", message)) == "yes"
        status.set("채널 확인 및 승인 대기")
        task(lambda: providers.publish(yt, channel, expected.strip(), folder, plan, privacy, approve),
             lambda url: box.showinfo("YouTube", url or "게시 취소"))
    status.set("Google 계정 연결 중")
    task(lambda: providers.connect(filename), connected)


def local_login(register=False):
    """Optional convenience lock for this desktop UI, scoped to the current OS user."""
    from argon2 import PasswordHasher
    from argon2.exceptions import VerifyMismatchError
    import keyring

    saved = keyring.get_password(providers.SERVICE, "desktop-login")
    hasher = PasswordHasher()
    if saved:
        name, digest = json.loads(saved)
        username = simpledialog.askstring("로그인", "사용자 이름")
        password = simpledialog.askstring("로그인", "비밀번호", show="*")
        try:
            if not password or not hasher.verify(digest, password) or username != name:
                return False
        except VerifyMismatchError:
            return False
    if register:
        name = simpledialog.askstring("뮤비 창 잠금", "새 사용자 이름")
        if not name:
            return False
        password = simpledialog.askstring("뮤비 창 잠금", "비밀번호 (12자 이상)", show="*")
        if not password or len(password) < 12 or password != simpledialog.askstring(
                "뮤비 창 잠금", "비밀번호 다시 입력", show="*"):
            return False
        keyring.set_password(providers.SERVICE, "desktop-login", json.dumps([name, hasher.hash(password)]))
    return True


def setup_lock():
    if local_login(True):
        box.showinfo("저장 완료", "다음 실행부터 뮤비 창에 로그인합니다.")
    else:
        box.showwarning("변경 취소", "이름과 비밀번호를 확인하세요.")


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    if sys.platform == "win32" and not local_login():
        box.showerror("로그인 실패", "사용자 이름과 비밀번호를 확인하세요.")
        sys.exit(1)
    root.deiconify()
    root.title("MC~꽝기  |  MUSIC VIDEO")
    root.configure(bg="#141827", padx=32, pady=30)
    tk.Label(root, text="MC~꽝기   /   뮤직비디오", bg="#141827", fg="#ffda50",
             font=("Malgun Gothic", 20, "bold")).pack(pady=15)
    buttons = []
    for label, action in [("뮤비 만들어  ·  Gemini + Veo", lambda: create(True)),
                          ("내 영상으로 편집  ·  로컬", lambda: create(False)),
                          ("YouTube  ·  검토 및 게시", upload)]:
        item = tk.Button(root, text=label, width=38, pady=10, command=action, font=("Malgun Gothic", 12))
        item.pack(pady=5)
        buttons.append(item)
    if sys.platform == "win32":
        lock = tk.Button(root, text="뮤비 창 로그인 설정 / 변경", command=setup_lock)
        lock.pack(pady=5)
        buttons.append(lock)
    status = tk.StringVar(value="1920 × 1080   /   원곡 전체   /   MP4 + SRT")
    tk.Label(root, textvariable=status, wraplength=420, bg="#141827", fg="white").pack(pady=14)
    root.protocol("WM_DELETE_WINDOW", lambda: root.destroy() if buttons[0]["state"] == "normal" else root.bell())
    root.mainloop()
