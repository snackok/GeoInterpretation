# 环境设置说明

## 在新机器上设置环境

### 前提条件
- 安装 Python 3.12.10（必须与当前版本一致）
- 确保勾选 "Add Python to PATH" 选项

### 步骤

1. **创建虚拟环境**
   ```powershell
   python -m venv .venv
   ```

2. **激活虚拟环境**
   ```powershell
   .\.venv\Scripts\activate
   ```

3. **安装依赖**
   ```powershell
   pip install -r requirements.txt
   ```

4. **运行程序**
   ```powershell
   python 61Main.py
   ```

### 注意事项

- GDAL 可能需要从 [Unofficial Windows Binaries](https://www.lfd.uci.edu/~gohlke/pythonlibs/#gdal) 下载对应的 wheel 文件
- 如果 pip install GDAL 失败，请下载 `GDAL-3.9.2-cp312-cp312-win_amd64.whl` 并使用：
  ```powershell
  pip install GDAL-3.9.2-cp312-cp312-win_amd64.whl
  ```

### 打包成独立可执行文件（可选）

如果需要在不安装 Python 的机器上运行：

```powershell
pip install pyinstaller
pyinstaller --onefile 61Main.py
```

生成的 `.exe` 文件可以在任何 Windows 机器上直接运行。
