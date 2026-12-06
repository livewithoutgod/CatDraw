# -*- coding: utf-8 -*-
"""
孤独猫抽签筒 V2.0
================================================
相对 V1.0 的主要变化：
  1. 页面只构建一次、切换显隐，不再 destroy 重建（状态不再丢失）。
  2. 规则引擎重写：冷却/不放回/不连续各自独立，奖池枯竭自动放宽，动画减速停止。
  3. 名单中心智能化：手动编辑、去重/排序/打乱、剪贴板导入、档案重命名。
  4. 规则中心智能化：自定义规则参数、冷却池可视化、设置自动持久化。
  5. 语音重构：优先 Edge TTS 在线神经语音（自然），失败自动降级本地语音；
     音色 / 场景 / 文案全部由用户选定，绝不随机；音色全为普通话；纯数字播报自动加「号」；
     在线失败原因写盘并提供「在线自检」按钮，不再静默降级；
     在线音频用唯一临时文件并在播放后卸载，本地语音强制普通话（排除粤语）。
  6. 播报特效可选（11 种，含无）：星光闪烁 / 彩带飘落 / 烟花绽放 / 流星划过 /
     呼吸光晕 / 聚光灯 / 心跳缩放 / 文字弹入 / 彩虹渐变 / 轻柔晃动等。
  7. 抽签历史落盘到 C:/CatDraw/History，可查看、可清空。
  8. 首次运行优先在 C:/CatDraw 建立数据目录，C 盘根目录被拒时退到用户主目录（仍在 C 盘），保证双击即用；最终仍打包为单个 exe。

依赖（见 requirements.txt）：
  customtkinter, edge-tts, pygame, pyttsx3, pandas, python-docx
其中 edge-tts / pygame / pyttsx3 / pandas / python-docx 均为可选，缺失时自动降级。
"""

import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox, filedialog
from pathlib import Path
import json
import random
import threading
import asyncio
import shutil
import sys
import os
import time
from datetime import datetime

# ============================================================
# 全局常量
# ============================================================
VERSION = "2.0"


def _resolve_base_path(primary=None):
    """优先 C:/CatDraw；C 盘根目录被拒时退到用户主目录（仍在 C 盘，且有写权限）。
    用户主目录也不可用时，最后才退到 exe 同目录。保证「双击即用」不受权限策略影响。"""
    primary = Path("C:/CatDraw") if primary is None else Path(primary)
    try:
        primary.mkdir(parents=True, exist_ok=True)
        probe = primary / "_write_test.tmp"
        probe.write_text("ok", encoding="ascii")
        probe.unlink()
        return primary
    except Exception:
        pass
    # 用户主目录：C:\Users\<用户名>，通常在 C 盘且当前用户必有写权限
    home = Path(os.path.expanduser("~")) / "CatDraw"
    try:
        home.mkdir(parents=True, exist_ok=True)
        probe = home / "_write_test.tmp"
        probe.write_text("ok", encoding="ascii")
        probe.unlink()
        return home
    except Exception:
        pass
    # 极端兜底：exe 所在目录（onefile 下 sys.executable 即 exe 本身）
    return Path(getattr(sys, "executable", __file__)).resolve().parent / "CatDraw"


BASE_PATH = _resolve_base_path()
SUB_DIRS = ("Lists", "Config", "History", "Resources")
SETTINGS_FILE = BASE_PATH / "Config" / "settings.json"
HISTORY_FILE = BASE_PATH / "History" / "draw_history.json"

THEME = {
    "bg": "#1e1e1e",
    "sidebar": "#252526",
    "active": "#37373d",
    "accent": "#4ec9b0",
    "text": "#cccccc",
    "highlight": "#dcdcdc",
    "danger": "#f44747",
    "gold": "#fb8500",
    "muted": "#8a8a8a",
    "panel": "#2b2b2b",
}

# 规则预设：repeat=是否放回；cooldown=最近 N 次中奖者不得再中
RULES = {
    "纯随机": {"desc": "完全随机，没有任何限制", "repeat": True, "cooldown": 0},
    "不放回模式": {"desc": "抽中者从池中移除，直到名单抽完", "repeat": False, "cooldown": 0},
    "不连续中奖": {"desc": "同一个选项不会连续两次中奖", "repeat": True, "cooldown": 1},
    "冷却期模式": {"desc": "抽中后需等待 5 次抽取方可再次中奖", "repeat": True, "cooldown": 5},
    "自定义": {"desc": "由你决定放回方式与冷却次数", "repeat": None, "cooldown": None},
}

DEFAULT_SETTINGS = {
    "voice_mode": "在线自然语音",
    "voice_timbre": "云希·活力男声",
    "voice_scene": "标准抽签",
    "voice_phrase": "恭喜，{name}！",   # 用户选定文案，不再随机
    "voice_enabled": True,
    "effect": "星光闪烁",              # 默认换成肉眼可见的特效
    "rule": "纯随机",
    "custom_repeat": True,
    "custom_cooldown": 5,
}

# 旧版 voice_style → 新版音色（用于设置迁移）
LEGACY_STYLE_MAP = {
    "标准男声": "云希·活力男声",
    "亲切女声": "晓晓·温暖女声",
    "灵动童声": "晓双·灵动童声",
    "搞怪猫咪": "搞怪猫咪",
}

# 旧方言音色 → 普通话音色（用户要求全部改成普通话）
DIALECT_TO_MANDARIN = {
    "小北·东北幽默": "小北·幽默男声（普通话）",
    "小妮·陕西乡音": "小妮·轻快女声（普通话）",
}

EFFECTS = (
    "无", "轻柔晃动", "心跳缩放", "文字弹入", "彩虹渐变",
    "呼吸光晕", "星光闪烁", "彩带飘落", "烟花绽放", "流星划过", "聚光灯",
)

# 音色库：Edge 神经音色（在线） / 本地语音候选（离线）
# 全部为普通话音色：不使用任何 zh-HK 粤语 / 方言音色。
# edge 音色名来自 Edge TTS 官方列表，个别音色个别地区网络可能不可用，会自动降级
TIMBRES = {
    "云希·活力男声": {"edge": "zh-CN-YunxiNeural", "rate": "+0%", "pitch": "-3Hz", "local_rate": 165, "local_idx": 0},
    "云健·沉稳男声": {"edge": "zh-CN-YunjianNeural", "rate": "-8%", "pitch": "-10Hz", "local_rate": 145, "local_idx": 0},
    "云扬·新闻男声": {"edge": "zh-CN-YunyangNeural", "rate": "-3%", "pitch": "-4Hz", "local_rate": 155, "local_idx": 0},
    "晓晓·温暖女声": {"edge": "zh-CN-XiaoxiaoNeural", "rate": "-5%", "pitch": "+2Hz", "local_rate": 145, "local_idx": 1},
    "晓伊·甜美女声": {"edge": "zh-CN-XiaoyiNeural", "rate": "+2%", "pitch": "+8Hz", "local_rate": 155, "local_idx": 1},
    # 以下两项用现有音色调参模拟；XiaoxuanNeural / XiaoshuangNeural 已不在官方音色表
    "晓萱·知性女声": {"edge": "zh-CN-XiaoxiaoNeural", "rate": "-8%", "pitch": "-6Hz", "local_rate": 150, "local_idx": 1},
    "晓双·灵动童声": {"edge": "zh-CN-XiaoyiNeural", "rate": "+14%", "pitch": "+28Hz", "local_rate": 205, "local_idx": 1},
    "小北·幽默男声（普通话）": {"edge": "zh-CN-YunxiaNeural", "rate": "+12%", "pitch": "+10Hz", "local_rate": 175, "local_idx": 0},
    "小妮·轻快女声（普通话）": {"edge": "zh-CN-XiaoyiNeural", "rate": "+10%", "pitch": "+12Hz", "local_rate": 175, "local_idx": 1},
    "搞怪猫咪": {"edge": "zh-CN-YunxiNeural", "rate": "+22%", "pitch": "+30Hz", "local_rate": 190, "local_idx": 0},
}

# 播报场景：决定文案语气，与音色独立组合
SCENES = {
    "标准抽签": ["恭喜，{name}！", "本轮的幸运儿是——{name}。", "好手气！抽中的是{name}。"],
    "年会抽奖": ["大奖得主诞生，有请{name}！", "激动人心的时刻，{name}请上台！", "让我们恭喜{name}，抱走大奖！"],
    "课堂点名": ["{name}同学，该你回答啦。", "点到{name}，来说说你的想法。", "下一个，{name}，请起立。"],
    "颁奖时刻": ["荣耀属于{name}！", "恭喜{name}，喜提殊荣！", "掌声送给{name}！"],
    "游戏开黑": ["本局 MVP 是{name}！", "稳了稳了，指挥交给{name}！", "一起冲，{name}带队！"],
    "温柔祝福": ["祝{name}今天好运常伴。", "愿好运眷顾{name}。", "把最美的祝福送给{name}。"],
}

ctk.set_appearance_mode("Dark")


# ============================================================
# 工具函数
# ============================================================
def blend_hex(c1, c2, t):
    """把 c1 向 c2 混合 t (0~1)，返回 #RRGGBB"""
    try:
        a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
        return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
    except Exception:
        return c1


# ============================================================
# 数据层：档案 / 设置 / 历史
# ============================================================
class DataStore:
    def __init__(self, base):
        self.base = base

    @property
    def lists_dir(self):
        return self.base / "Lists"

    def archives(self):
        if not self.lists_dir.exists():
            return []
        return sorted(self.lists_dir.glob("*.json"), key=lambda p: p.name)

    def save_archive(self, name, items):
        path = self.lists_dir / f"{name}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        return path

    def load_archive(self, path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [str(x).strip() for x in data if str(x).strip()]

    def load_settings(self):
        result = dict(DEFAULT_SETTINGS)
        try:
            if SETTINGS_FILE.exists():
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    result.update(json.load(f))
        except Exception:
            pass
        return result

    def save_settings(self, settings):
        try:
            SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(settings, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def load_history(self):
        try:
            if HISTORY_FILE.exists():
                with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return []

    def append_history(self, record):
        try:
            data = self.load_history()
            data.insert(0, record)
            data = data[:1000]
            HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def clear_history(self):
        try:
            if HISTORY_FILE.exists():
                HISTORY_FILE.unlink()
        except Exception:
            pass


# ============================================================
# 语音引擎：Edge TTS 优先，本地 pyttsx3 降级
# ============================================================
class VoiceEngine:
    def __init__(self):
        self.last_error = ""
        # 并发保护：同一时刻只有一个线程访问音频硬件 / COM 语音引擎
        self._lock = threading.Lock()
        # 自增任务号：新播报抢占旧播报
        self._speech_seq = 0

    def _stop_current(self):
        """抢占：立即打断正在播放的 pygame 音频（不持锁，pygame 自有全局状态）"""
        try:
            import pygame
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
        except Exception:
            pass

    def _is_stale(self, seq):
        """判断该任务是否已被更新的播报取代"""
        return seq is not None and seq != self._speech_seq

    @staticmethod
    def spoken_name(name):
        """纯数字序号播报时补「号」，避免念成干巴巴的数字"""
        s = str(name).strip()
        if s.isdigit() and not s.endswith("号"):
            return s + "号"
        return s

    def build_text(self, scene, name, remaining=None, phrase=None):
        """用用户选定的文案，不做任何随机；数字自动加「号」"""
        phrases = list(SCENES.get(scene, SCENES["标准抽签"]))
        template = phrase if phrase in phrases else phrases[0]
        text = template.format(name=self.spoken_name(name))
        if remaining == 0:
            text += " 本轮名单已经抽完啦。"
        return text

    @staticmethod
    def _log_error(msg):
        """把在线语音失败原因写盘，便于排查（不弹窗打扰用户）"""
        try:
            p = BASE_PATH / "Config" / "tts_error.log"
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
            if p.stat().st_size > 200_000:
                lines = p.read_text(encoding="utf-8").splitlines()[-200:]
                p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except Exception:
            pass

    def speak(self, text, timbre, mode, status_cb=None):
        """后台线程调用：新播报先抢占旧播报，再串行完成合成与播放"""
        # 抢占：任务号自增 + 立即打断当前 pygame 播放
        self._speech_seq += 1
        seq = self._speech_seq
        self._stop_current()

        # 合成前检查：已被更新任务取代则直接跳过
        if self._is_stale(seq):
            return False

        if mode == "在线自然语音":
            ok, err = self._speak_edge(text, timbre, seq=seq)
            if ok:
                self.last_error = ""
                if status_cb and not self._is_stale(seq):
                    status_cb("语音：在线播报完成")
                return True
            self.last_error = err
            self._log_error(f"[在线失败] {timbre}: {err}")
            if status_cb and not self._is_stale(seq):
                short = err.split(":")[0][:40]
                status_cb(f"语音：在线失败（{short}），已切换本地")
        else:
            if status_cb:
                status_cb("语音：本地播报中…")

        # 在线合成期间可能已被抢占，降级前再查一次
        if self._is_stale(seq):
            return False
        ok, err = self._speak_local(text, timbre, seq=seq)
        if status_cb and not self._is_stale(seq):
            status_cb("语音：播报完成" if ok else f"语音：本地也失败（{err[:40]}）")
        return ok

    def check_online(self, timbre):
        """供规则页「在线自检」调用，返回 (是否成功, 错误说明)"""
        ok, err = self._speak_edge("在线语音自检成功", timbre)
        if ok:
            self.last_error = ""
        else:
            self.last_error = err
            self._log_error(f"[在线自检失败] {timbre}: {err}")
        return ok, err

    def _speak_edge(self, text, timbre, seq=None):
        try:
            import edge_tts
            cfg = TIMBRES.get(timbre, TIMBRES["云希·活力男声"])
            # 每次用唯一文件名：pygame 播放后会锁住 mp3，复用同名文件会 PermissionError
            tmp = BASE_PATH / "Resources" / (
                f"_tts_{datetime.now().strftime('%H%M%S%f')}_{random.randint(100, 999)}.mp3"
            )
            tmp.parent.mkdir(parents=True, exist_ok=True)

            async def _gen():
                comm = edge_tts.Communicate(
                    text, cfg["edge"], rate=cfg["rate"], pitch=cfg["pitch"]
                )
                await comm.save(str(tmp))

            # 合成前（后台线程）检查是否已被新任务取代
            if self._is_stale(seq):
                return False, "已被新播报取代"
            asyncio.run(_gen())
            if not tmp.exists() or tmp.stat().st_size < 1000:
                return False, "合成音频为空"
            # 合成耗时，播放前复查；持锁播放，避免与其他线程混音
            if self._is_stale(seq):
                return False, "已被新播报取代"
            with self._lock:
                if self._is_stale(seq):
                    return False, "已被新播报取代"
                result = self._play_mp3(str(tmp))
            try:
                tmp.unlink()
            except Exception:
                pass
            return result
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"

    @staticmethod
    def _play_mp3(path):
        try:
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(path)
            pygame.mixer.music.play()
            clock = pygame.time.Clock()
            while pygame.mixer.music.get_busy():
                clock.tick(10)
            return True, ""
        except Exception as e:
            return False, f"播放失败 {type(e).__name__}: {e}"
        finally:
            # 关键：卸载音频，释放文件句柄，否则该 mp3 会被持续占用
            try:
                import pygame
                pygame.mixer.music.unload()
            except Exception:
                pass

    def _speak_local(self, text, timbre, seq=None):
        # pyttsx3 / SAPI5 基于 COM，必须串行且单次 CoInitialize/CoUninitialize 配对
        if self._is_stale(seq):
            return False, "已被新播报取代"
        with self._lock:
            if self._is_stale(seq):
                return False, "已被新播报取代"
            com_ready = False
            try:
                try:
                    import pythoncom
                    pythoncom.CoInitialize()
                    com_ready = True
                except Exception:
                    pass  # 非 Windows 或无 pywin32 时忽略，pyttsx3 可能仍可用
                return self._speak_local_locked(text, timbre)
            except Exception as e:
                return False, f"{type(e).__name__}: {e}"
            finally:
                if com_ready:
                    try:
                        pythoncom.CoUninitialize()
                    except Exception:
                        pass

    @staticmethod
    def _speak_local_locked(text, timbre):
        """已在 _lock 内、且已完成 COM 初始化时调用"""
        try:
            import pyttsx3
            cfg = TIMBRES.get(timbre, TIMBRES["云希·活力男声"])
            engine = pyttsx3.init()
            engine.setProperty("rate", cfg["local_rate"])
            voices = engine.getProperty("voices")

            def voice_text(v):
                languages = getattr(v, "languages", None) or []
                if isinstance(languages, (bytes, str)):
                    languages = [languages]
                parts = [str(v.name), str(getattr(v, "id", "")),
                         " ".join(str(x) for x in languages)]
                return " ".join(parts).lower()

            # 绝不选粤语/港台声音：Tracy、Danny、HongKong、Cantonese、zh-HK
            def is_cantonese(v):
                t = voice_text(v)
                return any(k in t for k in ("zh-hk", "hongkong", "hong kong",
                                            "cantonese", "tracy", "danny", "yue "))

            # 普通话优先：zh-CN / Simplified / Huihui / Yaoyao / Kangkang
            def is_mandarin(v):
                t = voice_text(v)
                return any(k in t for k in ("zh-cn", "simplified", "huihui",
                                            "yaoyao", "kangkang"))

            mandarin = [v for v in voices if is_mandarin(v) and not is_cantonese(v)]
            if not mandarin:
                mandarin = [v for v in voices
                            if "chinese" in voice_text(v) and not is_cantonese(v)]
            if mandarin:
                engine.setProperty("voice", mandarin[min(cfg["local_idx"], len(mandarin) - 1)].id)
            engine.say(text)
            engine.runAndWait()
            return True, ""
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"


# ============================================================
# 特效引擎：覆盖在舞台上的轻量动画
# ============================================================
class EffectEngine:
    def __init__(self, stage, winner_label):
        self.stage = stage
        self.label = winner_label
        # 关键修复：canvas 必须放在中奖文字【下方】。
        # 旧版 canvas 覆盖在 label 之上且背景不透明，把文字直接挡住了。
        self.canvas = tk.Canvas(stage, highlightthickness=0, bd=0, bg=THEME["bg"])
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        # 关键：绝不能 lower 这张画布。CTkFrame 内部自带一张背景 Canvas，
        # 一旦 lower 就会被压到那张背景下面，所有画布特效（光晕/星光/彩带等）
        # 全部看不见——只有直接改文字的前四项有效。
        # 画布比 label 晚创建，本就在上层；只需把文字抬到最上层即可。
        # （tk.Canvas.lower 是 tag_lower 别名，也不能用来调控件层级。）
        self.label.tkraise()
        self.jobs = []
        self.running = False
        self.particles = []
        self.base_font = None

    def _later(self, ms, fn):
        self.jobs.append(self.stage.after(ms, fn))

    def stop(self):
        for aid in self.jobs:
            try:
                self.stage.after_cancel(aid)
            except Exception:
                pass
        self.jobs.clear()
        self.canvas.delete("all")
        try:
            self.label.place_configure(x=0, y=0)
        except Exception:
            pass
        # 复位文字缩放 / 颜色 / 大小
        try:
            if self.base_font:
                self.label.configure(font=self.base_font)
        except Exception:
            pass
        try:
            self.label.configure(text_color=THEME["accent"])
        except Exception:
            pass
        self.particles.clear()
        self.running = False

    def play(self, name):
        self.stop()
        if not name or name == "无":
            return
        self.running = True
        method = {
            "轻柔晃动": self._fx_shake,
            "心跳缩放": self._fx_heartbeat,
            "文字弹入": self._fx_pop_in,
            "彩虹渐变": self._fx_rainbow,
            "呼吸光晕": self._fx_glow,
            "星光闪烁": self._fx_stars,
            "彩带飘落": self._fx_confetti,
            "烟花绽放": self._fx_firework,
            "流星划过": self._fx_meteor,
            "聚光灯": self._fx_spotlight,
        }.get(name)
        if method:
            method()

    # --- 心跳缩放：文字大小规律脉动 ---
    def _fx_heartbeat(self):
        if self.base_font is None:
            self.base_font = self.label.cget("font")
        size = self.base_font[1] if isinstance(self.base_font, tuple) else 128
        beats = [0, 0.20, 0, 0.14, 0, 0.28, 0, 0.16, 0, 0.22, 0]

        def step(i):
            if not self.running:
                return
            if i >= len(beats):
                self.stop()
                return
            s = int(size * (1 + beats[i]))
            self.label.configure(font=("微软雅黑", s, "bold"))
            self._later(110, lambda: step(i + 1))

        step(0)

    # --- 文字弹入：从大到小回弹 ---
    def _fx_pop_in(self):
        if self.base_font is None:
            self.base_font = self.label.cget("font")
        size = self.base_font[1] if isinstance(self.base_font, tuple) else 128
        frames = [2.6, 2.0, 1.55, 1.2, 0.88, 1.15, 0.94, 1.06, 1.0]

        def step(i):
            if not self.running:
                return
            if i >= len(frames):
                self.stop()
                return
            s = max(8, int(size * frames[i]))
            self.label.configure(font=("微软雅黑", s, "bold"))
            self._later(85, lambda: step(i + 1))

        step(0)

    # --- 彩虹渐变：文字颜色循环 ---
    def _fx_rainbow(self):
        if self.base_font is None:
            self.base_font = self.label.cget("font")
        size = self.base_font[1] if isinstance(self.base_font, tuple) else 128
        colors = ["#ff6b6b", "#ffd93d", "#4ec9b0", "#4dabf7", "#b197fc",
                  "#ff922b", "#f783ac", "#ffffff", "#ff6b6b", "#4ec9b0"]

        def step(i):
            if not self.running:
                return
            if i >= len(colors):
                self.stop()
                return
            self.label.configure(text_color=colors[i])
            s = int(size * (1.12 if i % 2 else 1.0))
            self.label.configure(font=("微软雅黑", s, "bold"))
            self._later(130, lambda: step(i + 1))

        step(0)

    # --- 烟花绽放：中心向外迸发 + 重力 ---
    def _fx_firework(self):
        w = self.canvas.winfo_width() or 800
        h = self.canvas.winfo_height() or 500
        cx, cy = w / 2, h * 0.42
        palette = ["#ff6b6b", "#ffd93d", "#4ec9b0", "#4dabf7", "#b197fc", "#ffffff"]
        for _ in range(150):
            ang = random.random() * 6.28318
            spd = random.uniform(2.5, 7.5)
            self.particles.append({
                "x": cx, "y": cy,
                "vx": __import__("math").cos(ang) * spd,
                "vy": __import__("math").sin(ang) * spd,
                "size": random.randint(3, 8),
                "color": random.choice(palette),
                "gravity": 0.10,
            })
        frame = {"i": 0}

        def step():
            if not self.running:
                return
            self.canvas.delete("fx")
            alive = 0
            for p in self.particles:
                p["x"] += p["vx"]
                p["y"] += p["vy"]
                p["vy"] += p["gravity"]
                p["vx"] *= 0.985
                if 0 < p["y"] < h:
                    alive += 1
                    self.canvas.create_oval(
                        p["x"] - p["size"], p["y"] - p["size"],
                        p["x"] + p["size"], p["y"] + p["size"],
                        fill=p["color"], outline="", tags="fx")
            frame["i"] += 1
            if alive == 0 or frame["i"] > 120:
                self.stop()
                return
            self._later(22, step)

        step()

    # --- 流星划过：斜向光点带尾迹 ---
    def _fx_meteor(self):
        w = self.canvas.winfo_width() or 800
        h = self.canvas.winfo_height() or 500
        meteors = [
            {"x": -120, "y": random.uniform(10, h * 0.72), "delay": d * 7,
             "len": random.randint(80, 160), "step": random.randint(18, 28)}
            for d in range(8)
        ]
        frame = {"i": 0}

        def step():
            if not self.running:
                return
            self.canvas.delete("fx")
            for m in meteors:
                if frame["i"] < m["delay"]:
                    continue
                m["x"] += m["step"]
                m["y"] += m["step"] * 0.32
                if -160 < m["x"] < w + 60:
                    self.canvas.create_line(
                        m["x"] - m["len"], m["y"] - m["len"] * 0.32,
                        m["x"], m["y"], fill="#bfe9ff", width=5, tags="fx")
                    self.canvas.create_oval(
                        m["x"] - 7, m["y"] - 7, m["x"] + 7, m["y"] + 7,
                        fill="#ffffff", outline="", tags="fx")
            frame["i"] += 1
            if frame["i"] > 120:
                self.stop()
                return
            self._later(20, step)

        step()

    # --- 轻柔晃动 ---
    def _fx_shake(self):
        # 加大幅度，否则实际几乎看不出来
        steps = [(30, 0), (-26, 6), (22, -6), (-19, 5), (16, 0), (-13, -5),
                 (10, 5), (-8, 0), (6, -3), (-4, 3), (0, 0)]

        def step(i):
            if not self.running:
                return
            if i >= len(steps):
                self.stop()
                return
            dx, dy = steps[i]
            self.label.place_configure(x=dx, y=dy)
            self._later(40, lambda: step(i + 1))

        step(0)

    # --- 呼吸光晕 ---
    def _fx_glow(self):
        import math
        shades = [
            THEME["accent"],
            THEME["gold"],
            THEME["highlight"],
            "#ffffff",
        ]
        frame = {"i": 0}

        def step():
            if not self.running:
                return
            if frame["i"] >= 22:
                self.stop()
                return
            w = self.canvas.winfo_width() or 800
            h = self.canvas.winfo_height() or 500
            cx, cy = w / 2, h * 0.42
            r = 140 + 90 * (0.5 - 0.5 * math.cos(frame["i"] / 22 * 2 * 3.14159))
            self.canvas.delete("fx")
            for idx, color in enumerate(shades):
                rr = r + (3 - idx) * 22
                self.canvas.create_oval(cx - rr, cy - rr * 0.62, cx + rr, cy + rr * 0.62,
                                        outline=color, width=4, tags="fx")
            frame["i"] += 1
            self._later(60, step)

        step()

    # --- 星光闪烁 ---
    def _fx_stars(self):
        w = self.canvas.winfo_width() or 800
        h = self.canvas.winfo_height() or 500
        stars = []
        for _ in range(60):
            x = random.uniform(w * 0.06, w * 0.94)
            y = random.uniform(h * 0.06, h * 0.88)
            stars.append((x, y, random.randint(4, 10), random.random() * 6))
        frame = {"i": 0}

        def step():
            if not self.running:
                return
            if frame["i"] >= 30:
                self.stop()
                return
            self.canvas.delete("fx")
            for x, y, size, phase in stars:
                bright = (frame["i"] + phase) % 6 < 3
                color = "#ffffff" if bright else THEME["gold"]
                self.canvas.create_oval(x - size, y - size, x + size, y + size,
                                        fill=color, outline="", tags="fx")
                if bright:
                    self.canvas.create_oval(x - size * 0.4, y - size * 0.4,
                                            x + size * 0.4, y + size * 0.4,
                                            fill="#ffffff", outline="", tags="fx")
            frame["i"] += 1
            self._later(50, step)

        step()

    # --- 彩带飘落 ---
    def _fx_confetti(self):
        w = self.canvas.winfo_width() or 800
        h = self.canvas.winfo_height() or 500
        colors = [THEME["accent"], THEME["gold"], THEME["highlight"], "#ffffff", "#f783ac", "#4dabf7"]
        for _ in range(90):
            self.particles.append({
                "x": random.uniform(0, w),
                "y": random.uniform(-h * 0.6, 0),
                "vx": random.uniform(-1.4, 1.4),
                "vy": random.uniform(2.4, 5.0),
                "size": random.randint(5, 12),
                "color": random.choice(colors),
            })
        frame = {"i": 0}

        def step():
            if not self.running:
                return
            self.canvas.delete("fx")
            alive = 0
            for p in self.particles:
                p["x"] += p["vx"]
                p["y"] += p["vy"]
                if p["y"] < h:
                    alive += 1
                    self.canvas.create_rectangle(
                        p["x"], p["y"], p["x"] + p["size"], p["y"] + p["size"] * 1.6,
                        fill=p["color"], outline="", tags="fx")
            frame["i"] += 1
            if alive == 0 or frame["i"] > 200:
                self.stop()
                return
            self._later(20, step)

        step()

    # --- 聚光灯 ---
    def _fx_spotlight(self):
        shades = [blend_hex(THEME["bg"], THEME["gold"], 0.60),
                  blend_hex(THEME["bg"], THEME["accent"], 0.45)]
        frame = {"i": 0}

        def step():
            if not self.running:
                return
            if frame["i"] >= 26:
                self.stop()
                return
            w = self.canvas.winfo_width() or 800
            h = self.canvas.winfo_height() or 500
            cx, cy = w / 2, h * 0.42
            t = frame["i"] / 25
            r = 30 + 330 * (t if t < 0.62 else (1 - (t - 0.62) / 0.38))
            self.canvas.delete("fx")
            self.canvas.create_oval(cx - r, cy - r * 0.7, cx + r, cy + r * 0.7,
                                    fill=shades[0], outline=THEME["gold"], width=4, tags="fx")
            self.canvas.create_oval(cx - r * 0.72, cy - r * 0.5, cx + r * 0.72, cy + r * 0.5,
                                    fill=shades[1], outline=THEME["accent"], width=3, tags="fx")
            frame["i"] += 1
            self._later(58, step)

        step()


# ============================================================
# 主程序
# ============================================================
class CatDrawApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(f"🐈 孤独猫抽签筒 V{VERSION}")
        self.geometry("1100x750")
        self.minsize(900, 640)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        for sub in SUB_DIRS:
            try:
                (BASE_PATH / sub).mkdir(parents=True, exist_ok=True)
            except Exception:
                pass

        self.store = DataStore(BASE_PATH)
        self.settings = self.store.load_settings()
        # 旧版设置迁移：voice_style → voice_timbre + 默认场景
        old_style = self.settings.get("voice_style")
        if old_style:
            self.settings["voice_timbre"] = LEGACY_STYLE_MAP.get(old_style, "云希·活力男声")
            self.settings.setdefault("voice_scene", "标准抽签")
            self.settings.pop("voice_style", None)
            self.store.save_settings(self.settings)
        self.settings.setdefault("voice_timbre", "云希·活力男声")
        self.settings.setdefault("voice_scene", "标准抽签")
        # 旧方言音色自动迁移为普通话音色，避免下拉框显示无效项
        old_timbre = self.settings.get("voice_timbre")
        if old_timbre in DIALECT_TO_MANDARIN:
            self.settings["voice_timbre"] = DIALECT_TO_MANDARIN[old_timbre]
        scene = self.settings.get("voice_scene", "标准抽签")
        scene_phrases = SCENES.get(scene, SCENES["标准抽签"])
        if self.settings.get("voice_phrase") not in scene_phrases:
            self.settings["voice_phrase"] = scene_phrases[0]
        # 旧默认「轻柔晃动」幅度极小，用户反馈看不到；一次性迁移到可见特效
        if self.settings.get("effect") == "轻柔晃动" and not self.settings.get("_fx_default_migrated"):
            self.settings["effect"] = "星光闪烁"
            self.settings["_fx_default_migrated"] = True
        self.store.save_settings(self.settings)

        # 核心状态（收敛在 app 上，不再散落各处）
        self.draw_list = []
        self.temp_list = []
        self.current_list_name = "未命名"
        self.rolling = False
        self.after_id = None
        self.tick = 0
        self.last_winner = None
        self.cooldown_list = []
        self.selected_rule = self.settings.get("rule", "纯随机")
        if self.selected_rule not in RULES:
            self.selected_rule = "纯随机"
        self.custom_repeat = bool(self.settings.get("custom_repeat", True))
        self.custom_cooldown = int(self.settings.get("custom_cooldown", 5))
        self.current_page = "welcome"
        # 启停防抖：忽略 250ms 内的重复触发（手抖双击空格等）
        self._last_toggle_ts = 0.0
        self.voice = VoiceEngine()

        self.build_ui()
        self.show_frame("welcome")
        self.bind("<space>", self.on_space)

    # ------------------------------------------------------------
    # UI 骨架
    # ------------------------------------------------------------
    def build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # 左侧导航
        self.nav = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=THEME["sidebar"])
        self.nav.grid(row=0, column=0, sticky="nsew")
        ctk.CTkLabel(self.nav, text="🐈 孤独猫抽签", font=("微软雅黑", 23, "bold"),
                     text_color=THEME["accent"]).pack(pady=(38, 6))
        ctk.CTkLabel(self.nav, text=f"V{VERSION}", font=("微软雅黑", 11),
                     text_color=THEME["muted"]).pack(pady=(0, 34))

        style = {"height": 48, "fg_color": "transparent", "text_color": THEME["text"],
                 "hover_color": THEME["active"], "anchor": "w", "font": ("微软雅黑", 15)}
        self.nav_buttons = {}
        self.nav_buttons["draw"] = ctk.CTkButton(
            self.nav, text=" 🎯 抽签大厅", command=lambda: self.show_frame("draw"), **style)
        self.nav_buttons["draw"].pack(fill="x", padx=15, pady=6)
        self.nav_buttons["list"] = ctk.CTkButton(
            self.nav, text=" 📝 名单配置", command=self.open_list_config_dialog, **style)
        self.nav_buttons["list"].pack(fill="x", padx=15, pady=6)
        self.nav_buttons["rule"] = ctk.CTkButton(
            self.nav, text=" ⚙️ 规则设置", command=lambda: self.show_frame("rule"), **style)
        self.nav_buttons["rule"].pack(fill="x", padx=15, pady=6)
        self.nav_buttons["history"] = ctk.CTkButton(
            self.nav, text=" 📊 抽签记录", command=lambda: self.show_frame("history"), **style)
        self.nav_buttons["history"].pack(fill="x", padx=15, pady=6)
        ctk.CTkLabel(self.nav, text="空格键：开始 / 停止", font=("微软雅黑", 11),
                     text_color=THEME["muted"]).pack(side="bottom", pady=24)

        # 右侧主舞台：所有页面只建一次
        self.main = ctk.CTkFrame(self, fg_color=THEME["bg"], corner_radius=0)
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.grid_columnconfigure(0, weight=1)
        self.main.grid_rowconfigure(0, weight=1)

        self.pages = {}
        for key, builder in (("welcome", self.build_welcome), ("draw", self.build_draw),
                             ("rule", self.build_rule), ("history", self.build_history)):
            frame = ctk.CTkFrame(self.main, fg_color=THEME["bg"], corner_radius=0)
            frame.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = frame
            builder(frame)

    def show_frame(self, page):
        if self.current_page == "draw" and page != "draw":
            self.effect.stop()
        self.current_page = page
        self.pages[page].tkraise()
        for name, btn in self.nav_buttons.items():
            active = (name == page)
            btn.configure(fg_color=THEME["active"] if active else "transparent")
        if page == "draw":
            self.refresh_draw_status()
        elif page == "welcome":
            self.refresh_welcome()
        elif page == "rule":
            # 冷却池在抽签时变化，切回规则页需同步最新状态
            self.refresh_cooldown_label()
        elif page == "history":
            self.refresh_history()

    def on_space(self, event):
        w = event.widget
        if "Entry" in type(w).__name__ or "Textbox" in type(w).__name__ or "Button" in type(w).__name__:
            return
        if self.current_page == "draw":
            self.toggle_rolling()

    def on_close(self):
        self.rolling = False
        if self.after_id:
            try:
                self.after_cancel(self.after_id)
            except Exception:
                pass
        if hasattr(self, "effect"):
            self.effect.stop()
        self.destroy()

    # ------------------------------------------------------------
    # 欢迎页
    # ------------------------------------------------------------
    def build_welcome(self, parent):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.pack(expand=True)
        ctk.CTkLabel(box, text="准备好开始一段惊喜了吗？", font=("微软雅黑", 34),
                     text_color=THEME["text"]).pack(pady=(0, 12))
        ctk.CTkLabel(box, text="配置名单 → 选择规则 → 开抽", font=("微软雅黑", 16),
                     text_color=THEME["muted"]).pack(pady=(0, 36))

        self.welcome_card = ctk.CTkFrame(box, fg_color=THEME["sidebar"], corner_radius=12)
        self.welcome_card.pack(padx=40, pady=10, fill="x")
        self.welcome_info = ctk.CTkLabel(self.welcome_card, text="", font=("微软雅黑", 15),
                                         text_color=THEME["highlight"], justify="left")
        self.welcome_info.pack(padx=26, pady=22, anchor="w")

        ctk.CTkButton(box, text="🚀 前往抽签大厅", width=240, height=54, corner_radius=10,
                      fg_color=THEME["accent"], text_color="#1e1e1e",
                      font=("微软雅黑", 18, "bold"),
                      command=lambda: self.show_frame("draw")).pack(pady=36)

    def refresh_welcome(self):
        text = (f"当前池内      {len(self.draw_list)} 项\n"
                f"抽签规则      {self.selected_rule}\n"
                f"语音方案      {self.settings.get('voice_mode')}\n"
                f"音色 / 场景   {self.settings.get('voice_timbre')} / {self.settings.get('voice_scene')}\n"
                f"播报特效      {self.settings.get('effect')}\n"
                f"数据目录      {BASE_PATH}")
        self.welcome_info.configure(text=text)

    # ------------------------------------------------------------
    # 抽签大厅
    # ------------------------------------------------------------
    def build_draw(self, parent):
        draw_box = ctk.CTkFrame(parent, fg_color="transparent")
        draw_box.pack(fill="both", expand=True)

        stage = ctk.CTkFrame(draw_box, fg_color="transparent")
        stage.pack(fill="both", expand=True)
        self.winner_var = ctk.StringVar(value="等待开始")
        self.lbl_winner = ctk.CTkLabel(stage, textvariable=self.winner_var,
                                       font=("微软雅黑", 128, "bold"),
                                       text_color=THEME["accent"])
        self.lbl_winner.place(relx=0.5, rely=0.42, anchor="center")
        self.effect = EffectEngine(stage, self.lbl_winner)

        bottom = ctk.CTkFrame(draw_box, fg_color="transparent")
        bottom.pack(fill="x", padx=20, pady=(0, 34))
        self.btn_action = ctk.CTkButton(
            bottom, text="🚀 开始滚动", width=280, height=72, corner_radius=10,
            fg_color=THEME["accent"], text_color="#1e1e1e",
            font=("微软雅黑", 25, "bold"), command=self.toggle_rolling)
        self.btn_action.pack(pady=(0, 18))

        row = ctk.CTkFrame(bottom, fg_color="transparent")
        row.pack()
        self.lbl_status = ctk.CTkLabel(row, text="", font=("微软雅黑", 15), text_color=THEME["text"])
        self.lbl_status.pack(side="left", padx=14)
        self.lbl_effect = ctk.CTkLabel(row, text="", font=("微软雅黑", 15), text_color=THEME["text"])
        self.lbl_effect.pack(side="left", padx=14)
        ctk.CTkLabel(row, text="切换：", font=("微软雅黑", 13), text_color=THEME["muted"]).pack(
            side="left", padx=(2, 0))
        self.effect_draw_var = ctk.StringVar(value=self.settings.get("effect", "无"))
        ctk.CTkOptionMenu(row, variable=self.effect_draw_var, values=list(EFFECTS),
                          fg_color=THEME["active"], button_color=THEME["accent"],
                          button_hover_color=THEME["accent"], width=128,
                          command=self.on_effect_pick).pack(side="left", padx=6)
        self.lbl_voice = ctk.CTkLabel(bottom, text="", font=("微软雅黑", 12), text_color=THEME["muted"])
        self.lbl_voice.pack(pady=(10, 0))

    def refresh_draw_status(self):
        self.lbl_status.configure(text=f"当前池内：{len(self.draw_list)} 项　|　规则：{self.selected_rule}")
        self.lbl_effect.configure(text=f"特效：{self.settings.get('effect')}")
        if hasattr(self, "effect_draw_var"):
            self.effect_draw_var.set(self.settings.get("effect", "无"))
        mode = "播报开启" if self.settings.get("voice_enabled") else "播报关闭"
        self.lbl_voice.configure(
            text=f"语音：{mode} · {self.settings.get('voice_mode')} · "
                 f"{self.settings.get('voice_timbre')} · {self.settings.get('voice_scene')}")

    def toggle_rolling(self):
        # 防抖：250ms 内的重复触发直接忽略，避免刚停下又被立刻启动
        now = time.monotonic()
        if now - self._last_toggle_ts < 0.25:
            return
        self._last_toggle_ts = time.monotonic()
        if not self.draw_list:
            messagebox.showwarning("提示", "池内无数据，请先在【名单配置】里生成或载入名单。")
            return
        if not self.rolling:
            self.rolling = True
            self.tick = 0
            self.btn_action.configure(text="🛑 停止", fg_color=THEME["danger"])
            self.effect.stop()
            self.update_animation()
        else:
            self.rolling = False
            if self.after_id:
                try:
                    self.after_cancel(self.after_id)
                except Exception:
                    pass
                self.after_id = None
            self.btn_action.configure(text="🚀 开始滚动", fg_color=THEME["accent"])
            winner, note = self.draw_logic()
            self.winner_var.set(winner)
            self.refresh_draw_status()
            if note:
                self.lbl_status.configure(text=f"当前池内：{len(self.draw_list)} 项　|　{note}")

            # 历史落盘
            self.store.append_history({
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "winner": winner,
                "rule": self.selected_rule,
                "pool_after": len(self.draw_list),
                "list": self.current_list_name,
            })

            # 特效（可选）
            eff = self.settings.get("effect", "无")
            self.effect.play(eff)
            if eff != "无":
                self.lbl_effect.configure(text=f"特效：{eff}（播放中）")
                self.after(2600, self.refresh_draw_status)

            # 语音（可选）
            if self.settings.get("voice_enabled", True):
                text = self.voice.build_text(
                    self.settings.get("voice_scene", "标准抽签"), winner,
                    remaining=len(self.draw_list),
                    phrase=self.settings.get("voice_phrase"))
                def run():
                    self.voice.speak(text, self.settings.get("voice_timbre", "云希·活力男声"),
                                     self.settings.get("voice_mode", "在线自然语音"),
                                     status_cb=lambda s: self.after(0, lambda: self.lbl_voice.configure(text=s)))
                threading.Thread(target=run, daemon=True).start()

    def update_animation(self):
        if not self.rolling:
            return
        pool, _ = self._valid_pool()
        self.winner_var.set(random.choice(pool) if pool else "名单已空")
        self.tick += 1
        delay = min(40 + self.tick * 3, 180)  # 逐渐减速，克制不花哨
        self.after_id = self.after(delay, self.update_animation)

    def _valid_pool(self):
        pool = list(self.draw_list)
        rule = self.current_rule()
        note = ""
        if rule["cooldown"] > 0 and self.cooldown_list:
            filtered = [x for x in pool if x not in self.cooldown_list]
            if filtered:
                pool = filtered
            else:
                note = "冷却名单已覆盖全部选项，本次自动放宽"
        return pool, note

    def current_rule(self):
        if self.selected_rule == "自定义":
            return {"repeat": self.custom_repeat, "cooldown": self.custom_cooldown}
        return RULES.get(self.selected_rule, RULES["纯随机"])

    def draw_logic(self):
        if not self.draw_list:
            return "名单已空", ""
        rule = self.current_rule()
        pool, note = self._valid_pool()
        winner = random.choice(pool)

        self.last_winner = winner
        if not rule["repeat"]:
            self.draw_list.remove(winner)
        if rule["cooldown"] > 0:
            self.cooldown_list.append(winner)
            while len(self.cooldown_list) > rule["cooldown"]:
                self.cooldown_list.pop(0)
        else:
            self.cooldown_list.clear()
        return winner, note

    # ------------------------------------------------------------
    # 规则设置页
    # ------------------------------------------------------------
    def build_rule(self, parent):
        box = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=18, pady=12)
        ctk.CTkLabel(box, text=f"⚙️ 规则与偏好中心  V{VERSION}", font=("微软雅黑", 26, "bold"),
                     text_color=THEME["accent"]).pack(pady=(6, 20), anchor="w")

        # 1. 规则预设
        ctk.CTkLabel(box, text="① 抽签规则", font=("微软雅黑", 19, "bold"),
                     text_color=THEME["highlight"]).pack(anchor="w", pady=(0, 10))
        self.rule_var = ctk.StringVar(value=self.selected_rule)
        for name, info in RULES.items():
            card = ctk.CTkFrame(box, fg_color=THEME["sidebar"], corner_radius=8)
            card.pack(fill="x", pady=5, padx=2)
            ctk.CTkRadioButton(card, text=name, variable=self.rule_var, value=name,
                               font=("微软雅黑", 16, "bold"), fg_color=THEME["accent"],
                               command=self.on_rule_pick).pack(anchor="w", padx=18, pady=(10, 0))
            ctk.CTkLabel(card, text=f"   └ {info['desc']}", font=("微软雅黑", 13),
                         text_color=THEME["muted"]).pack(anchor="w", padx=18, pady=(2, 10))

        # 2. 自定义参数
        ctk.CTkLabel(box, text="② 自定义规则参数", font=("微软雅黑", 19, "bold"),
                     text_color=THEME["highlight"]).pack(anchor="w", pady=(22, 10))
        custom = ctk.CTkFrame(box, fg_color=THEME["sidebar"], corner_radius=8)
        custom.pack(fill="x", padx=2)
        self.custom_repeat_var = ctk.BooleanVar(value=self.custom_repeat)
        ctk.CTkCheckBox(custom, text="抽后放回池中", variable=self.custom_repeat_var,
                        fg_color=THEME["accent"]).pack(anchor="w", padx=20, pady=(14, 6))
        cd_row = ctk.CTkFrame(custom, fg_color="transparent")
        cd_row.pack(fill="x", padx=20, pady=(0, 10))
        ctk.CTkLabel(cd_row, text="冷却次数（最近 N 次不重复）：", font=("微软雅黑", 14),
                     text_color=THEME["text"]).pack(side="left")
        self.custom_cd_var = ctk.StringVar(value=str(self.custom_cooldown))
        ctk.CTkEntry(cd_row, textvariable=self.custom_cd_var, width=70).pack(side="left", padx=10)
        ctk.CTkButton(custom, text="✅ 应用自定义规则", height=38, fg_color=THEME["accent"],
                      text_color="#1e1e1e", font=("微软雅黑", 14, "bold"),
                      command=self.apply_custom_rule).pack(padx=20, pady=(0, 16), fill="x")

        cd_state = ctk.CTkFrame(box, fg_color="transparent")
        cd_state.pack(fill="x", padx=4, pady=(10, 0))
        self.lbl_cooldown = ctk.CTkLabel(cd_state, text="", font=("微软雅黑", 13),
                                         text_color=THEME["muted"])
        self.lbl_cooldown.pack(side="left")
        ctk.CTkButton(cd_state, text="清空冷却池", width=110, height=28, fg_color=THEME["active"],
                      font=("微软雅黑", 12), command=self.clear_cooldown).pack(side="right")

        # 3. 语音
        ctk.CTkLabel(box, text="③ 语音播报", font=("微软雅黑", 19, "bold"),
                     text_color=THEME["highlight"]).pack(anchor="w", pady=(24, 10))
        voice = ctk.CTkFrame(box, fg_color=THEME["sidebar"], corner_radius=8)
        voice.pack(fill="x", padx=2)
        self.voice_enabled_var = ctk.BooleanVar(value=bool(self.settings.get("voice_enabled", True)))
        ctk.CTkCheckBox(voice, text="中奖后自动播报", variable=self.voice_enabled_var,
                        fg_color=THEME["accent"], command=self.on_settings_changed).pack(anchor="w", padx=20, pady=(14, 6))

        self.voice_mode_var = ctk.StringVar(value=self.settings.get("voice_mode", "在线自然语音"))
        mode_row = ctk.CTkFrame(voice, fg_color="transparent")
        mode_row.pack(fill="x", padx=20, pady=4)
        ctk.CTkLabel(mode_row, text="引擎：", font=("微软雅黑", 14)).pack(side="left")
        for m in ("在线自然语音", "本地离线语音"):
            ctk.CTkRadioButton(mode_row, text=m, variable=self.voice_mode_var, value=m,
                               fg_color=THEME["accent"], font=("微软雅黑", 13),
                               command=self.on_settings_changed).pack(side="left", padx=12)

        # 音色选择
        self.voice_timbre_var = ctk.StringVar(value=self.settings.get("voice_timbre", "云希·活力男声"))
        timbre_row = ctk.CTkFrame(voice, fg_color="transparent")
        timbre_row.pack(fill="x", padx=20, pady=(4, 6))
        ctk.CTkLabel(timbre_row, text="音色：", font=("微软雅黑", 14)).pack(side="left")
        ctk.CTkOptionMenu(timbre_row, variable=self.voice_timbre_var, values=list(TIMBRES),
                          fg_color=THEME["active"], button_color=THEME["accent"],
                          button_hover_color=THEME["accent"], width=175,
                          command=self.on_settings_changed).pack(side="left", padx=10)

        # 场景选择
        self.voice_scene_var = ctk.StringVar(value=self.settings.get("voice_scene", "标准抽签"))
        scene_row = ctk.CTkFrame(voice, fg_color="transparent")
        scene_row.pack(fill="x", padx=20, pady=(2, 8))
        ctk.CTkLabel(scene_row, text="场景：", font=("微软雅黑", 14)).pack(side="left")
        ctk.CTkOptionMenu(scene_row, variable=self.voice_scene_var, values=list(SCENES),
                          fg_color=THEME["active"], button_color=THEME["gold"],
                          button_hover_color=THEME["gold"], width=150,
                          command=self.on_scene_pick).pack(side="left", padx=10)
        ctk.CTkLabel(scene_row, text="（音色决定声音，场景决定语气）",
                     font=("微软雅黑", 11), text_color=THEME["muted"]).pack(side="left", padx=8)

        # 文案固定由用户选定，绝不随机
        phrase_row = ctk.CTkFrame(voice, fg_color="transparent")
        phrase_row.pack(fill="x", padx=20, pady=(2, 8))
        ctk.CTkLabel(phrase_row, text="文案：", font=("微软雅黑", 14)).pack(side="left")
        scene_phrases = list(SCENES.get(self.voice_scene_var.get(), SCENES["标准抽签"]))
        self.voice_phrase_var = ctk.StringVar(value=self.settings.get("voice_phrase", scene_phrases[0]))
        self.voice_phrase_menu = ctk.CTkOptionMenu(
            phrase_row, variable=self.voice_phrase_var, values=scene_phrases,
            fg_color=THEME["active"], button_color=THEME["gold"],
            button_hover_color=THEME["gold"], width=290,
            command=self.on_settings_changed)
        self.voice_phrase_menu.pack(side="left", padx=10)
        ctk.CTkLabel(phrase_row, text="选中的句子会原样播报；纯数字自动加「号」",
                     font=("微软雅黑", 11), text_color=THEME["muted"]).pack(side="left", padx=8)

        trial_row = ctk.CTkFrame(voice, fg_color="transparent")
        trial_row.pack(fill="x", padx=20, pady=(2, 14))
        ctk.CTkButton(trial_row, text="🔊 试听一句", height=34, width=130, fg_color=THEME["active"],
                      font=("微软雅黑", 13), command=self.trial_voice).pack(side="left")
        ctk.CTkButton(trial_row, text="🔎 在线自检", height=34, width=120, fg_color=THEME["active"],
                      font=("微软雅黑", 13), command=self.online_check).pack(side="left", padx=8)
        self.lbl_voice_hint = ctk.CTkLabel(trial_row, text="在线语音需联网；不可用时自动降级本地语音",
                                           font=("微软雅黑", 12), text_color=THEME["muted"])
        self.lbl_voice_hint.pack(side="left", padx=14)

        # 4. 特效
        ctk.CTkLabel(box, text="④ 播报特效", font=("微软雅黑", 19, "bold"),
                     text_color=THEME["highlight"]).pack(anchor="w", pady=(24, 10))
        fx = ctk.CTkFrame(box, fg_color=THEME["sidebar"], corner_radius=8)
        fx.pack(fill="x", padx=2)
        fx_row = ctk.CTkFrame(fx, fg_color="transparent")
        fx_row.pack(fill="x", padx=20, pady=16)
        ctk.CTkLabel(fx_row, text="方案：", font=("微软雅黑", 14)).pack(side="left")
        self.effect_var = ctk.StringVar(value=self.settings.get("effect", "星光闪烁"))
        ctk.CTkOptionMenu(fx_row, variable=self.effect_var, values=list(EFFECTS),
                          fg_color=THEME["active"], button_color=THEME["accent"],
                          button_hover_color=THEME["accent"], width=150,
                          command=self.on_effect_pick).pack(side="left", padx=10)
        ctk.CTkButton(fx_row, text="👀 预览", height=34, width=100, fg_color=THEME["active"],
                      font=("微软雅黑", 13), command=self.preview_effect).pack(side="left", padx=6)
        ctk.CTkLabel(fx, text="共 11 种方案（含「无」），默认「星光闪烁」；揭晓时播放，抽签大厅底部也能直接切换。",
                     font=("微软雅黑", 12), text_color=THEME["muted"]).pack(anchor="w", padx=20, pady=(0, 16))

        ctk.CTkLabel(box, text="设置会自动保存，下次启动仍然生效。", font=("微软雅黑", 12),
                     text_color=THEME["muted"]).pack(anchor="w", pady=24)

    def on_rule_pick(self):
        self.selected_rule = self.rule_var.get()
        self.settings["rule"] = self.selected_rule
        self.store.save_settings(self.settings)
        self.refresh_cooldown_label()

    def apply_custom_rule(self):
        try:
            n = int(self.custom_cd_var.get().strip() or 0)
            if n < 0 or n > 50:
                raise ValueError
        except ValueError:
            messagebox.showerror("错误", "冷却次数需为 0~50 的整数。")
            return
        self.custom_repeat = bool(self.custom_repeat_var.get())
        self.custom_cooldown = n
        self.selected_rule = "自定义"
        self.rule_var.set("自定义")
        self.settings.update({"rule": "自定义", "custom_repeat": self.custom_repeat,
                              "custom_cooldown": n})
        self.store.save_settings(self.settings)
        self.cooldown_list.clear()
        self.refresh_cooldown_label()
        messagebox.showinfo("已应用", f"自定义规则：{'放回' if self.custom_repeat else '不放回'}，冷却 {n} 次。")

    def clear_cooldown(self):
        self.cooldown_list.clear()
        self.refresh_cooldown_label()
        messagebox.showinfo("完成", "冷却池已清空。")

    def refresh_cooldown_label(self):
        if hasattr(self, "lbl_cooldown"):
            self.lbl_cooldown.configure(
                text=f"冷却池（{len(self.cooldown_list)}）：" +
                     ("、".join(self.cooldown_list) if self.cooldown_list else "空"))

    def on_settings_changed(self, *args):
        self.settings.update({
            "voice_enabled": bool(self.voice_enabled_var.get()),
            "voice_mode": self.voice_mode_var.get(),
            "voice_timbre": self.voice_timbre_var.get(),
            "voice_scene": self.voice_scene_var.get(),
            "voice_phrase": self.voice_phrase_var.get(),
        })
        self.store.save_settings(self.settings)
        self.refresh_draw_status()

    def on_scene_pick(self, value):
        """切换场景时刷新可选文案，并保持用户的选择而非随机"""
        phrases = list(SCENES.get(value, SCENES["标准抽签"]))
        self.voice_phrase_menu.configure(values=phrases)
        if self.voice_phrase_var.get() not in phrases:
            self.voice_phrase_var.set(phrases[0])
        self.on_settings_changed()

    def on_effect_pick(self, value):
        self.settings["effect"] = value
        self.store.save_settings(self.settings)
        if hasattr(self, "effect_var"):
            self.effect_var.set(value)
        if hasattr(self, "effect_draw_var"):
            self.effect_draw_var.set(value)
        self.refresh_draw_status()

    def trial_voice(self):
        def run():
            text = self.voice.build_text(self.voice_scene_var.get(), "幸运观众",
                                         phrase=self.voice_phrase_var.get())
            self.voice.speak(text, self.voice_timbre_var.get(), self.voice_mode_var.get(),
                             status_cb=lambda s: self.after(0, lambda: self.lbl_voice_hint.configure(text=s)))
        threading.Thread(target=run, daemon=True).start()

    def online_check(self):
        """检测当前音色的在线合成是否可用，并把具体错误显示出来"""
        self.lbl_voice_hint.configure(text="正在检测在线语音…")

        def run():
            ok, err = self.voice.check_online(self.voice_timbre_var.get())
            msg = "在线语音正常" if ok else f"在线语音失败：{err[:70]}"
            self.after(0, lambda: self.lbl_voice_hint.configure(text=msg))

        threading.Thread(target=run, daemon=True).start()

    def preview_effect(self):
        self.show_frame("draw")
        self.after(120, lambda: self.effect.play(self.effect_var.get()))

    # ------------------------------------------------------------
    # 抽签记录页
    # ------------------------------------------------------------
    def build_history(self, parent):
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", padx=24, pady=(20, 10))
        ctk.CTkLabel(top, text="📊 抽签记录", font=("微软雅黑", 26, "bold"),
                     text_color=THEME["accent"]).pack(side="left")
        ctk.CTkButton(top, text="清空记录", width=100, height=32, fg_color=THEME["danger"],
                      font=("微软雅黑", 13), command=self.clear_history_ui).pack(side="right")

        self.history_box = ctk.CTkTextbox(parent, font=("Consolas", 14), fg_color="#121212",
                                          border_width=1, border_color=THEME["active"])
        self.history_box.pack(fill="both", expand=True, padx=24, pady=(0, 24))

    def refresh_history(self):
        data = self.store.load_history()
        self.history_box.delete("0.0", "end")
        if not data:
            self.history_box.insert("0.0", "还没有抽签记录。去大厅开一抽吧～")
            return
        lines = [f"共 {len(data)} 条记录（最近 1000 条），新→旧\n" + "=" * 72]
        for r in data[:200]:
            lines.append("{time}    winner={winner}    rule={rule}    名单={list}    剩余={pool_after}".format(**r))
        self.history_box.insert("0.0", "\n".join(lines))

    def clear_history_ui(self):
        if messagebox.askyesno("确认", "确定清空全部抽签记录吗？此操作不可撤销。"):
            self.store.clear_history()
            self.refresh_history()

    # ------------------------------------------------------------
    # 名单配置中心
    # ------------------------------------------------------------
    def open_list_config_dialog(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("📝 名单管理中心")
        dialog.geometry("1040x720")
        dialog.grab_set()
        dialog.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() // 2) - 520
        y = self.winfo_y() + (self.winfo_height() // 2) - 360
        dialog.geometry(f"+{int(x)}+{int(y)}")

        main_box = ctk.CTkFrame(dialog, fg_color=THEME["bg"])
        main_box.pack(fill="both", expand=True, padx=10, pady=10)

        # 左：生成 / 导入
        left = ctk.CTkFrame(main_box, width=310, fg_color=THEME["sidebar"])
        left.pack(side="left", fill="both", padx=5, pady=5)
        ctk.CTkLabel(left, text="数字生成器", font=("微软雅黑", 19, "bold"),
                     text_color=THEME["accent"]).pack(pady=(14, 8))
        e_s = ctk.CTkEntry(left, placeholder_text="起始数字（默认 1）")
        e_s.pack(fill="x", padx=18, pady=4)
        e_e = ctk.CTkEntry(left, placeholder_text="结束数字（默认 100）")
        e_e.pack(fill="x", padx=18, pady=4)
        e_f = ctk.CTkEntry(left, placeholder_text="排除后缀，如 4, 7")
        e_f.pack(fill="x", padx=18, pady=4)
        e_p = ctk.CTkEntry(left, placeholder_text="排除特例，如 13, 14")
        e_p.pack(fill="x", padx=18, pady=4)
        ctk.CTkButton(left, text="✨ 生成 / 刷新预览", fg_color=THEME["accent"], text_color="#1e1e1e",
                      font=("微软雅黑", 14, "bold"),
                      command=lambda: self.run_generate(e_s, e_e, e_f, e_p, p_box, l_count, b_ok, dialog)
                      ).pack(fill="x", padx=18, pady=16)

        ctk.CTkLabel(left, text="文档 / 剪贴板导入", font=("微软雅黑", 19, "bold"),
                     text_color=THEME["gold"]).pack(pady=(16, 8))
        ctk.CTkButton(left, text="📁 Excel / Word / TXT", fg_color=THEME["gold"], text_color="#1e1e1e",
                      font=("微软雅黑", 13),
                      command=lambda: self.run_import(p_box, l_count, b_ok, dialog)
                      ).pack(fill="x", padx=18, pady=5)
        ctk.CTkButton(left, text="📋 从剪贴板粘贴", fg_color=THEME["active"],
                      font=("微软雅黑", 13),
                      command=lambda: self.run_clipboard(p_box, l_count, b_ok, dialog)
                      ).pack(fill="x", padx=18, pady=5)
        ctk.CTkLabel(left, text="导入时会自动去重并去掉空行。", font=("微软雅黑", 11),
                     text_color=THEME["muted"]).pack(anchor="w", padx=18, pady=(10, 0))

        # 中：档案库
        mid = ctk.CTkFrame(main_box, width=210, fg_color=THEME["sidebar"])
        mid.pack(side="left", fill="both", padx=5, pady=5)
        ctk.CTkLabel(mid, text="📜 已存档案", font=("微软雅黑", 16)).pack(pady=10)
        self.scroll_files = ctk.CTkScrollableFrame(mid, fg_color="transparent")
        self.scroll_files.pack(fill="both", expand=True, padx=6, pady=(0, 8))

        # 右：预览与应用
        right = ctk.CTkFrame(main_box, fg_color="transparent")
        right.pack(side="right", fill="both", expand=True, padx=5, pady=5)
        p_box = ctk.CTkTextbox(right, font=("Consolas", 14), fg_color="#121212",
                               border_width=1, border_color=THEME["active"])
        p_box.pack(fill="both", expand=True, padx=10, pady=8)
        l_count = ctk.CTkLabel(right, text="总计: 0 项", font=("微软雅黑", 16, "bold"),
                               text_color=THEME["accent"])
        l_count.pack()

        tools = ctk.CTkFrame(right, fg_color="transparent")
        tools.pack(fill="x", padx=10, pady=8)
        for label, mode in (("去重", "dedup"), ("排序", "sort"), ("打乱", "shuffle"), ("清空", "clear")):
            ctk.CTkButton(tools, text=label, width=62, height=30, fg_color=THEME["active"],
                          font=("微软雅黑", 12),
                          command=lambda m=mode: self.clean_preview(m, p_box, l_count, b_ok)
                          ).pack(side="left", padx=3)
        ctk.CTkLabel(tools, text="可直接编辑上方文本，再点「应用编辑」", font=("微软雅黑", 11),
                     text_color=THEME["muted"]).pack(side="left", padx=10)
        ctk.CTkButton(tools, text="应用编辑", width=90, height=30, fg_color=THEME["accent"],
                      text_color="#1e1e1e", font=("微软雅黑", 12),
                      command=lambda: self.apply_preview_edit(p_box, l_count, b_ok)
                      ).pack(side="right", padx=3)

        btn_row = ctk.CTkFrame(right, fg_color="transparent")
        btn_row.pack(fill="x", padx=10, pady=4)
        ctk.CTkButton(btn_row, text="💾 保存此配置", width=140, fg_color=THEME["active"],
                      command=lambda: self.save_to_disk(dialog, p_box, l_count, b_ok)
                      ).pack(side="left", padx=5)

        b_ok = ctk.CTkButton(right, text="✅ 确认使用（进入奖池）", height=58, state="disabled",
                             fg_color=THEME["accent"], text_color="#1e1e1e",
                             font=("微软雅黑", 18, "bold"), command=lambda: self.save_list(dialog))
        b_ok.pack(fill="x", padx=10, pady=(4, 10))

        self.refresh_files_ui(p_box, l_count, b_ok)

    # --- 名单生成 / 导入 ---
    def run_generate(self, s_e, e_e, f_e, p_e, p_box, l_count, b_ok, dialog):
        try:
            start, end = int(s_e.get() or 1), int(e_e.get() or 100)
            if start > end:
                raise ValueError
            suffixes = [s.strip() for s in f_e.get().split(",") if s.strip()]
            specs = [s.strip() for s in p_e.get().split(",") if s.strip()]
            self.temp_list = list(dict.fromkeys(
                str(n) for n in range(start, end + 1)
                if not any(str(n).endswith(s) for s in suffixes) and str(n) not in specs
            ))
            self.current_list_name = "数字生成"
            self.refresh_preview(p_box, l_count, b_ok)
        except Exception:
            messagebox.showerror("错误", "起始 / 结束必须是数字，且起始不大于结束。", parent=dialog)

    def run_import(self, p_box, l_count, b_ok, dialog):
        dialog.attributes("-topmost", False)
        path = filedialog.askopenfilename(parent=dialog,
                                          filetypes=[("支持格式", "*.xlsx *.xls *.docx *.txt")])
        dialog.attributes("-topmost", True)
        if not path:
            return
        ext = Path(path).suffix.lower()
        try:
            if ext in (".xlsx", ".xls"):
                try:
                    import pandas as pd
                except ImportError:
                    messagebox.showerror("缺少依赖", "读取 Excel 需要安装 pandas。", parent=dialog)
                    return
                df_scan = pd.read_excel(path, header=None, nrows=10).fillna("")
                pick_win = ctk.CTkToplevel(dialog)
                pick_win.title("📌 请选择真正的标题行")
                pick_win.geometry("620x460")
                pick_win.attributes("-topmost", True)
                pick_win.grab_set()
                scroll = ctk.CTkScrollableFrame(pick_win)
                scroll.pack(fill="both", expand=True, padx=20, pady=10)

                def on_pick(idx):
                    df_f = pd.read_excel(path, header=idx)
                    cols = [str(c).strip() for c in df_f.columns if c and "Unnamed" not in str(c)]
                    data = df_f.to_dict(orient="records")
                    pick_win.destroy()
                    self.ask_draw_dimension(data, cols, p_box, l_count, b_ok, dialog)

                for i, row in df_scan.iterrows():
                    txt = " | ".join(str(v) for v in row.values if str(v).strip())
                    if not txt:
                        continue
                    ctk.CTkButton(scroll, text=f"第 {i + 1} 行: {txt}", anchor="w",
                                  fg_color="transparent",
                                  command=lambda idx=i: on_pick(idx)).pack(fill="x", pady=2)
            elif ext == ".docx":
                try:
                    from docx import Document
                except ImportError:
                    messagebox.showerror("缺少依赖", "读取 Word 需要安装 python-docx。", parent=dialog)
                    return
                self.temp_list = list(dict.fromkeys(
                    p.text.strip() for p in Document(path).paragraphs if p.text.strip()))
                self.current_list_name = Path(path).stem
                self.refresh_preview(p_box, l_count, b_ok)
            elif ext == ".txt":
                # 中文 Windows 的 TXT 常见 GBK/GB18030；先试 utf-8-sig（兼容 BOM），失败自动回退
                try:
                    with open(path, "r", encoding="utf-8-sig") as f:
                        lines = f.readlines()
                except UnicodeDecodeError:
                    with open(path, "r", encoding="gb18030") as f:
                        lines = f.readlines()
                self.temp_list = list(dict.fromkeys(l.strip() for l in lines if l.strip()))
                self.current_list_name = Path(path).stem
                self.refresh_preview(p_box, l_count, b_ok)
        except Exception as e:
            messagebox.showerror("错误", f"读取失败：{e}", parent=dialog)

    def run_clipboard(self, p_box, l_count, b_ok, dialog):
        try:
            text = dialog.clipboard_get()
        except Exception:
            messagebox.showwarning("剪贴板为空", "请先复制文本内容。", parent=dialog)
            return
        self.temp_list = list(dict.fromkeys(l.strip() for l in text.splitlines() if l.strip()))
        self.current_list_name = "剪贴板导入"
        self.refresh_preview(p_box, l_count, b_ok)

    def ask_draw_dimension(self, raw_data, columns, p_box, l_count, b_ok, parent_dialog):
        win = ctk.CTkToplevel(parent_dialog)
        win.title("🔍 选择抽签维度")
        win.geometry("420x560")
        win.attributes("-topmost", True)
        win.grab_set()
        ctk.CTkLabel(win, text="请勾选想要包含的列：", font=("微软雅黑", 16, "bold")).pack(pady=18)
        vars_map = {}
        for col in columns:
            v = ctk.BooleanVar(value=(col in ("姓名", "学号", "名字")))
            ctk.CTkCheckBox(win, text=col, variable=v).pack(pady=8, padx=45, anchor="w")
            vars_map[col] = v

        def confirm():
            sel = [c for c, v in vars_map.items() if v.get()]
            if not sel:
                messagebox.showwarning("提示", "至少勾选一列。", parent=win)
                return
            self.temp_list = list(dict.fromkeys(
                " ".join(str(row.get(c, "")).strip() for c in sel).strip() for row in raw_data))
            self.temp_list = [x for x in self.temp_list if x]
            self.current_list_name = "Excel 导入"
            self.refresh_preview(p_box, l_count, b_ok)
            win.destroy()

        ctk.CTkButton(win, text="确 定", command=confirm).pack(pady=26)

    # --- 预览操作 ---
    def refresh_preview(self, p_box, l_count, b_ok):
        p_box.delete("0.0", "end")
        p_box.insert("0.0", "\n".join(self.temp_list))
        l_count.configure(text=f"总计: {len(self.temp_list)} 项")
        b_ok.configure(state="normal" if self.temp_list else "disabled")

    def _read_preview(self, p_box):
        return [l.strip() for l in p_box.get("0.0", "end").splitlines() if l.strip()]

    def apply_preview_edit(self, p_box, l_count, b_ok):
        self.temp_list = self._read_preview(p_box)
        self.refresh_preview(p_box, l_count, b_ok)
        messagebox.showinfo("完成", f"已应用编辑，当前 {len(self.temp_list)} 项。")

    def clean_preview(self, mode, p_box, l_count, b_ok):
        items = self._read_preview(p_box)
        if mode == "dedup":
            items = list(dict.fromkeys(items))
        elif mode == "sort":
            items = sorted(items)
        elif mode == "shuffle":
            random.shuffle(items)
        elif mode == "clear":
            items = []
        self.temp_list = items
        self.refresh_preview(p_box, l_count, b_ok)

    # --- 档案操作 ---
    def save_to_disk(self, dialog, p_box, l_count, b_ok):
        items = self._read_preview(p_box)
        if not items:
            messagebox.showwarning("提示", "名单为空。", parent=dialog)
            return
        name = ctk.CTkInputDialog(text="请为这份名单命名：", title="保存档案").get_input()
        if not name:
            return
        name = "".join(c for c in name if c not in '\\/:*?"<>|').strip()
        if not name:
            return
        try:
            self.store.save_archive(name, items)
            self.current_list_name = name
            self.refresh_files_ui(p_box, l_count, b_ok)
        except Exception as e:
            messagebox.showerror("错误", f"保存失败：{e}", parent=dialog)

    def refresh_files_ui(self, p_box, l_count, b_ok):
        for w in self.scroll_files.winfo_children():
            w.destroy()
        ctk.CTkButton(self.scroll_files, text="+ 导入外部档案(.json)", height=28,
                      font=("微软雅黑", 12), fg_color="#3d3d3d",
                      command=lambda: self.import_external_json(p_box, l_count, b_ok)
                      ).pack(fill="x", padx=5, pady=(0, 10))

        for f in self.store.archives():
            row = ctk.CTkFrame(self.scroll_files, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkButton(row, text=f.stem, height=32, fg_color="transparent",
                          hover_color=THEME["active"], anchor="w",
                          command=lambda path=f: self.load_file(path, p_box, l_count, b_ok)
                          ).pack(side="left", fill="x", expand=True)
            ctk.CTkButton(row, text="✏️", width=28, height=28, fg_color="transparent",
                          hover_color=THEME["accent"],
                          command=lambda path=f: self.rename_archive(path, p_box, l_count, b_ok)
                          ).pack(side="left", padx=2)
            ctk.CTkButton(row, text="📤", width=28, height=28, fg_color="transparent",
                          hover_color="#457b9d",
                          command=lambda path=f: self.export_archive(path)
                          ).pack(side="left", padx=2)
            ctk.CTkButton(row, text="❌", width=28, height=28, fg_color="transparent",
                          hover_color=THEME["danger"],
                          command=lambda path=f: self.delete_archive(path, p_box, l_count, b_ok)
                          ).pack(side="right", padx=2)

    def load_file(self, path, p_box, l_count, b_ok):
        try:
            self.temp_list = self.store.load_archive(path)
            self.current_list_name = path.stem
            self.refresh_preview(p_box, l_count, b_ok)
        except Exception as e:
            messagebox.showerror("错误", f"加载失败：{e}")

    def rename_archive(self, path, p_box, l_count, b_ok):
        name = ctk.CTkInputDialog(text="输入新名称（无需扩展名）：", title="重命名档案").get_input()
        if not name:
            return
        name = "".join(c for c in name if c not in '\\/:*?"<>|').strip()
        if not name:
            return
        new_path = path.with_name(f"{name}.json")
        if new_path.exists():
            messagebox.showerror("错误", "同名档案已存在。")
            return
        try:
            path.rename(new_path)
            self.refresh_files_ui(p_box, l_count, b_ok)
        except Exception as e:
            messagebox.showerror("错误", f"重命名失败：{e}")

    def delete_archive(self, file_path, p_box, l_count, b_ok):
        if messagebox.askyesno("确认删除", f"确定彻底删除档案 [{file_path.stem}] 吗？"):
            try:
                file_path.unlink()
                self.refresh_files_ui(p_box, l_count, b_ok)
                p_box.delete("0.0", "end")
                l_count.configure(text="总计: 0 项")
                b_ok.configure(state="disabled")
            except Exception as e:
                messagebox.showerror("错误", f"删除失败：{e}")

    def export_archive(self, file_path):
        save_path = filedialog.asksaveasfilename(
            initialfile=file_path.stem, defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("档案文件", "*.json")])
        if not save_path:
            return
        try:
            data = self.store.load_archive(file_path)
            with open(save_path, "w", encoding="utf-8") as f_out:
                if save_path.endswith(".json"):
                    json.dump(data, f_out, ensure_ascii=False, indent=2)
                else:
                    f_out.write("\n".join(data))
            messagebox.showinfo("成功", f"档案已导出至：\n{save_path}")
        except Exception as e:
            messagebox.showerror("失败", f"导出出错：{e}")

    def import_external_json(self, p_box, l_count, b_ok):
        path = filedialog.askopenfilename(filetypes=[("孤独猫档案", "*.json")])
        if not path:
            return
        try:
            new_path = self.store.lists_dir / Path(path).name
            if new_path.exists() and not messagebox.askyesno("覆盖确认", "同名档案已存在，是否覆盖？"):
                return
            shutil.copy(path, new_path)
            self.refresh_files_ui(p_box, l_count, b_ok)
            messagebox.showinfo("成功", "外部档案已存入仓库。")
        except Exception as e:
            messagebox.showerror("错误", f"导入失败：{e}")

    def save_list(self, dialog):
        if not self.temp_list:
            return
        self.draw_list = list(self.temp_list)
        self.cooldown_list.clear()
        self.last_winner = None
        dialog.destroy()
        self.open_rule_selector()

    def open_rule_selector(self):
        """名单确认后，进入大厅前快速确认本次规则"""
        win = ctk.CTkToplevel(self)
        win.title("⚖️ 抽签规则确认")
        win.geometry("520x560")
        win.attributes("-topmost", True)
        win.grab_set()
        ctk.CTkLabel(win, text="为本次抽签选择规则", font=("微软雅黑", 20, "bold"),
                     text_color=THEME["accent"]).pack(pady=18)
        var = ctk.StringVar(value=self.selected_rule)
        for name, info in RULES.items():
            frame = ctk.CTkFrame(win, fg_color="transparent")
            frame.pack(fill="x", padx=40, pady=7)
            ctk.CTkRadioButton(frame, text=name, variable=var, value=name,
                               font=("微软雅黑", 15, "bold"), fg_color=THEME["accent"]
                               ).pack(anchor="w")
            ctk.CTkLabel(frame, text=f"   └ {info['desc']}", font=("微软雅黑", 12),
                         text_color=THEME["muted"]).pack(anchor="w")

        def confirm():
            self.selected_rule = var.get()
            self.rule_var.set(self.selected_rule)
            self.settings["rule"] = self.selected_rule
            self.store.save_settings(self.settings)
            self.last_winner = None
            self.cooldown_list.clear()
            win.destroy()
            self.show_frame("draw")
            messagebox.showinfo("就绪", f"名单 {len(self.draw_list)} 项已入池。\n规则：【{self.selected_rule}】\n现在开始吧！")

        ctk.CTkButton(win, text="确认规则并开启抽签", height=50, fg_color=THEME["accent"],
                      text_color="#1e1e1e", font=("微软雅黑", 17, "bold"),
                      command=confirm).pack(pady=28)


# ============================================================
# 打包命令（见 build.bat：纯 ASCII + CRLF，避免 cmd 中文乱码）
# pyinstaller --clean --noconfirm --onefile --windowed --icon="catdraw.ico" --name="CatDraw2.0" --hidden-import=edge_tts --hidden-import=pygame --collect-data certifi CatDraw.py
# ============================================================
if __name__ == "__main__":
    app = CatDrawApp()
    app.mainloop()
