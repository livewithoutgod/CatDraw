import customtkinter as ctk
from pathlib import Path
import json
import random
from tkinter import messagebox, filedialog

# --- 极简深邃配色方案 ---
THEME = {
    "bg": "#1e1e1e",         # 深灰背景
    "sidebar": "#252526",    # 侧边栏
    "active": "#37373d",     # 激活项
    "accent": "#4ec9b0",     # 极光绿（主色）
    "text": "#cccccc",       # 文字灰
    "highlight": "#dcdcdc",  # 强文字
    "danger": "#f44747"      # 警告红
}

ctk.set_appearance_mode("Dark")

class CatDrawApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("孤独猫抽签筒 V1.0")
        self.geometry("1100x750")
        
        # 1. 自动建仓
        self.base_path = Path("C:/CatDraw")
        for sub in ["Lists", "Config", "History", "Resources"]:
            (self.base_path / sub).mkdir(parents=True, exist_ok=True)

        # 2. 初始化核心数据
        self.draw_list = []       # 正式池
        self.temp_list = []       # 预览池
        self.rolling = False      # 滚动开关
        self.voice_var = ctk.StringVar(value="标准男声") # 放在这里，全局唯一

        
        # 3. 布局
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # 4. 抽签算法记忆区
        self.selected_rule = "纯随机"  # 记录当前选中的规则名称
        self.cooldown_list = []       # 记录最近中奖的“小黑屋”名单
        
        # 预设规则库：这是算法的“说明书”
        # repeat: 是否放回池子 (True为放回, False为不放回)
        # cooldown: 冷却期 (0为无限制, 1为不连续, 5为五次内不重复)
        self.rules_preset = {
            "纯随机": {"desc": "完全随机，没有任何限制", "repeat": True, "cooldown": 0},
            "不放回模式": {"desc": "抽中者自动从池中移除，不再参与", "repeat": False, "cooldown": 0},
            "不连续中奖": {"desc": "同一个选项绝对不会连续两次抽中", "repeat": True, "cooldown": 1},
            "冷却期模式": {"desc": "抽中后需等待 5 次抽取后方可再次入池", "repeat": True, "cooldown": 5}
        }


        self.setup_ui()

        self.selected_rule = "纯随机"  # 默认规则
        self.rules_preset = {
            "纯随机": {"desc": "完全随机，没有任何限制", "repeat": True, "cooldown": 0},
            "不放回模式": {"desc": "抽中者自动从池中移除，不再参与", "repeat": False, "cooldown": 0},
            "不连续中奖": {"desc": "同一个选项绝对不会连续两次抽中", "repeat": True, "cooldown": 1},
            "冷却期模式": {"desc": "抽中后需等待 5 次抽取后方可再次入池", "repeat": True, "cooldown": 5}
        }



    def setup_ui(self):
        # ========== 左侧导航栏 ==========
        self.nav_frame = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=THEME["sidebar"])
        self.nav_frame.grid(row=0, column=0, sticky="nsew")
        
        ctk.CTkLabel(self.nav_frame, text="🐈 孤独猫抽签", font=("微软雅黑", 24, "bold"), text_color=THEME["accent"]).pack(pady=40)

        btn_style = {"height": 50, "fg_color": "transparent", "text_color": THEME["text"], "hover_color": THEME["active"], "anchor": "w", "font": ("微软雅黑", 16)}
        
        self.btn_draw = ctk.CTkButton(self.nav_frame, text=" 🎯 抽签大厅", command=lambda: self.show_frame("draw"), **btn_style)
        self.btn_draw.pack(fill="x", padx=15, pady=8)

        self.btn_list = ctk.CTkButton(self.nav_frame, text=" 📝 名单配置", command=self.open_list_config_dialog, **btn_style)
        self.btn_list.pack(fill="x", padx=15, pady=8)

        self.btn_rule = ctk.CTkButton(self.nav_frame, text=" ⚙️ 规则设置", command=lambda: self.show_frame("rule"), **btn_style)
        self.btn_rule.pack(fill="x", padx=15, pady=8)

        # ========== 右侧主舞台 ==========
        self.main_frame = ctk.CTkFrame(self, fg_color=THEME["bg"], corner_radius=0)
        self.main_frame.grid(row=0, column=1, sticky="nsew")
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(0, weight=1)

        self.show_frame("welcome")

    def show_frame(self, page):
        for widget in self.main_frame.winfo_children(): widget.destroy()
        
        # 按钮高亮显示当前页面
        self.btn_draw.configure(fg_color=THEME["active"] if page == "draw" else "transparent")
        self.btn_rule.configure(fg_color=THEME["active"] if page == "rule" else "transparent")

        if page == "welcome":
            ctk.CTkLabel(self.main_frame, text="准备好开始一段惊喜了吗？", font=("微软雅黑", 36), text_color=THEME["text"]).pack(expand=True)
        elif page == "draw":
            draw_box = ctk.CTkFrame(self.main_frame, fg_color="transparent")
            draw_box.pack(fill="both", expand=True)
            self.winner_var = ctk.StringVar(value="等待开始")
            self.lbl_winner = ctk.CTkLabel(draw_box, textvariable=self.winner_var, font=("微软雅黑", 140, "bold"), text_color=THEME["accent"])
            self.lbl_winner.pack(expand=True, pady=(100, 50))
            self.btn_action = ctk.CTkButton(draw_box, text="🚀 开始滚动", width=300, height=80, corner_radius=10, 
                                           fg_color=THEME["accent"], text_color="#1e1e1e", font=("微软雅黑", 26, "bold"), command=self.toggle_rolling)
            self.btn_action.pack(pady=40)
            self.lbl_status = ctk.CTkLabel(draw_box, text=f"当前池内: {len(self.draw_list)} 项", font=("微软雅黑", 18), text_color=THEME["text"])
            self.lbl_status.pack(pady=20)
        elif page == "rule":
            # --- 规则管理中心布局 ---
            rule_box = ctk.CTkScrollableFrame(self.main_frame, fg_color="transparent")
            rule_box.pack(fill="both", expand=True, padx=20, pady=10)

            ctk.CTkLabel(rule_box, text="⚙️ 抽签规则管理", font=("微软雅黑", 28, "bold"), text_color=THEME["accent"]).pack(pady=20)

            # 1. 规则列表卡片
            for name, info in self.rules_preset.items():
                card = ctk.CTkFrame(rule_box, fg_color=THEME["sidebar"], height=100)
                card.pack(fill="x", pady=10, padx=10)
                
                # 标题和描述
                title_lbl = ctk.CTkLabel(card, text=f"【{name}】", font=("微软雅黑", 18, "bold"), text_color=THEME["accent"])
                title_lbl.place(x=20, y=15)
                
                desc_lbl = ctk.CTkLabel(card, text=info["desc"], font=("微软雅黑", 14), text_color=THEME["text"])
                desc_lbl.place(x=20, y=50)

                # 参数展示 (小标签)
                param_text = f"放回: {'是' if info['repeat'] else '否'} | 冷却: {info['cooldown']}次"
                ctk.CTkLabel(card, text=param_text, font=("Consolas", 12), text_color="gray").place(relx=0.95, y=15, anchor="ne")

            # 2. 语音播报预设 (为你下一阶段做准备)
            ctk.CTkLabel(rule_box, text="🗣️ 语音播报风格", font=("微软雅黑", 22, "bold")).pack(pady=(30, 10))
            
            voice_frame = ctk.CTkFrame(rule_box, fg_color="transparent")
            voice_frame.pack(fill="x", padx=10)
            
            voices = ["标准男声", "亲切女声", "灵动童声", "搞怪猫咪"]
            for v in voices:
                ctk.CTkRadioButton(voice_frame, text=v, variable=self.voice_var, value=v, 
                                   fg_color=THEME["accent"]).pack(side="left", padx=20, pady=10)

            # 底部提示
            ctk.CTkLabel(rule_box, text="提示：更高级的自定义规则功能将在 V2.0 版本解锁喵~", 
                         font=("微软雅黑", 12), text_color="gray").pack(pady=40)


    # ==================== 名单配置中心 (终极完整版) ====================
    def open_list_config_dialog(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("📝 名单管理中心")
        dialog.geometry("1000x700")
        dialog.grab_set()
        
        # 居中显示
        dialog.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() // 2) - 500
        y = self.winfo_y() + (self.winfo_height() // 2) - 350
        dialog.geometry(f"+{int(x)}+{int(y)}")

        main_box = ctk.CTkFrame(dialog, fg_color=THEME["bg"])
        main_box.pack(fill="both", expand=True, padx=10, pady=10)

        # 1. 左侧：参数化生成
        left = ctk.CTkFrame(main_box, width=320, fg_color=THEME["sidebar"])
        left.pack(side="left", fill="both", padx=5, pady=5)
        ctk.CTkLabel(left, text="数字生成器", font=("微软雅黑", 20, "bold"), text_color=THEME["accent"]).pack(pady=15)
        
        e_s = ctk.CTkEntry(left, placeholder_text="起始数字"); e_s.pack(fill="x", padx=20, pady=5)
        e_e = ctk.CTkEntry(left, placeholder_text="结束数字"); e_e.pack(fill="x", padx=20, pady=5)
        e_f = ctk.CTkEntry(left, placeholder_text="排除后缀 (如 4, 7)"); e_f.pack(fill="x", padx=20, pady=5)
        e_p = ctk.CTkEntry(left, placeholder_text="排除特例 (如 13, 14)"); e_p.pack(fill="x", padx=20, pady=5)

        ctk.CTkButton(left, text="✨ 生成/刷新预览", fg_color=THEME["accent"], text_color="#1e1e1e",
                     command=lambda: self.run_generate(e_s, e_e, e_f, e_p, p_box, l_count, b_ok, dialog)).pack(fill="x", padx=20, pady=20)

        ctk.CTkLabel(left, text="文档导入器", font=("微软雅黑", 20, "bold"), text_color="#fb8500").pack(pady=(20, 10))
        ctk.CTkButton(left, text="📁 选择 Excel/Word/TXT", fg_color="#fb8500", 
                     command=lambda: self.run_import(p_box, l_count, b_ok, dialog)).pack(fill="x", padx=20, pady=5)

        # 2. 中间：档案管理库
        mid = ctk.CTkFrame(main_box, width=200, fg_color=THEME["sidebar"])
        mid.pack(side="left", fill="both", padx=5, pady=5)
        ctk.CTkLabel(mid, text="📜 已存档案", font=("微软雅黑", 16)).pack(pady=10)
        self.scroll_files = ctk.CTkScrollableFrame(mid, fg_color="transparent")
        self.scroll_files.pack(fill="both", expand=True)

        # 3. 右侧：预览与应用
        right = ctk.CTkFrame(main_box, fg_color="transparent")
        right.pack(side="right", fill="both", expand=True, padx=5, pady=5)
        p_box = ctk.CTkTextbox(right, font=("Consolas", 14), fg_color="#121212", border_width=1, border_color=THEME["active"])
        p_box.pack(fill="both", expand=True, padx=10, pady=10)
        l_count = ctk.CTkLabel(right, text="总计: 0 项", font=("微软雅黑", 16, "bold"), text_color=THEME["accent"])
        l_count.pack()

        btn_row = ctk.CTkFrame(right, fg_color="transparent")
        btn_row.pack(fill="x", padx=10, pady=10)
        ctk.CTkButton(btn_row, text="💾 保存此配置", width=120, fg_color=THEME["active"], 
                     command=lambda: self.save_to_disk(dialog, p_box, l_count, b_ok)).pack(side="left", expand=True, padx=5)
        
        b_ok = ctk.CTkButton(right, text="✅ 确认使用 (进入奖池)", height=60, state="disabled", fg_color=THEME["accent"], text_color="#1e1e1e",
                            font=("微软雅黑", 20, "bold"), command=lambda: self.save_list(dialog))
        b_ok.pack(fill="x", padx=10, pady=10)

        # 挂载后初始化列表
        self.refresh_files_ui(p_box, l_count, b_ok)

    def run_generate(self, s_e, e_e, f_e, p_e, p_box, l_count, b_ok, dialog):
        try:
            start, end = int(s_e.get() or 1), int(e_e.get() or 100)
            suffixes = [s.strip() for s in f_e.get().split(",")] if f_e.get() else []
            specs = [s.strip() for s in p_e.get().split(",")] if p_e.get() else []
            self.temp_list = [str(n) for n in range(start, end + 1) if not any(str(n).endswith(s) for s in suffixes) and str(n) not in specs]
            self.refresh_preview(p_box, l_count, b_ok)
        except: messagebox.showerror("错误", "起始和结束必须是数字", parent=dialog)

    def run_import(self, p_box, l_count, b_ok, dialog):
        dialog.attributes("-topmost", False)
        path = filedialog.askopenfilename(parent=dialog, filetypes=[("支持格式", "*.xlsx *.xls *.docx *.txt")])
        dialog.attributes("-topmost", True)
        if not path: return
        
        ext = Path(path).suffix.lower()
        try:
            if ext in ['.xlsx', '.xls']:
                import pandas as pd
                # 1. 扫描前10行探测标题行
                df_scan = pd.read_excel(path, header=None, nrows=10).fillna("")
                pick_win = ctk.CTkToplevel(dialog); pick_win.title("📌 请点击真正的标题行"); pick_win.geometry("600x450")
                pick_win.attributes("-topmost", True); pick_win.grab_set()
                
                scroll = ctk.CTkScrollableFrame(pick_win); scroll.pack(fill="both", expand=True, padx=20, pady=10)
                def on_pick(idx):
                    df_f = pd.read_excel(path, header=idx)
                    cols = [str(c).strip() for c in df_f.columns if c and "Unnamed" not in str(c)]
                    data = df_f.to_dict(orient='records')
                    pick_win.destroy()
                    self.ask_draw_dimension(data, cols, p_box, l_count, b_ok, dialog)
                
                for i, row in df_scan.iterrows():
                    txt = " | ".join([str(v) for v in row.values if str(v).strip()])
                    if not txt: continue
                    ctk.CTkButton(scroll, text=f"第 {i+1} 行: {txt}", anchor="w", fg_color="transparent", command=lambda idx=i: on_pick(idx)).pack(fill="x", pady=2)
            elif ext == '.docx':
                from docx import Document
                self.temp_list = [p.text.strip() for p in Document(path).paragraphs if p.text.strip()]
                self.refresh_preview(p_box, l_count, b_ok)
            elif ext == '.txt':
                with open(path, 'r', encoding='utf-8') as f:
                    self.temp_list = [l.strip() for l in f if l.strip()]
                self.refresh_preview(p_box, l_count, b_ok)
        except Exception as e: messagebox.showerror("错误", f"读取失败: {e}", parent=dialog)

    def ask_draw_dimension(self, raw_data, columns, p_box, l_count, b_ok, parent_dialog):
        win = ctk.CTkToplevel(parent_dialog); win.title("🔍 选择抽签维度"); win.geometry("400x550")
        win.attributes("-topmost", True); win.grab_set()
        ctk.CTkLabel(win, text="请勾选想要包含的列：", font=("微软雅黑", 16, "bold")).pack(pady=20)
        vars = {}
        for col in columns:
            v = ctk.BooleanVar(value=(col in ["姓名", "学号"]))
            ctk.CTkCheckBox(win, text=col, variable=v).pack(pady=10, padx=50, anchor="w")
            vars[col] = v
        def confirm():
            sel = [c for c, v in vars.items() if v.get()]
            self.temp_list = [" ".join([str(row.get(c, "")).strip() for c in sel]) for row in raw_data]
            self.refresh_preview(p_box, l_count, b_ok)
            win.destroy()
        ctk.CTkButton(win, text="确 定", command=confirm).pack(pady=30)

    def refresh_preview(self, p_box, l_count, b_ok):
        p_box.delete("0.0", "end")
        p_box.insert("0.0", "\n".join(self.temp_list))
        l_count.configure(text=f"总计: {len(self.temp_list)} 项")
        b_ok.configure(state="normal" if self.temp_list else "disabled")

    def save_to_disk(self, dialog, p_box, l_count, b_ok):
        if not self.temp_list: return
        name = ctk.CTkInputDialog(text="请为这份名单命名:", title="保存档案").get_input()
        if name:
            with open(self.base_path / "Lists" / f"{name}.json", 'w', encoding='utf-8') as f:
                json.dump(self.temp_list, f, ensure_ascii=False)
            self.refresh_files_ui(p_box, l_count, b_ok)

    def refresh_files_ui(self, p_box, l_count, b_ok):
        """【管理增强版】刷新已保存名单，增加删除、导出功能"""
        for w in self.scroll_files.winfo_children(): w.destroy()
        
        # 增加一个顶部的“外部档案导入”小按钮
        btn_import_json = ctk.CTkButton(self.scroll_files, text="+ 导入外部档案(.json)", 
                                       height=28, font=("微软雅黑", 12), fg_color="#3d3d3d",
                                       command=lambda: self.import_external_json(p_box, l_count, b_ok))
        btn_import_json.pack(fill="x", padx=5, pady=(0, 10))

        for f in (self.base_path / "Lists").glob("*.json"):
            # 创建一个容器行
            row = ctk.CTkFrame(self.scroll_files, fg_color="transparent")
            row.pack(fill="x", pady=2)
            
            # 1. 档案名称按钮（点击加载）
            name_btn = ctk.CTkButton(row, text=f.stem, height=32, fg_color="transparent", 
                                    hover_color=THEME["active"], anchor="w",
                                    command=lambda path=f: self.load_file(path, p_box, l_count, b_ok))
            name_btn.pack(side="left", fill="x", expand=True)

            # 2. 导出按钮 (📤)
            export_btn = ctk.CTkButton(row, text="📤", width=30, height=30, fg_color="transparent",
                                      hover_color="#457b9d", command=lambda path=f: self.export_archive(path))
            export_btn.pack(side="left", padx=2)

            # 3. 删除按钮 (❌)
            del_btn = ctk.CTkButton(row, text="❌", width=30, height=30, fg_color="transparent",
                                   hover_color=THEME["danger"], command=lambda path=f: self.delete_archive(path, p_box, l_count, b_ok))
            del_btn.pack(side="right", padx=2)

    # ==================== 档案操作核心函数 ====================

    def delete_archive(self, file_path, p_box, l_count, b_ok):
        """删除档案文件"""
        if messagebox.askyesno("确认删除", f"确定要彻底删除档案 [{file_path.stem}] 吗？"):
            try:
                file_path.unlink() # 物理删除
                self.refresh_files_ui(p_box, l_count, b_ok)
                p_box.delete("0.0", "end") # 清空当前预览，防止误导
                l_count.configure(text="总计: 0 项")
                b_ok.configure(state="disabled")
            except Exception as e:
                messagebox.showerror("错误", f"删除失败: {e}")

    def export_archive(self, file_path):
        """导出档案：将内部 JSON 档案转存为外部 TXT 或 JSON"""
        save_path = filedialog.asksaveasfilename(
            initialfile=file_path.stem,
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("档案文件", "*.json")]
        )
        if save_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                if save_path.endswith(".txt"):
                    with open(save_path, 'w', encoding='utf-8') as f_out:
                        f_out.write("\n".join(data))
                else:
                    with open(save_path, 'w', encoding='utf-8') as f_out:
                        json.dump(data, f_out, ensure_ascii=False, indent=4)
                
                messagebox.showinfo("成功", f"档案已成功导出至：\n{save_path}")
            except Exception as e:
                messagebox.showerror("失败", f"导出出错: {e}")

    def import_external_json(self, p_box, l_count, b_ok):
        """从外部导入一个 .json 档案到软件 Lists 目录下"""
        path = filedialog.askopenfilename(filetypes=[("孤独猫档案", "*.json")])
        if path:
            try:
                # 检查文件名是否已存在
                new_path = self.base_path / "Lists" / Path(path).name
                if new_path.exists():
                    if not messagebox.askyesno("覆盖确认", "同名档案已存在，是否覆盖？"):
                        return
                
                import shutil
                shutil.copy(path, new_path) # 复制文件
                self.refresh_files_ui(p_box, l_count, b_ok)
                messagebox.showinfo("成功", "外部档案已成功存入仓库！")
            except Exception as e:
                messagebox.showerror("错误", f"导入失败: {e}")


    def load_file(self, path, p_box, l_count, b_ok):
        with open(path, 'r', encoding='utf-8') as f:
            self.temp_list = json.load(f)
        self.refresh_preview(p_box, l_count, b_ok)

    def save_list(self, dialog):
        """名单确认后，跳转到规则选择"""
        if not self.temp_list: return
        self.draw_list = list(self.temp_list)
        # 不直接 destroy，而是切换弹窗内容或打开新窗
        dialog.destroy()
        self.open_rule_selector()

    def open_rule_selector(self):
        """进入大厅前的最后一步：规则确认"""
        rule_win = ctk.CTkToplevel(self)
        rule_win.title("⚖️ 抽签规则确认")
        rule_win.geometry("500x550")
        rule_win.attributes("-topmost", True)
        rule_win.grab_set()

        ctk.CTkLabel(rule_win, text="请为本次抽签选择规则", font=("微软雅黑", 20, "bold"), text_color=THEME["accent"]).pack(pady=20)

        # 规则显示与选择
        radio_var = ctk.StringVar(value="纯随机")
        
        for rule_name, info in self.rules_preset.items():
            frame = ctk.CTkFrame(rule_win, fg_color="transparent")
            frame.pack(fill="x", padx=40, pady=10)
            
            rb = ctk.CTkRadioButton(frame, text=rule_name, variable=radio_var, value=rule_name, 
                                   font=("微软雅黑", 16, "bold"), fg_color=THEME["accent"])
            rb.pack(anchor="w")
            
            ctk.CTkLabel(frame, text=f"   └ {info['desc']}", font=("微软雅黑", 13), text_color="gray").pack(anchor="w")

        def final_confirm():
            self.selected_rule = radio_var.get()
            # 重置抽签算法的记忆（冷却池等）
            self.last_winner = None
            self.cooldown_list = []
            
            messagebox.showinfo("就绪", f"规则已应用：【{self.selected_rule}】\n现在进入抽签大厅！", parent=rule_win)
            rule_win.destroy()
            self.show_frame("draw") # 正式进入大厅

        ctk.CTkButton(rule_win, text="确认规则并开启抽签", height=50, fg_color=THEME["accent"], 
                     text_color="#1e1e1e", font=("微软雅黑", 18, "bold"), command=final_confirm).pack(pady=30)


    def toggle_rolling(self):
        if not self.draw_list: 
            messagebox.showwarning("提示", "池内无数据，请先配置名单！")
            return
            
        if not self.rolling:
            # --- 状态 A：开始滚动 ---
            self.rolling = True
            self.btn_action.configure(text="🛑 停止", fg_color=THEME["danger"])
            self.update_animation()
        else:
            # --- 状态 B：停止并揭晓结果 ---
            self.rolling = False
            self.btn_action.configure(text="🚀 开始滚动", fg_color=THEME["accent"])
            
            # 【核心修改点】：不再用简单的 random.choice
            # 而是调用我们刚才写的“规则大脑”来获取最终赢家
            final_winner = self.draw_logic() 
            
            # 将最终选出的赢家显示在大屏幕上
            self.winner_var.set(final_winner)
            
            # 中奖即播报
            self.speak_winner(final_winner)


    def update_animation(self):
        if self.rolling:
            self.winner_var.set(random.choice(self.draw_list))
            self.after(50, self.update_animation)


    def draw_logic(self):
        """【规则引擎】核心抽取算法"""
        import random
        if not self.draw_list: 
            return "名单已空"

        # 获取当前选定的规则参数（如果没有选，默认为纯随机）
        rule = self.rules_preset.get(self.selected_rule, {"repeat": True, "cooldown": 0})
        
        # 1. 准备有效奖池
        valid_pool = list(self.draw_list)
        
        # 2. 规则拦截：如果是冷却模式或不连续模式，剔除小黑屋里的人
        if rule["cooldown"] > 0:
            valid_pool = [item for item in valid_pool if item not in self.cooldown_list]

        # 3. 兜底处理：如果规则太严导致没人可选了
        if not valid_pool:
            return "奖池枯竭"

        # 4. 抽取中奖者
        winner = random.choice(valid_pool)

        # 5. 执行“不放回”逻辑：抽完后从正式名单中移除
        if not rule["repeat"]:
            self.draw_list.remove(winner)
            # 顺便更新一下大厅的状态显示
            if hasattr(self, 'lbl_status'):
                self.lbl_status.configure(text=f"当前池内: {len(self.draw_list)} 项")
        
        # 6. 更新冷却记忆
        self.cooldown_list.append(winner)
        if len(self.cooldown_list) > rule["cooldown"]:
            self.cooldown_list.pop(0) # 释放最早进入小黑屋的人
            
        return winner
    


    def speak_winner(self, winner_name):
        """【智能语音工厂】自动匹配中文女声并调整语速"""
        import pyttsx3
        import threading

        def bg_speak():
            try:
                engine = pyttsx3.init()
                voices = engine.getProperty('voices')
                style = self.voice_var.get()
                
                # --- 智能寻找中文语音包 ---
                chinese_voices = [v for v in voices if "Chinese" in v.name or "Huihui" in v.name or "Yaoyao" in v.name]
                
                # --- 风格参数映射表 ---
                if style == "标准男声":
                    # 默认取第一个中文声音，如果没找到则用系统默认
                    v_id = chinese_voices[0].id if len(chinese_voices) > 0 else voices[0].id
                    engine.setProperty('voice', v_id)
                    engine.setProperty('rate', 160)
                    text = f"恭喜，{winner_name}。"
                
                elif style == "亲切女声":
                    # 尝试寻找第二个中文声音（通常是女声）
                    if len(chinese_voices) > 1:
                        engine.setProperty('voice', chinese_voices[1].id)
                    elif len(chinese_voices) > 0:
                        engine.setProperty('voice', chinese_voices[0].id)
                    
                    engine.setProperty('rate', 140)
                    text = f"好幸运呀！抽中的是：{winner_name}。"
                
                elif style == "灵动童声":
                    engine.setProperty('rate', 230) 
                    text = f"哇哦！快看快看，是{winner_name}小朋友！"
                
                elif style == "搞怪猫咪":
                    # 语速加快：从 100 提升到 140
                    engine.setProperty('rate', 140)
                    text = f"喵呜~ 让我看看是谁被抓住了？原来是，{winner_name}。"
                
                engine.say(text)
                engine.runAndWait()
            except:
                pass

        threading.Thread(target=bg_speak, daemon=True).start()


    

if __name__ == "__main__":
    app = CatDrawApp(); app.mainloop()




# 打包命令：
# pyinstaller --noconfirm --onefile --windowed --icon="catdraw.ico" --name="孤独猫抽签筒1.0" --add-data "C:/CatDraw;C:/CatDraw" "CatDraw.py"
# pyinstaller --clean --noconfirm --onefile --windowed --icon="catdraw.ico" --name="孤独猫抽签筒1.0" "CatDraw.py"