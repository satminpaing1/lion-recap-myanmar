import glob
import os
import platform
import re
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox
import customtkinter as ctk
from PIL import Image, ImageTk
import yt_dlp

# --- Theme & Lion Brand Dark Styling ---
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

BG_DARK = "#0D1117"
CARD_BG = "#161B22"
LION_ORANGE = "#FF7A00"
LION_HOVER = "#E06900"
STOP_RED = "#DA3633"
STOP_HOVER = "#B62324"
TEXT_MUTED = "#8B949E"


class ProcessCancelled(Exception):
    """User က Stop နှိပ်လိုက်တဲ့အခါ အလုပ်ကို ချက်ချင်းရပ်ရန်"""
    pass


def get_app_dir():
    """App (.exe သို့မဟုတ် .py) ရှိနေတဲ့ Folder လမ်းကြောင်းကို ယူရန်"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(".")


def resource_path(relative_path):
    """PyInstaller နဲ့ ထုတ်တဲ့အခါ icon.png နဲ့ ffmpeg.exe ကို ရှာတွေ့စေရန်"""
    base_path = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base_path, relative_path)


def make_safe_folder_name(raw_title, unique_tag=""):
    """ဗီဒီယိုတစ်ခုချင်းစီအတွက် သီးသန့် Folder နာမည်ထုတ်ရန်"""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", raw_title)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")[:50].strip(" .")
    if not cleaned:
        cleaned = "Video"
    tag = unique_tag.strip() or datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{cleaned}_{tag}"


def find_ffmpeg():
    bundled = resource_path("ffmpeg.exe" if platform.system() == "Windows" else "ffmpeg")
    if os.path.isfile(bundled):
        return bundled

    if platform.system() == "Windows":
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        patterns = [
            os.path.join(get_app_dir(), "ffmpeg.exe"),
            os.path.join(local_app_data, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "**", "bin", "ffmpeg.exe"),
            os.path.join(local_app_data, "Microsoft", "WinGet", "Links", "ffmpeg.exe"),
        ]
        for p in patterns:
            matches = glob.glob(p, recursive=True)
            if matches:
                return matches[0]
        return "ffmpeg"
    else:
        for path in [os.path.join(get_app_dir(), "ffmpeg"), "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"]:
            if os.path.isfile(path):
                return path
        return "ffmpeg"


def cleanup_temp_files(app_dir):
    for f in glob.glob(os.path.join(app_dir, "temp_yt_download*")):
        try:
            os.remove(f)
        except OSError:
            pass


class LionRecapApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Lion Recap Myanmar")
        self.geometry("680x590")
        self.resizable(False, False)
        self.configure(fg_color=BG_DARK)

        self.app_dir = get_app_dir()

        # Window & Taskbar Icon သတ်မှတ်ခြင်း
        self.icon_path = resource_path("icon.png")
        if os.path.isfile(self.icon_path):
            try:
                icon_img = ImageTk.PhotoImage(Image.open(self.icon_path))
                self.wm_iconphoto(True, icon_img)
                self._icon_ref = icon_img
            except Exception:
                pass

        self.ffmpeg_exe = find_ffmpeg()
        self.last_output_dir = os.path.join(self.app_dir, "Split_Videos")
        self.is_running = False
        self.cancel_event = threading.Event()
        self.current_process = None

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._build_ui()

    def _on_close(self):
        self.cancel_event.set()
        if self.current_process and self.current_process.poll() is None:
            try:
                self.current_process.terminate()
            except Exception:
                pass
        self.destroy()

    def _build_ui(self):
        # Header with Logo
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=28, pady=(20, 10))

        brand_left = ctk.CTkFrame(header_frame, fg_color="transparent")
        brand_left.pack(side="left")

        if os.path.isfile(self.icon_path):
            logo_pil = Image.open(self.icon_path)
            self.logo_ctk = ctk.CTkImage(light_image=logo_pil, dark_image=logo_pil, size=(44, 44))
            ctk.CTkLabel(brand_left, image=self.logo_ctk, text="").pack(side="left", padx=(0, 12))

        title_box = ctk.CTkFrame(brand_left, fg_color="transparent")
        title_box.pack(side="left")

        ctk.CTkLabel(
            title_box,
            text="LION RECAP MYANMAR",
            font=ctk.CTkFont(family="Segoe UI", size=21, weight="bold"),
            text_color=LION_ORANGE,
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_box,
            text="CMD-Speed HD Splitter • iOS H.264 Ready",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
        ).pack(anchor="w")

        # Input Card
        card = ctk.CTkFrame(self, fg_color=CARD_BG, corner_radius=16, border_width=1, border_color="#30363D")
        card.pack(fill="x", padx=28, pady=10)

        ctk.CTkLabel(
            card, text="YouTube URL or Local Video File", font=ctk.CTkFont(size=13, weight="bold"), text_color="#E6EDF3"
        ).pack(anchor="w", padx=20, pady=(16, 6))

        input_row = ctk.CTkFrame(card, fg_color="transparent")
        input_row.pack(fill="x", padx=20, pady=(0, 14))

        self.source_entry = ctk.CTkEntry(
            input_row,
            placeholder_text="Paste YouTube link here or click Browse...",
            height=40,
            corner_radius=10,
            border_color="#30363D",
            fg_color="#0D1117",
        )
        self.source_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.browse_btn = ctk.CTkButton(
            input_row,
            text="Browse File",
            width=110,
            height=40,
            corner_radius=10,
            fg_color="#21262D",
            hover_color="#30363D",
            border_width=1,
            border_color=LION_ORANGE,
            text_color=LION_ORANGE,
            command=self.browse_file,
        )
        self.browse_btn.pack(side="right")

        # Settings Row
        settings_row = ctk.CTkFrame(card, fg_color="transparent")
        settings_row.pack(fill="x", padx=20, pady=(0, 18))

        min_box = ctk.CTkFrame(settings_row, fg_color="transparent")
        min_box.pack(side="left", padx=(0, 20))
        ctk.CTkLabel(min_box, text="Minutes / Part", font=ctk.CTkFont(size=12), text_color=TEXT_MUTED).pack(anchor="w")
        self.mins_entry = ctk.CTkEntry(min_box, width=90, height=36, corner_radius=8, fg_color="#0D1117", border_color="#30363D")
        self.mins_entry.insert(0, "5")
        self.mins_entry.pack(pady=(4, 0))

        mode_box = ctk.CTkFrame(settings_row, fg_color="transparent")
        mode_box.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(mode_box, text="Split Mode", font=ctk.CTkFont(size=12), text_color=TEXT_MUTED).pack(anchor="w")
        self.mode_var = ctk.StringVar(value="Original Aspect Ratio (CMD Fast Split)")
        self.mode_menu = ctk.CTkOptionMenu(
            mode_box,
            variable=self.mode_var,
            values=[
                "Original Aspect Ratio (CMD Fast Split)",
                "Original (Force iOS Re-encode)",
                "9:16 Black Bars (TikTok)",
                "9:16 Blurred BG (TikTok)",
            ],
            height=36,
            corner_radius=8,
            fg_color="#0D1117",
            button_color="#21262D",
            button_hover_color="#30363D",
        )
        self.mode_menu.pack(fill="x", pady=(4, 0))

        # Action Buttons
        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=28, pady=(8, 10))

        self.start_btn = ctk.CTkButton(
            btn_row,
            text="🚀  START PROCESS",
            height=46,
            corner_radius=12,
            font=ctk.CTkFont(size=15, weight="bold"),
            fg_color=LION_ORANGE,
            hover_color=LION_HOVER,
            text_color="#FFFFFF",
            command=self.start_task,
        )
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.stop_btn = ctk.CTkButton(
            btn_row,
            text="⏹ Stop",
            width=100,
            height=46,
            corner_radius=12,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=STOP_RED,
            hover_color=STOP_HOVER,
            text_color="#FFFFFF",
            state="disabled",
            command=self.stop_task,
        )
        self.stop_btn.pack(side="left", padx=(0, 8))

        self.open_btn = ctk.CTkButton(
            btn_row,
            text="📂 Folder",
            width=110,
            height=46,
            corner_radius=12,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#21262D",
            hover_color="#30363D",
            command=self.open_output_folder,
        )
        self.open_btn.pack(side="right")

        # Progress Bar
        self.progress = ctk.CTkProgressBar(self, height=10, corner_radius=5, progress_color=LION_ORANGE, fg_color="#21262D")
        self.progress.pack(fill="x", padx=28, pady=(6, 10))
        self.progress.set(0)

        # Log Console
        self.log_box = ctk.CTkTextbox(
            self,
            height=180,
            corner_radius=12,
            fg_color="#090C10",
            border_width=1,
            border_color="#30363D",
            font=ctk.CTkFont(family="Consolas", size=12),
            text_color="#C9D1D9",
        )
        self.log_box.pack(fill="both", expand=True, padx=28, pady=(0, 22))
        self.log(f"[Ready] FFmpeg: {self.ffmpeg_exe}")

    def log(self, msg):
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")

    def _update_dl_progress(self, pct, speed_mb, dl_mb, total_mb):
        if self.cancel_event.is_set():
            return
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress.set(pct / 100.0)
        self.start_btn.configure(text=f"⏳  {pct}% ({speed_mb:.1f} MB/s)")
        self.log(f"    Downloading: {pct}%  ({dl_mb:.1f} / {total_mb:.1f} MB • {speed_mb:.2f} MB/s)")

    def browse_file(self):
        path = filedialog.askopenfilename(
            title="Select Video File",
            filetypes=[("Video Files", "*.mp4 *.mkv *.mov *.avi *.webm"), ("All Files", "*.*")],
        )
        if path:
            self.source_entry.delete(0, "end")
            self.source_entry.insert(0, path)

    def open_output_folder(self):
        os.makedirs(self.last_output_dir, exist_ok=True)
        if platform.system() == "Windows":
            os.startfile(self.last_output_dir)
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", self.last_output_dir])

    def start_task(self):
        if self.is_running:
            return
        source = self.source_entry.get().strip().strip('"').strip("'")
        if not source:
            messagebox.showwarning("Missing Input", "Please paste a YouTube link or browse a video file.")
            return

        mins_str = self.mins_entry.get().strip()
        minutes = int(mins_str) if mins_str.isdigit() and int(mins_str) > 0 else 5

        self.is_running = True
        self.cancel_event.clear()
        self.current_process = None
        self.start_btn.configure(state="disabled", text="⏳  STARTING...")
        self.stop_btn.configure(state="normal", text="⏹ Stop")
        self.progress.configure(mode="indeterminate")
        self.progress.start()

        threading.Thread(target=self._run_pipeline, args=(source, minutes, self.mode_var.get()), daemon=True).start()

    def stop_task(self):
        if not self.is_running:
            return
        self.cancel_event.set()
        self.stop_btn.configure(state="disabled", text="Stopping...")
        self.log("[!] Stopping process...")
        if self.current_process and self.current_process.poll() is None:
            try:
                self.current_process.terminate()
            except Exception:
                pass

    def _download_youtube(self, url, temp_file, ffmpeg_dir):
        last_pct = [-5]

        def progress_hook(d):
            if self.cancel_event.is_set():
                raise ProcessCancelled("Download cancelled by user.")
            if d["status"] == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                if total > 0:
                    pct = min(100, int(downloaded * 100 / total))
                    if pct >= last_pct[0] + 5 or pct == 100:
                        last_pct[0] = pct
                        speed = d.get("speed") or 0
                        speed_mb = speed / (1024 * 1024)
                        dl_mb = downloaded / (1024 * 1024)
                        total_mb = total / (1024 * 1024)
                        self.after(0, self._update_dl_progress, pct, speed_mb, dl_mb, total_mb)
            elif d["status"] == "finished":
                last_pct[0] = -5
                self.after(0, self.log, "[*] Stream downloaded. Merging video & audio...")

        # CMD Fast Split (-c copy) နဲ့ iOS Save ၁၀၀% ရအောင် H.264 (avc1) + AAC (mp4a) ကိုပဲ အတိအကျရွေးမယ်
        hd_h264 = (
            "bestvideo[vcodec^=avc1][height>=720][protocol^=http]+bestaudio[acodec^=mp4a][protocol^=http]/"
            "bestvideo[vcodec^=avc1][width>=720][protocol^=http]+bestaudio[acodec^=mp4a][protocol^=http]/"
            "bestvideo[vcodec^=avc1][height>=720]+bestaudio[acodec^=mp4a]/"
            "bestvideo[vcodec^=avc1][width>=720]+bestaudio[acodec^=mp4a]/"
            "bestvideo[height>=720]+bestaudio[ext=m4a]/bestvideo[width>=720]+bestaudio[ext=m4a]"
        )
        any_format = "bestvideo[vcodec^=avc1]+bestaudio[acodec^=mp4a]/bestvideo+bestaudio[ext=m4a]/best"

        base_opts = {
            "format": hd_h264,
            "format_sort": ["vcodec:h264", "res:1080", "acodec:aac", "fps"],
            "outtmpl": temp_file,
            "merge_output_format": "mp4",
            "overwrites": True,
            "noplaylist": True,
            "quiet": True,
            "cachedir": False,
            "source_address": "0.0.0.0",
            "concurrent_fragment_downloads": 8,
            "http_chunk_size": 10485760,
            "socket_timeout": 20,
            "progress_hooks": [progress_hook],
        }
        if ffmpeg_dir:
            base_opts["ffmpeg_location"] = ffmpeg_dir

        attempts = [
            ("Default Client (HD H.264)", {**base_opts}),
            ("Android VR Client (HD)", {**base_opts, "extractor_args": {"youtube": {"player_client": ["android_vr"]}}}),
            ("TV Client (HD)", {**base_opts, "extractor_args": {"youtube": {"player_client": ["tv"]}}}),
            ("Web Safari Client (HD)", {**base_opts, "extractor_args": {"youtube": {"player_client": ["web_safari"]}}}),
            ("Edge Browser (HD)", {**base_opts, "cookiesfrombrowser": ("edge",)}),
            ("Chrome Browser (HD)", {**base_opts, "cookiesfrombrowser": ("chrome",)}),
            ("Fallback (Best Available)", {**base_opts, "format": any_format}),
        ]

        first_error = None
        for label, opts in attempts:
            if self.cancel_event.is_set():
                raise ProcessCancelled("Download cancelled by user.")
            try:
                cleanup_temp_files(self.app_dir)
                last_pct[0] = -5
                self.after(0, self.log, f"[*] Trying {label}...")
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=True)
                    if self.cancel_event.is_set():
                        raise ProcessCancelled("Download cancelled by user.")
                    req = info.get("requested_formats")
                    if req and len(req) >= 2:
                        w = req[0].get("width")
                        h = req[0].get("height")
                        vcodec = (req[0].get("vcodec") or "").lower()
                        acodec = (req[1].get("acodec") or "").lower()
                    else:
                        w = info.get("width")
                        h = info.get("height")
                        vcodec = (info.get("vcodec") or "").lower()
                        acodec = (info.get("acodec") or "").lower()
                    res_text = f"{w}x{h}" if w and h else "HD"
                    return info.get("title", "YouTube_Video"), info.get("id", ""), res_text, vcodec, acodec
            except ProcessCancelled:
                raise
            except Exception as e:
                if self.cancel_event.is_set():
                    raise ProcessCancelled("Download cancelled by user.")
                if first_error is None:
                    first_error = e
                continue

        raise RuntimeError(
            f"YouTube blocked this IP (Bot Check). Please switch VPN server and try again.\n\nDetails: {first_error}"
        )

    def _run_pipeline(self, source, minutes, mode):
        temp_file = os.path.join(self.app_dir, "temp_yt_download.mp4")
        is_url = source.startswith(("http://", "https://"))
        ffmpeg_dir = os.path.dirname(self.ffmpeg_exe) if os.path.isfile(self.ffmpeg_exe) else None
        was_cancelled = False

        try:
            vcodec = ""
            acodec = ""
            if is_url:
                self.after(0, self.log, "\n[*] Downloading YouTube HD video...")
                raw_title, unique_tag, res_text, vcodec, acodec = self._download_youtube(source, temp_file, ffmpeg_dir)
                video_path = temp_file
                self.after(0, self.log, f"[OK] Downloaded ({res_text} • {vcodec}): {raw_title}")
            else:
                if not os.path.isfile(source):
                    raise FileNotFoundError("Selected video file does not exist.")
                raw_title = os.path.splitext(os.path.basename(source))[0]
                unique_tag = datetime.now().strftime("%Y%m%d_%H%M%S")
                video_path = source
                vcodec = "avc1"
                acodec = "mp4a"

            if self.cancel_event.is_set():
                raise ProcessCancelled("Process cancelled by user.")

            folder_name = make_safe_folder_name(raw_title, unique_tag)
            output_dir = os.path.join(self.app_dir, "Split_Videos", folder_name)
            os.makedirs(output_dir, exist_ok=True)
            self.last_output_dir = output_dir
            output_pattern = os.path.join(output_dir, "Part_%02d.mp4")

            self.after(0, lambda: self.start_btn.configure(text="✂️  SPLITTING..."))
            self.after(0, lambda: self.progress.configure(mode="indeterminate"))
            self.after(0, self.progress.start)
            self.after(0, self.log, f"[*] Folder: {folder_name}")

            cmd = [self.ffmpeg_exe, "-y", "-i", video_path]

            if mode == "Original Aspect Ratio (CMD Fast Split)":
                self.after(0, self.log, f"[*] CMD Fast-Splitting (Instant -c copy) every {minutes} min...")
                if "avc1" in vcodec or "h264" in vcodec:
                    cmd += ["-c:v", "copy", "-tag:v", "avc1"]
                else:
                    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-crf", "22", "-tag:v", "avc1"]

                if "mp4a" in acodec or "aac" in acodec:
                    cmd += ["-c:a", "copy"]
                else:
                    cmd += ["-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"]
            else:
                self.after(0, self.log, f"[*] Converting ({mode}) & splitting every {minutes} min...")
                if mode == "9:16 Black Bars (TikTok)":
                    cmd += [
                        "-vf",
                        "scale=1080:1920:force_original_aspect_ratio=decrease,"
                        "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black",
                    ]
                elif mode == "9:16 Blurred BG (TikTok)":
                    cmd += [
                        "-filter_complex",
                        "[0:v]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=10:2,scale=1080:1920[bg];"
                        "[0:v]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2",
                    ]

                cmd += [
                    "-c:v", "libx264",
                    "-profile:v", "high",
                    "-level", "4.1",
                    "-pix_fmt", "yuv420p",
                    "-tag:v", "avc1",
                    "-preset", "ultrafast",
                    "-crf", "22",
                    "-threads", "0",
                    "-c:a", "aac",
                    "-b:a", "128k",
                    "-ar", "44100",
                    "-ac", "2",
                ]

            cmd += [
                "-f", "segment",
                "-segment_time", str(minutes * 60),
                "-segment_start_number", "1",
                "-segment_format_options", "movflags=+faststart",
                "-reset_timestamps", "1",
                output_pattern,
            ]

            creationflags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creationflags,
            )
            self.current_process = process

            last_lines = []
            for line in process.stdout:
                if self.cancel_event.is_set():
                    try:
                        process.terminate()
                    except Exception:
                        pass
                    break
                line = line.strip()
                if line:
                    last_lines.append(line)
                    if len(last_lines) > 10:
                        last_lines.pop(0)
                    if "Opening '" in line and "Part_" in line:
                        part_name = os.path.basename(line.split("'")[1])
                        self.after(0, self.log, f"    ✂️ Creating {part_name}...")

            process.wait()
            self.current_process = None

            if self.cancel_event.is_set():
                raise ProcessCancelled("Splitting cancelled by user.")

            if process.returncode != 0:
                raise RuntimeError("FFmpeg failed:\n" + "\n".join(last_lines[-5:]))

            if is_url:
                cleanup_temp_files(self.app_dir)

            self.after(0, self.log, f"[OK] Finished! Saved to: {output_dir}")
            self.after(0, lambda: messagebox.showinfo("Success", f"All parts are ready!\n\nSaved in:\n{output_dir}"))

        except ProcessCancelled:
            was_cancelled = True
            if is_url:
                cleanup_temp_files(self.app_dir)
            self.after(0, self.log, "[STOPPED] Process cancelled by user.")
        except Exception as e:
            if is_url:
                cleanup_temp_files(self.app_dir)
            self.after(0, self.log, f"[ERROR] {e}")
            self.after(0, lambda: messagebox.showerror("Error", str(e)))
        finally:
            self.current_process = None
            self.after(0, self._reset_ui, was_cancelled)

    def _reset_ui(self, cancelled=False):
        self.is_running = False
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress.set(0 if cancelled else 1)
        self.start_btn.configure(state="normal", text="🚀  START PROCESS")
        self.stop_btn.configure(state="disabled", text="⏹ Stop")


if __name__ == "__main__":
    app = LionRecapApp()
    app.mainloop()