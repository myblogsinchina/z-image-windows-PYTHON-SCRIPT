# file: app.py
import flet as ft
import subprocess
import threading
import os
import sys
import time
import json
import random

def main(page: ft.Page):
    page.title = "Z-Image Turbo Studio v3.5 (最终增强版)"
    page.window_width = 1200
    page.window_height = 950
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 0

    # ================= 全局状态 =================
    backend = {
        "process": None,
        "is_ready": False,
        "is_generating": False
    }

    base_dir = os.getcwd()
    default_model_dir = os.path.join(base_dir, "model")
    default_output_dir = os.path.join(base_dir, "output")
    
    for d in [default_model_dir, default_output_dir]:
        if not os.path.exists(d):
            try: os.makedirs(d)
            except: pass

    # ================= UI 组件定义 =================
    
    title_text = ft.Text("✨ Z-Image Creator", size=24, weight=ft.FontWeight.BOLD, color="blueGrey900")

    # --- 路径配置 ---
    model_path_input = ft.TextField(label="模型路径", value=default_model_dir, text_size=12, height=40, expand=True, border_color="blue200")
    output_path_input = ft.TextField(label="图片保存路径", value=default_output_dir, text_size=12, height=40, expand=True, border_color="blue200")

    def pick_folder_result(e: ft.FilePickerResultEvent):
        if e.path:
            if page.data == "model": model_path_input.value = e.path
            else: output_path_input.value = e.path
            page.update()
    
    dir_picker = ft.FilePicker(on_result=pick_folder_result)
    page.overlay.append(dir_picker)

    btn_pick_model = ft.IconButton(icon=ft.Icons.FOLDER, on_click=lambda _: (setattr(page, 'data', 'model'), dir_picker.get_directory_path()), icon_color="blue600")
    btn_pick_output = ft.IconButton(icon=ft.Icons.IMAGE_SEARCH, on_click=lambda _: (setattr(page, 'data', 'output'), dir_picker.get_directory_path()), icon_color="orange600")
    
    download_btn = ft.ElevatedButton("下载模型", icon=ft.Icons.DOWNLOAD, style=ft.ButtonStyle(color="white", bgcolor="green600"), height=40)

    # --- 生成参数 ---
    prompt_input = ft.TextField(
        label="提示词 (Prompt)", 
        multiline=True, 
        min_lines=3, 
        max_lines=5, 
        text_size=14, 
        border_color="blue200", 
        value="Young Chinese woman in red Hanfu, intricate embroidery, cyberpunk neon lighting background"
    )

    # 1. 步数滑动条 (带实时数字显示)
    steps_val_text = ft.Text("20", weight="bold", size=14, color="blue")
    
    def on_steps_change(e):
        steps_val_text.value = str(int(e.control.value))
        page.update()

    steps_slider = ft.Slider(
        min=1, max=50, divisions=49, value=20, 
        label="{value}", 
        on_change=on_steps_change
    )
    
    # 2. 种子控制
    seed_input = ft.TextField(label="种子 (Seed)", value="42", width=150, text_size=12, disabled=True, border_color="blue200")
    
    def on_seed_switch_change(e):
        seed_input.disabled = e.control.value # 如果是随机(True)，则禁用输入框
        page.update()

    seed_switch = ft.Switch(label="随机种子", value=True, on_change=on_seed_switch_change)

    # 尺寸
    size_dropdown = ft.Dropdown(
        label="尺寸", width=200, 
        options=[ft.dropdown.Option("1024x1024"), ft.dropdown.Option("768x1024"), ft.dropdown.Option("1024x768")], 
        value="1024x1024", 
        border_color="blue200"
    )

    # --- 状态与显示 ---
    status_text = ft.Text("准备就绪", size=12, color="grey500", weight="bold")
    engine_status_dot = ft.Container(width=10, height=10, border_radius=5, bgcolor="grey")
    engine_status_label = ft.Text("引擎未启动", size=10, color="grey")

    console_log = ft.Column(scroll=ft.ScrollMode.ALWAYS, auto_scroll=True, height=120)
    console_container = ft.Container(content=console_log, bgcolor="grey50", border_radius=5, padding=5, border=ft.border.all(1, "grey200"))
    
    progress_bar = ft.ProgressBar(width=300, color="blue", bgcolor="blue50", value=0, visible=False)
    
    image_view = ft.Image(src="https://via.placeholder.com/1024x1024.png?text=Preview", width=600, height=600, fit=ft.ImageFit.CONTAIN, border_radius=ft.border_radius.all(12))
    image_card = ft.Container(content=image_view, alignment=ft.alignment.center, bgcolor="white", border_radius=12, padding=10, opacity=0.8, animate_opacity=300)

    # ================= 核心逻辑 =================

    def log_msg(msg, color="grey"):
        console_log.controls.append(ft.Text(msg, size=10, color=color, font_family="Consolas"))
        if len(console_log.controls) > 50: console_log.controls.pop(0)
        page.update()

    def update_engine_status(status_type):
        if status_type == "OFF":
            engine_status_dot.bgcolor = "grey"
            engine_status_label.value = "引擎未启动"
        elif status_type == "LOADING":
            engine_status_dot.bgcolor = "orange"
            engine_status_label.value = "模型加载中..."
        elif status_type == "READY":
            engine_status_dot.bgcolor = "green"
            engine_status_label.value = "引擎运行中"
        page.update()

    # --- 启动后台 ---
    def start_backend_service():
        if backend["process"] and backend["process"].poll() is None: return

        update_engine_status("LOADING")
        status_text.value = "正在启动后台引擎..."
        status_text.color = "blue"
        page.update()

        python_exec = sys.executable
        script_path = "inference.py"
        model_dir = model_path_input.value

        try:
            proc = subprocess.Popen(
                [python_exec, "-u", script_path, "--model_dir", model_dir],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors='replace',
                bufsize=1
            )
            backend["process"] = proc
            threading.Thread(target=listen_to_backend, args=(proc,), daemon=True).start()
            
        except Exception as e:
            log_msg(f"启动失败: {e}", "red")
            update_engine_status("OFF")

    # --- 监听后台 ---
    def listen_to_backend(proc):
        while True:
            try:
                line = proc.stdout.readline()
                if not line: break
                
                line = line.strip()
                if "|" in line:
                    parts = line.split("|", 1)
                    msg_type, msg_content = parts[0], parts[1]

                    if msg_type == "STATUS":
                        # 3. 显示详细推理状态 (如: 第 5/20 步)
                        status_text.value = msg_content
                        # 如果不是普通的“正在生成”，则不用改颜色，如果是错误恢复等可以改回
                        if "错误" not in msg_content:
                            status_text.color = "blue"
                        page.update()
                    elif msg_type == "READY":
                        backend["is_ready"] = True
                        backend["is_generating"] = False
                        update_engine_status("READY")
                        log_msg(">>> 引擎就绪", "green")
                        generate_btn.disabled = False
                        generate_btn.text = "🚀 立即生成"
                        page.update()
                    elif msg_type == "PROGRESS":
                        try:
                            progress_bar.value = float(msg_content)
                            page.update()
                        except: pass
                    elif msg_type == "RESULT":
                        backend["is_generating"] = False
                        if msg_content == "DOWNLOAD_OK":
                            status_text.value = "下载完成"
                        else:
                            # 4. 图片回显 (加时间戳)
                            img_path = msg_content.strip()
                            image_view.src = f"{img_path}?t={time.time()}"
                            image_card.opacity = 1.0
                            status_text.value = "✨ 生成完成"
                            status_text.color = "green"
                            log_msg(f"已保存: {img_path}", "green")
                            
                        generate_btn.disabled = False
                        generate_btn.text = "🚀 立即生成"
                        progress_bar.visible = False
                        page.update()
                    elif msg_type == "ERROR":
                        backend["is_generating"] = False
                        # 4. 错误显示
                        log_msg(f"Error: {msg_content}", "red")
                        status_text.value = f"错误: {msg_content}"
                        status_text.color = "red"
                        generate_btn.disabled = False
                        generate_btn.text = "🚀 立即生成"
                        page.update()
                else:
                    log_msg(line)
            except Exception as e:
                print(f"监听异常: {e}")
                break
        
        update_engine_status("OFF")
        backend["process"] = None
        backend["is_ready"] = False
        backend["is_generating"] = False
        generate_btn.disabled = False
        generate_btn.text = "🚀 启动并生成"

    # --- 发送指令 ---
    def send_generation_command(e):
        # 下载逻辑
        if e.control.data == "download":
            status_text.value = "正在调用下载..."
            python_exec = sys.executable
            subprocess.Popen([python_exec, "inference.py", "--model_dir", model_path_input.value, "--download_only"])
            return

        # 中止逻辑
        if backend["is_generating"]:
            if backend["process"]:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(backend["process"].pid)], capture_output=True)
            return

        # 启动/检查逻辑
        if not backend["process"] or backend["process"].poll() is not None:
            log_msg("正在冷启动引擎...", "orange")
            start_backend_service()
            return
        if not backend["is_ready"]:
            status_text.value = "引擎加载中..."
            status_text.color = "orange"
            page.update()
            return

        # 发送指令
        backend["is_generating"] = True
        generate_btn.text = "🛑 中止推理"
        progress_bar.visible = True
        progress_bar.value = 0
        page.update()

        size_str = size_dropdown.value.split(" ")[0]
        w, h = map(int, size_str.split("x"))
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        out_file = os.path.join(output_path_input.value, f"img_{timestamp}.png")
        
        # 5. 种子逻辑处理
        if seed_switch.value:
            # 随机模式：前端生成随机数
            current_seed = random.randint(0, 999999999)
            log_msg(f"使用随机种子: {current_seed}", "blue")
        else:
            # 指定模式：尝试读取输入框，如果非法则用默认
            try:
                current_seed = int(seed_input.value)
                log_msg(f"使用指定种子: {current_seed}", "blue")
            except:
                current_seed = 42
                log_msg("种子输入无效，重置为 42", "orange")

        command = {
            "prompt": prompt_input.value,
            "steps": int(steps_slider.value),
            "width": w, "height": h,
            "output_path": out_file,
            "seed": current_seed
        }

        try:
            input_str = json.dumps(command) + "\n"
            backend["process"].stdin.write(input_str)
            backend["process"].stdin.flush()
        except Exception as ex:
            log_msg(f"发送失败: {ex}", "red")
            backend["is_generating"] = False

    # ================= 布局 =================
    
    download_btn.on_click = send_generation_command
    download_btn.data = "download"

    generate_btn = ft.ElevatedButton(
        text="🚀 启动并生成",
        icon=ft.Icons.PLAY_ARROW,
        style=ft.ButtonStyle(color="white", bgcolor="blue600", padding=20, shape=ft.RoundedRectangleBorder(radius=8)),
        on_click=send_generation_command,
        width=200
    )

    sidebar = ft.Container(
        width=380, padding=20, bgcolor="grey50", 
        content=ft.Column(controls=[
            title_text, 
            ft.Row([engine_status_dot, engine_status_label], vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Divider(color="transparent", height=10),
            
            ft.Text("⚙️ 路径配置", weight="bold"),
            ft.Row([model_path_input, btn_pick_model], spacing=5),
            ft.Row([output_path_input, btn_pick_output], spacing=5),
            download_btn,
            ft.Divider(color="grey300", height=20),
            
            ft.Text("🎨 生成参数", weight="bold"),
            prompt_input,
            size_dropdown,
            
            # 步数控制行
            ft.Row([ft.Text("推理步数:"), steps_val_text], spacing=10),
            steps_slider,
            
            # 种子控制行
            ft.Row([seed_switch, seed_input], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            
            ft.Divider(color="transparent", height=20),
            generate_btn,
            progress_bar,
            status_text,
            
            ft.Divider(color="grey300", height=10),
            console_container
        ], scroll=ft.ScrollMode.AUTO)
    )

    content_area = ft.Container(
        expand=True, bgcolor="white", alignment=ft.alignment.center,
        content=ft.Column(
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[image_card, ft.Text("Result Preview", color="grey300")]
        )
    )

    page.add(ft.Row([sidebar, content_area], spacing=0, expand=True))

if __name__ == "__main__":
    ft.app(target=main)