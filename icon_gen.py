from PIL import Image
import sys
import os

# 图标候选列表：优先使用 AI 生成的高清素材，否则回退到手绘版
icon_candidates = [
    r"C:\Users\王波\.gemini\antigravity\brain\8be21794-8d47-4bc5-9e88-92d6d0f103ae\autosorter_icon_1774713762257.png"
]

def create_icon_from_image(source_path: str, dest_path: str = "app.ico"):
    img = Image.open(source_path).convert("RGBA")
    # 严格按照 Windows ico 多分辨率标准裁剪
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    img.save(dest_path, format="ICO", sizes=sizes)
    print(f"[OK] 成功将 {source_path} 转换并保存为 {dest_path} ({os.path.getsize(dest_path)} bytes)")

def fallback_icon(dest_path: str = "app.ico"):
    """当用户图像不可用时绘制一个简洁的备用图形"""
    size = 256
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([20, 20, 236, 236], radius=50, fill=(24, 117, 240, 255))
    white = (255, 255, 255, 255)
    d.rounded_rectangle([50, 80, 206, 186], radius=10, fill=None, outline=white, width=12)
    d.rectangle([118, 95, 138, 145], fill=white)
    d.polygon([(90, 140), (128, 175), (166, 140)], fill=white)
    img.save(dest_path, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (32, 32)])
    print(f"[FALLBACK] 已绘制备用图标保存至 {dest_path}")

if __name__ == "__main__":
    success = False
    for candidate in icon_candidates:
        if os.path.exists(candidate):
            try:
                create_icon_from_image(candidate)
                success = True
                break
            except Exception as e:
                print(f"[WARN] 转换 {candidate} 失败: {e}")
    
    if not success:
        print("[INFO] 候选图像不可用，使用备用绘制...")
        fallback_icon()
