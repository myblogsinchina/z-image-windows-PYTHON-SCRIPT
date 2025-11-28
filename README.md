你可能需要的内容：

pip install flet

pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121

# 安装 ModelScope (负责下载和加载模型)
pip install modelscope

# 安装 Diffusers 及辅助库 (负责画图)
pip install diffusers transformers accelerate



flet支持打包：

pip install flet pyinstaller

flet pack app.py --name "Z-Image-Studio"

打包完成后，您会在项目目录下的 dist/Z-Image-Studio 文件夹中找到最终的 .exe 文件。


记得自己安装Z-IMAGE\CUDA等必备库
