import os
import sys

print("Python version:", sys.version)
print("Current directory:", os.getcwd())

# 测试1: 导入基本库
try:
    print("\n测试1: 导入基本库")
    import tkinter as tk
    from tkinter import messagebox
    print("[OK] 成功导入tkinter")
except Exception as e:
    print(f"[ERROR] 导入tkinter失败: {e}")

# 测试2: 导入PIL库
try:
    print("\n测试2: 导入PIL库")
    from PIL import Image, ImageTk
    print("[OK] 成功导入PIL")
except Exception as e:
    print(f"[ERROR] 导入PIL失败: {e}")

# 测试3: 导入GDAL库
try:
    print("\n测试3: 导入GDAL库")
    from osgeo import gdal, ogr, osr
    print("[OK] 成功导入GDAL")
    print(f"GDAL版本: {gdal.__version__}")
except Exception as e:
    print(f"[ERROR] 导入GDAL失败: {e}")

# 测试4: 创建Tk窗口
try:
    print("\n测试4: 创建Tk窗口")
    root = tk.Tk()
    root.title("测试窗口")
    root.geometry("400x300")
    print("[OK] 成功创建Tk窗口")
    
    # 测试5: 显示简单窗口
    label = tk.Label(root, text="测试窗口")
    label.pack(pady=20)
    print("[OK] 成功添加标签")
    
    # 测试6: 尝试打开测试文件
    print("\n测试6: 尝试打开测试文件")
    test_file = r"I:\03Paper\01Rock\Data\DEM30\HGY_DEM30.tif"
    if os.path.exists(test_file):
        print(f"[OK] 测试文件存在: {test_file}")
        
        # 测试7: 使用GDAL打开文件
        try:
            print("\n测试7: 使用GDAL打开文件")
            dataset = gdal.Open(test_file)
            if dataset:
                print(f"[OK] 成功打开DEM文件")
                print(f"文件尺寸: {dataset.RasterXSize}x{dataset.RasterYSize}")
                dataset = None
            else:
                print("[ERROR] 无法打开DEM文件")
        except Exception as e:
            print(f"[ERROR] 使用GDAL打开文件失败: {e}")
    else:
        print(f"[ERROR] 测试文件不存在: {test_file}")
    
    # 关闭窗口
    root.destroy()
    print("[OK] 成功关闭窗口")
except Exception as e:
    print(f"[ERROR] 创建Tk窗口失败: {e}")
    import traceback
    traceback.print_exc()

print("\n测试完成")
input("按回车键退出...")
