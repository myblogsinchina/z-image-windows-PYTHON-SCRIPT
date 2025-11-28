# file: inference.py
import argparse
import sys
import os
import time
import traceback
import json

# ================= 通信函数 (防崩溃版) =================
def send_msg(type, content):
    try:
        print(f"{type}|{content}")
    except UnicodeEncodeError:
        # 如果遇到无法打印的字符(如Emoji)，进行过滤
        if sys.stdout.encoding:
            enc = sys.stdout.encoding
            safe_content = content.encode(enc, errors='ignore').decode(enc)
            print(f"{type}|{safe_content}")
        else:
            print(f"{type}|{content.encode('ascii', 'ignore').decode('ascii')}")
    sys.stdout.flush()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model_dir", type=str, required=True)
    parser.add_argument("--download_only", action="store_true")
    args = parser.parse_args()

    # ================= 模式 1: 仅下载 =================
    if args.download_only:
        send_msg("STATUS", f"正在下载模型到: {args.model_dir}")
        try:
            from modelscope.hub.snapshot_download import snapshot_download
            snapshot_download("Tongyi-MAI/Z-Image-Turbo", cache_dir=args.model_dir)
            send_msg("RESULT", "DOWNLOAD_OK")
        except Exception as e:
            send_msg("ERROR", str(e))
        return

    # ================= 模式 2: 常驻生成服务 =================
    pipe = None
    generator = None

    try:
        send_msg("STATUS", "正在初始化引擎...")
        import torch
        from modelscope import ZImagePipeline

        if not torch.cuda.is_available():
            send_msg("ERROR", "未检测到 CUDA 显卡")
            return

        send_msg("STATUS", "正在加载模型 (Load Pipeline)...")
        try:
            pipe = ZImagePipeline.from_pretrained(args.model_dir, torch_dtype=torch.bfloat16, low_cpu_mem_usage=False)
        except:
            pipe = ZImagePipeline.from_pretrained("Tongyi-MAI/Z-Image-Turbo", cache_dir=args.model_dir, torch_dtype=torch.bfloat16, low_cpu_mem_usage=False)
        
        pipe.to("cuda")
        generator = torch.Generator("cuda")

        send_msg("STATUS", "模型加载完毕，等待指令...")
        send_msg("READY", "1")

        # 监听循环
        while True:
            try:
                line = sys.stdin.readline()
                if not line: break
                
                line = line.strip()
                if not line: continue

                # 解析指令
                data = json.loads(line)
                
                prompt = data.get("prompt", "")
                steps = int(data.get("steps", 20))
                width = int(data.get("width", 1024))
                height = int(data.get("height", 1024))
                output_path = data.get("output_path", "output.png")
                seed = int(data.get("seed", 42))

                # 设置种子
                generator.manual_seed(seed)
                send_msg("STATUS", f"开始生成 (Seed: {seed})...")

                # === 核心：带详细状态的回调 ===
                def progress_callback(pipe, step_index, timestep, callback_kwargs):
                    current_step = step_index + 1
                    percent = current_step / steps
                    
                    # 1. 发送进度条百分比
                    send_msg("PROGRESS", f"{percent:.2f}")
                    # 2. 发送具体步骤文本 (给 UI 显示用)
                    send_msg("STATUS", f"正在推理: 第 {current_step}/{steps} 步")
                    
                    return callback_kwargs

                # 推理
                image = pipe(
                    prompt=prompt,
                    height=height,
                    width=width,
                    num_inference_steps=steps, 
                    guidance_scale=0.0, 
                    generator=generator,
                    callback_on_step_end=progress_callback,
                ).images[0]

                image.save(output_path)
                send_msg("RESULT", output_path)
                send_msg("STATUS", "生成完成，等待下一次指令...")

            except json.JSONDecodeError:
                continue 
            except Exception as e:
                # 捕获推理过程中的任何错误
                traceback.print_exc()
                send_msg("ERROR", str(e))
                send_msg("STATUS", "发生错误，等待重试...")

    except Exception as e:
        traceback.print_exc()
        send_msg("ERROR", f"致命错误: {str(e)}")

if __name__ == "__main__":
    main()