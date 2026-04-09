import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageTk
import os
import math
import random

# 尝试导入GDAL库的OGR模块，用于创建SHP文件
try:
    from osgeo import gdal, ogr, osr
except ImportError:
    messagebox.showinfo("提示", "GDAL库未安装，保存为SHP文件功能将不可用")
    gdal = None
    ogr = None
    osr = None


class GeoUtils:
    """地理解译工具类，封装共用功能"""
    
    @staticmethod
    def calculate_ri(profile_length, proj_length):
        """
        计算RI值 (剖面长度-投影长度)/投影长度
        
        Args:
            profile_length: 剖面长度
            proj_length: 投影长度
            
        Returns:
            RI值，如果投影长度为0则返回0
        """
        if proj_length > 0:
            return (profile_length - proj_length) / proj_length
        return 0
    
    @staticmethod
    def calculate_rl(profile_length, planar_length):
        """
        计算线粗糙度Rl = 剖面长/投影长 - 1
        
        Args:
            profile_length: 剖面长度
            planar_length: 投影长度
            
        Returns:
            Rl值，如果投影长度为0则返回0
        """
        if planar_length > 0:
            return profile_length / planar_length - 1
        return 0
    
    @staticmethod
    def rose_to_cartesian_angle(rose_angle):
        """
        将玫瑰花图角度转换为笛卡尔坐标系角度
        玫瑰花图：正北为0度，顺时针递增
        笛卡尔坐标系：正东为0度，逆时针递增
        
        Args:
            rose_angle: 玫瑰花图角度（0-360）
            
        Returns:
            笛卡尔坐标系角度
        """
        cartesian_angle = 90 - rose_angle
        if cartesian_angle < 0:
            cartesian_angle += 360
        return cartesian_angle
    
    @staticmethod
    def cartesian_to_rose_angle(cartesian_angle):
        """
        将笛卡尔坐标系角度转换为玫瑰花图角度
        玫瑰花图：正北为0度，顺时针递增
        笛卡尔坐标系：正东为0度，逆时针递增
        
        Args:
            cartesian_angle: 笛卡尔坐标系角度（0-360）
            
        Returns:
            玫瑰花图角度
        """
        rose_angle = 90 - cartesian_angle
        if rose_angle < 0:
            rose_angle += 360
        return rose_angle
    
    @staticmethod
    def normalize_angle(angle):
        """
        规范化角度到0-360范围
        
        Args:
            angle: 角度值
            
        Returns:
            规范化后的角度（0-360）
        """
        angle = angle % 360
        if angle < 0:
            angle += 360
        return angle
    
    @staticmethod
    def angle_difference(angle1, angle2):
        """
        计算两个角度之间的最小差值
        
        Args:
            angle1: 第一个角度
            angle2: 第二个角度
            
        Returns:
            角度差值（0-180）
        """
        diff = abs(angle1 - angle2)
        if diff > 180:
            diff = 360 - diff
        return diff
    
    @staticmethod
    def calculate_tick_interval(max_value):
        """
        根据最大值确定合适的刻度间隔
        
        Args:
            max_value: 最大值
            
        Returns:
            (tick_interval, max_tick) 刻度间隔和最大刻度值
        """
        if max_value <= 0.1:
            return 0.02, 0.1
        elif max_value <= 0.2:
            return 0.05, 0.2
        elif max_value <= 0.5:
            return 0.1, 0.5
        elif max_value <= 1.0:
            return 0.2, 1.0
        else:
            tick_interval = 0.5
            max_tick = math.ceil(max_value / 0.5) * 0.5
            return tick_interval, max_tick


class GeoInterpretationApp:
    def __init__(self, root):
        self.root = root
        self.root.title("GeoInterpretation - 影像查看器")
        self.root.geometry("1200x800")
        
        self.current_image = None
        self.image_label = None
        
        self.create_menu()
        self.create_main_area()
    
    def create_menu(self):
        menubar = tk.Menu(self.root)
        
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="打开", command=self.open_file)
        file_menu.add_command(label="保存为SHP", command=self.save_as_shp)
        file_menu.add_command(label="关闭", command=self.close_file)
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self.root.quit)
        
        menubar.add_cascade(label="文件", menu=file_menu)
        
        draw_menu = tk.Menu(menubar, tearoff=0)
        draw_menu.add_command(label="绘制一条线", command=self.draw_random_lines)
        draw_menu.add_command(label="绘制10条线", command=self.draw_ten_lines)
        draw_menu.add_command(label="绘制多条线", command=self.draw_multiple_lines)
        
        menubar.add_cascade(label="绘制", menu=draw_menu)
        
        self.root.config(menu=menubar)
    
    def create_main_area(self):
        # 初始化线段数据存储
        self.lines_data = []
        # 记录原始图像尺寸和地理信息
        self.original_image_width = 0
        self.original_image_height = 0
        self.geotransform = None  # 地理变换参数
        self.projection = None  # 投影信息
        
        # 初始化视图参数
        self.zoom_level = 1.0
        self.pan_offset = (0, 0)
        self.is_panning = False
        self.is_querying = False
        self.last_pan_position = (0, 0)
        
        self.main_frame = tk.Frame(self.root, bg="#f0f0f0")
        self.main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 工具栏
        self.toolbar = tk.Frame(self.main_frame, bg="#e0e0e0", bd=1, relief=tk.RAISED)
        self.toolbar.pack(side=tk.TOP, fill=tk.X)
        
        # 工具栏按钮
        # 测试按钮（放在第一个位置）
        self.test_btn = tk.Button(self.toolbar, text="测试", command=self.open_test_file, bg="#4CAF50", fg="white", font=('SimHei', 9, 'bold'))
        self.test_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        # 保存按钮
        self.save_btn = tk.Button(self.toolbar, text="保存", command=self.save_as_shp, bg="#2196F3", fg="white", font=('SimHei', 9, 'bold'))
        self.save_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        self.zoom_in_btn = tk.Button(self.toolbar, text="放大", command=self.zoom_in)
        self.zoom_in_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        self.zoom_out_btn = tk.Button(self.toolbar, text="缩小", command=self.zoom_out)
        self.zoom_out_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        self.reset_btn = tk.Button(self.toolbar, text="复位", command=self.reset_view)
        self.reset_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        self.pan_btn = tk.Button(self.toolbar, text="移动", command=self.toggle_pan)
        self.pan_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        self.query_btn = tk.Button(self.toolbar, text="查询", command=self.toggle_query)
        self.query_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        self.profile_btn = tk.Button(self.toolbar, text="剖面", command=self.toggle_profile)
        self.profile_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        # 绘制线段按钮
        self.draw_one_line_btn = tk.Button(self.toolbar, text="绘制1条线", command=self.draw_one_line)
        self.draw_one_line_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        self.draw_ten_lines_btn = tk.Button(self.toolbar, text="绘制10条线", command=self.draw_ten_lines)
        self.draw_ten_lines_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        # 绘制100条线按钮
        self.draw_hundred_lines_btn = tk.Button(self.toolbar, text="绘制100条线", command=self.draw_hundred_lines)
        self.draw_hundred_lines_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        # 清除按钮
        self.clear_btn = tk.Button(self.toolbar, text="清除", command=self.clear_all_lines, bg="#f44336", fg="white", font=('SimHei', 9, 'bold'))
        self.clear_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        # 玫瑰花图按钮
        self.rose_btn = tk.Button(self.toolbar, text="玫瑰花图", command=self.show_rose_diagram, bg="#FF9800", fg="white", font=('SimHei', 9, 'bold'))
        self.rose_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        # 左右分割布局
        self.left_frame = tk.Frame(self.main_frame, bg="#f0f0f0")
        self.right_frame = tk.Frame(self.main_frame, bg="#f0f0f0", width=400)
        
        self.left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=False)
        
        # 左边：Canvas用于显示影像
        self.canvas = tk.Canvas(self.left_frame, bg="#f0f0f0")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        
        # 绑定鼠标移动事件
        self.canvas.bind("<Motion>", self.on_mouse_move)
        # 绑定鼠标按下事件（用于移动功能）
        self.canvas.bind("<Button-1>", self.on_mouse_down)
        # 绑定鼠标释放事件
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)
        # 绑定鼠标拖动事件
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        
        # 右边：使用Notebook控件支持tab切换
        self.right_notebook = ttk.Notebook(self.right_frame)
        self.right_notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 第一个tab：线段信息
        self.line_info_frame = tk.Frame(self.right_notebook)
        self.right_notebook.add(self.line_info_frame, text="线段信息")
        
        # 线段信息标题
        self.right_frame_title = tk.Label(self.line_info_frame, text="线段信息", font=("SimHei", 12, "bold"), bg="#f0f0f0")
        self.right_frame_title.pack(pady=10)
        
        # 创建表格控件
        self.line_tree = ttk.Treeview(self.line_info_frame, columns=('id', 'planar_length', 'profile_length', 'ratio', 'direction'), show='headings')
        
        # 保存排序状态
        self.sort_column = None
        self.sort_order = 'asc'
        
        # 设置列标题和点击事件
        self.line_tree.heading('id', text='序号', command=lambda: self.sort_tree('id'))
        self.line_tree.heading('planar_length', text='平面长', command=lambda: self.sort_tree('planar_length'))
        self.line_tree.heading('profile_length', text='剖面长度', command=lambda: self.sort_tree('profile_length'))
        self.line_tree.heading('ratio', text='Rl', command=lambda: self.sort_tree('ratio'))
        self.line_tree.heading('direction', text='方向', command=lambda: self.sort_tree('direction'))
        
        # 设置列宽
        self.line_tree.column('id', width=50, anchor=tk.CENTER)
        self.line_tree.column('planar_length', width=90, anchor=tk.CENTER)
        self.line_tree.column('profile_length', width=90, anchor=tk.CENTER)
        self.line_tree.column('ratio', width=90, anchor=tk.CENTER)
        self.line_tree.column('direction', width=90, anchor=tk.CENTER)
        
        # 打包表格
        self.line_tree.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)
        
        # 第二个tab：玫瑰花图
        self.rose_frame = tk.Frame(self.right_notebook)
        self.right_notebook.add(self.rose_frame, text="玫瑰花图")
        
        # 玫瑰花图标题
        self.rose_title = tk.Label(self.rose_frame, text="线段方向玫瑰花图", font=("SimHei", 12, "bold"), bg="#f0f0f0")
        self.rose_title.pack(pady=10)
        
        # 玫瑰花图画布
        self.rose_canvas = tk.Canvas(self.rose_frame, bg="white")
        self.rose_canvas.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        # 绑定鼠标点击事件
        self.rose_canvas.bind("<Button-1>", self.on_rose_canvas_click)
        
        # 剖面显示面板
        self.profile_frame = tk.Frame(self.root, bg="white", bd=1, relief=tk.RAISED, height=200)
        self.profile_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=5)
        self.profile_frame.pack_propagate(False)  # 保持固定高度
        self.profile_frame.pack_forget()  # 默认隐藏
        
        # 使用PanedWindow分割剖面面板为左右两部分
        self.profile_paned = tk.PanedWindow(self.profile_frame, orient=tk.HORIZONTAL, bg="white")
        self.profile_paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左边：剖面画布 - 可扩展
        self.profile_left_frame = tk.Frame(self.profile_paned, bg="white")
        self.profile_paned.add(self.profile_left_frame, stretch="always")
        
        # 剖面标题
        self.profile_title = tk.Label(self.profile_left_frame, text="DEM剖面", font=("SimHei", 10, "bold"), bg="white")
        self.profile_title.pack(pady=2)
        
        # 剖面画布
        self.profile_canvas = tk.Canvas(self.profile_left_frame, bg="white", height=150)
        self.profile_canvas.pack(fill=tk.BOTH, expand=True, padx=5, pady=2)
        
        # 绑定剖面画布的鼠标事件
        self.profile_canvas.bind("<Button-1>", self.on_profile_click)
        self.profile_canvas.bind("<B1-Motion>", self.on_profile_drag)
        self.profile_canvas.bind("<ButtonRelease-1>", self.on_profile_release)
        
        # 右边：信息显示区域 - 固定宽度，与上部右侧列表区域一致
        self.profile_right_frame = tk.Frame(self.profile_paned, bg="white")
        self.profile_paned.add(self.profile_right_frame, width=400, stretch="never")
        
        # 信息标题
        self.profile_info_title = tk.Label(self.profile_right_frame, text="剖面信息", font=("SimHei", 10, "bold"), bg="white")
        self.profile_info_title.pack(pady=5)
        
        # 信息标签
        self.profile_info_x = tk.Label(self.profile_right_frame, text="X: ", font=("SimHei", 9), bg="white", anchor=tk.W)
        self.profile_info_x.pack(fill=tk.X, padx=10, pady=2)
        
        self.profile_info_y = tk.Label(self.profile_right_frame, text="Y: ", font=("SimHei", 9), bg="white", anchor=tk.W)
        self.profile_info_y.pack(fill=tk.X, padx=10, pady=2)
        
        self.profile_info_proj_length = tk.Label(self.profile_right_frame, text="投影长度: ", font=("SimHei", 9), bg="white", anchor=tk.W)
        self.profile_info_proj_length.pack(fill=tk.X, padx=10, pady=2)
        
        self.profile_info_profile_length = tk.Label(self.profile_right_frame, text="剖面长度: ", font=("SimHei", 9), bg="white", anchor=tk.W)
        self.profile_info_profile_length.pack(fill=tk.X, padx=10, pady=2)
        
        self.profile_info_ratio = tk.Label(self.profile_right_frame, text="RI: ", font=('SimHei', 9), bg="white", anchor=tk.W)
        self.profile_info_ratio.pack(fill=tk.X, padx=10, pady=2)
        
        # 采样点个数
        self.profile_info_sampling_points = tk.Label(self.profile_right_frame, text="采样点个数: ", font=('SimHei', 9), bg="white", anchor=tk.W)
        self.profile_info_sampling_points.pack(fill=tk.X, padx=10, pady=2)
        
        # 保存当前选中的线段索引和点标记
        self.current_line_index = None
        self.point_marker = None  # 用于保存在DEM影像上显示的点标记
        self.is_dragging_profile = False  # 是否正在拖动剖面上的点
        self.drag_start_x = None  # 拖动开始的X坐标
        
        # 状态栏
        self.status_bar = tk.Label(self.root, text="坐标: X=0, Y=0", bd=1, relief=tk.SUNKEN, anchor=tk.W)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
        # 绑定窗口大小变化事件
        self.root.bind('<Configure>', self.on_configure)
    
    def open_file(self):
        file_path = filedialog.askopenfilename(
            title="选择TIFF影像文件",
            filetypes=[
                ("TIFF文件", "*.tif *.tiff"),
                ("所有文件", "*.*")
            ]
        )
        
        if file_path:
            try:
                self.display_image(file_path)
            except Exception as e:
                messagebox.showerror("错误", f"无法打开文件: {str(e)}")
    
    def open_test_file(self):
        """打开测试文件"""
        test_file_path = r"I:\03Paper\01Rock\Data\DEM30\HGY_DEM30.tif"
        try:
            self.display_image(test_file_path)
        except Exception as e:
            messagebox.showerror("错误", f"无法打开测试文件: {str(e)}")
    
    def save_as_shp(self):
        """保存线段为SHP文件"""
        # 检查是否有线段数据
        if not self.lines_data:
            messagebox.showwarning("警告", "没有线段数据可保存")
            return
        
        # 检查是否安装了GDAL库
        if not ogr or not osr:
            messagebox.showerror("错误", "GDAL库未安装，无法保存为SHP文件")
            return
        
        # 打开文件对话框，让用户选择保存位置
        file_path = filedialog.asksaveasfilename(
            title="保存为SHP文件",
            defaultextension=".shp",
            filetypes=[
                ("Shapefile文件", "*.shp"),
                ("所有文件", "*.*")
            ]
        )
        
        if not file_path:
            return
        
        try:
            # 创建SHP文件
            driver = ogr.GetDriverByName("ESRI Shapefile")
            if os.path.exists(file_path):
                driver.DeleteDataSource(file_path)
            
            data_source = driver.CreateDataSource(file_path)
            
            # 创建空间参考系统
            srs = osr.SpatialReference()
            if self.projection:
                # 使用影像的投影
                srs.ImportFromWkt(self.projection)
            else:
                # 使用默认的WGS84投影
                srs.ImportFromEPSG(4326)
            
            # 创建线图层
            layer = data_source.CreateLayer("lines", srs, ogr.wkbLineString)
            
            # 添加属性字段（使用不超过10个字符的字段名，因为SHP文件字段名长度有限制）
            layer.CreateField(ogr.FieldDefn("ID", ogr.OFTString))
            layer.CreateField(ogr.FieldDefn("PLANAR_LEN", ogr.OFTReal))
            layer.CreateField(ogr.FieldDefn("PROF_LEN", ogr.OFTReal))
            layer.CreateField(ogr.FieldDefn("RATIO", ogr.OFTReal))
            layer.CreateField(ogr.FieldDefn("DIRECTION", ogr.OFTReal))
            
            # 保存线段数据
            for line_info in self.lines_data:
                # 创建线要素
                feature = ogr.Feature(layer.GetLayerDefn())
                
                # 创建线几何对象
                line = ogr.Geometry(ogr.wkbLineString)
                line.AddPoint(line_info["start"][0], line_info["start"][1])
                line.AddPoint(line_info["end"][0], line_info["end"][1])
                
                # 设置几何对象
                feature.SetGeometry(line)
                
                # 设置属性值
                feature.SetField("ID", f"L{line_info['id']}")
                feature.SetField("PLANAR_LEN", line_info["length"])
                feature.SetField("PROF_LEN", line_info["profile_length"])
                
                # 计算线粗糙度Rl = 剖面长/投影长 - 1
                if line_info["length"] > 0:
                    ratio = line_info["profile_length"] / line_info["length"] - 1
                else:
                    ratio = 0
                feature.SetField("RATIO", ratio)
                
                # 设置方向
                feature.SetField("DIRECTION", line_info["direction"])
                
                # 添加要素到图层
                layer.CreateFeature(feature)
                
                # 释放资源
                feature = None
                line = None
            
            # 关闭数据源
            data_source = None
            
            messagebox.showinfo("成功", f"线段已保存为SHP文件: {file_path}")
            
        except Exception as e:
            messagebox.showerror("错误", f"保存SHP文件失败: {str(e)}")
    
    def display_image(self, file_path):
        try:
            # 尝试使用GDAL读取DEM数据
            if gdal:
                try:
                    dataset = gdal.Open(file_path)
                    if dataset:
                        self.geotransform = dataset.GetGeoTransform()
                        # 尝试获取投影信息
                        self.projection = dataset.GetProjection()
                        # 保存DEM数据集
                        self.dem_dataset = dataset
                        
                        # 读取DEM数据
                        band = dataset.GetRasterBand(1)
                        dem_data = band.ReadAsArray()
                        
                        # 计算数据范围
                        min_val = dem_data.min()
                        max_val = dem_data.max()
                        
                        # 线性拉伸
                        if max_val > min_val:
                            # 映射到0-255范围
                            stretched_data = ((dem_data - min_val) / (max_val - min_val) * 255).astype('uint8')
                        else:
                            # 数据范围为0，直接设置为0
                            stretched_data = dem_data.astype('uint8')
                        
                        # 创建PIL图像
                        image = Image.fromarray(stretched_data, mode='L')
                    else:
                        print(f"无法打开DEM数据集: {file_path}")
                        self.dem_dataset = None
                        # 尝试使用PIL打开
                        image = Image.open(file_path)
                except Exception as e:
                    print(f"读取地理信息失败: {e}")
                    self.geotransform = None
                    self.projection = None
                    self.dem_dataset = None
                    # 尝试使用PIL打开
                    image = Image.open(file_path)
            else:
                # 没有GDAL，使用PIL打开
                image = Image.open(file_path)
            
            # 保存当前文件路径
            self.current_file_path = file_path
            
            # 记录原始图像尺寸
            self.original_image_width = image.width
            self.original_image_height = image.height
            
            # 如果没有地理信息，使用默认值
            if not self.geotransform:
                self.geotransform = (0, 1, 0, 0, 0, -1)  # 默认地理变换
                self.projection = None
                self.dem_dataset = None
            
            # 保存原始图像
            self.original_image = image
            
            # 重置视图参数
            self.zoom_level = 1.0
            self.pan_offset = (0, 0)
            
            # 绘制图像
            self.redraw_image()
            
            # 清空线段数据和表格
            self.lines_data = []
            # 清空表格
            for item in self.line_tree.get_children():
                self.line_tree.delete(item)
            
            self.root.title(f"GeoInterpretation - {os.path.basename(file_path)}")
            
        except Exception as e:
            raise Exception(f"读取图像失败: {str(e)}")
    
    def redraw_image(self):
        """重新绘制图像，考虑缩放和移动"""
        if not hasattr(self, 'original_image') or not self.original_image:
            return
        
        # 计算显示图像尺寸
        canvas_width = self.left_frame.winfo_width()
        canvas_height = self.left_frame.winfo_height()
        
        if canvas_width <= 1 or canvas_height <= 1:
            return
        
        # 计算适应窗口的缩放比例
        if self.zoom_level == 1.0 and self.pan_offset == (0, 0):
            # 初始显示时，计算适应窗口的缩放比例
            img_ratio = self.original_image.width / self.original_image.height
            canvas_ratio = canvas_width / canvas_height
            
            if img_ratio > canvas_ratio:
                # 图像更宽，按宽度缩放
                self.zoom_level = canvas_width / self.original_image.width
            else:
                # 图像更高，按高度缩放
                self.zoom_level = canvas_height / self.original_image.height
        
        # 应用缩放
        scaled_width = int(self.original_image.width * self.zoom_level)
        scaled_height = int(self.original_image.height * self.zoom_level)
        
        # 调整图像大小
        scaled_image = self.original_image.resize((scaled_width, scaled_height), Image.Resampling.LANCZOS)
        
        self.current_image = ImageTk.PhotoImage(scaled_image)
        
        # 清空画布并绘制图像
        self.canvas.delete("all")
        
        # 计算绘制位置（考虑移动偏移）
        x = self.pan_offset[0]
        y = self.pan_offset[1]
        
        # 初始显示时，居中显示图像
        if self.pan_offset == (0, 0):
            x = (canvas_width - scaled_width) // 2
            y = (canvas_height - scaled_height) // 2
        
        self.canvas.create_image(x, y, anchor=tk.NW, image=self.current_image)
        
        # 重新绘制线段
        self.redraw_lines()
    
    def redraw_lines(self):
        """重新绘制线段，考虑缩放和移动"""
        if self.lines_data and hasattr(self, 'line_ids'):
            # 清空现有的线段
            for line_id in self.line_ids:
                self.canvas.delete(line_id)
            # 重新绘制所有线段
            self.line_ids = []
            for line_info in self.lines_data:
                # 使用原始影像坐标，确保线段位置固定
                if 'original_coords' in line_info:
                    x1, y1, x2, y2 = line_info['original_coords']
                else:
                    x1, y1, x2, y2 = line_info['coords']
                
                # 应用缩放和平移，将原始坐标转换为画布坐标
                canvas_x1 = int(x1 * self.zoom_level) + self.pan_offset[0]
                canvas_y1 = int(y1 * self.zoom_level) + self.pan_offset[1]
                canvas_x2 = int(x2 * self.zoom_level) + self.pan_offset[0]
                canvas_y2 = int(y2 * self.zoom_level) + self.pan_offset[1]
                
                line_id = self.canvas.create_line(canvas_x1, canvas_y1, canvas_x2, canvas_y2, 
                                               fill=line_info['color'], 
                                               width=line_info['width'])
                self.line_ids.append(line_id)
    
    def zoom_in(self):
        """放大功能"""
        if self.current_image:
            self.zoom_level *= 1.2
            self.redraw_image()
    
    def zoom_out(self):
        """缩小功能"""
        if self.current_image and self.zoom_level > 0.1:
            self.zoom_level /= 1.2
            self.redraw_image()
    
    def reset_view(self):
        """复位功能"""
        if self.current_image:
            self.zoom_level = 1.0
            self.pan_offset = (0, 0)
            self.redraw_image()
    
    def toggle_pan(self):
        """切换移动模式"""
        self.is_panning = not self.is_panning
        if self.is_panning:
            self.pan_btn.config(relief=tk.SUNKEN)
            # 确保查询模式关闭
            self.is_querying = False
            self.query_btn.config(relief=tk.RAISED)
        else:
            self.pan_btn.config(relief=tk.RAISED)
    
    def toggle_query(self):
        """切换查询模式"""
        self.is_querying = not self.is_querying
        if self.is_querying:
            self.query_btn.config(relief=tk.SUNKEN)
            # 确保移动模式关闭
            self.is_panning = False
            self.pan_btn.config(relief=tk.RAISED)
        else:
            self.query_btn.config(relief=tk.RAISED)
    
    def toggle_profile(self):
        """切换剖面面板显示/隐藏"""
        # 检查面板是否可见
        is_mapped = self.profile_frame.winfo_ismapped()
        print(f"面板当前状态: {'可见' if is_mapped else '隐藏'}")
        
        if is_mapped:
            # 如果可见，隐藏它
            self.profile_frame.pack_forget()
            print("面板已隐藏")
        else:
            # 如果隐藏，显示它
            self.profile_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=5)
            print("面板已显示")
            # 如果有选中的线段，绘制剖面
            selection = self.line_tree.selection()
            if selection:
                # 获取选中项的ID
                item_id = selection[0]
                # 获取选中项的索引
                index = int(item_id) - 1
                self.draw_profile(index)
            else:
                print("没有选中的线段")
    
    def on_mouse_down(self, event):
        """鼠标按下事件"""
        if self.is_panning:
            self.last_pan_position = (event.x, event.y)
        elif self.is_querying:
            # 处理查询功能
            self.handle_query(event)
    
    def handle_query(self, event):
        """处理查询功能"""
        if not self.current_image:
            return
        
        # 获取点击位置的地理坐标
        geo_x, geo_y = self.pixel_to_geo(event.x, event.y)
        
        # 尝试读取高程数据
        elevation = None
        if hasattr(self, 'dem_dataset') and self.dem_dataset:
            try:
                band = self.dem_dataset.GetRasterBand(1)
                geotransform = self.dem_dataset.GetGeoTransform()
                
                # 转换为DEM像素坐标
                dem_x = int((geo_x - geotransform[0]) / geotransform[1])
                dem_y = int((geo_y - geotransform[3]) / geotransform[5])
                
                # 确保坐标在有效范围内
                dem_width = self.dem_dataset.RasterXSize
                dem_height = self.dem_dataset.RasterYSize
                dem_x = max(0, min(dem_x, dem_width - 1))
                dem_y = max(0, min(dem_y, dem_height - 1))
                
                # 读取高程值
                elevation_data = band.ReadAsArray(dem_x, dem_y, 1, 1)
                if elevation_data is not None:
                    elevation = elevation_data[0, 0]
            except Exception as e:
                print(f"读取高程数据失败: {e}")
        
        # 显示查询结果
        if elevation is not None:
            messagebox.showinfo("查询结果", f"坐标: X={geo_x:.6f}, Y={geo_y:.6f}\n高程: {elevation:.2f} 米")
        else:
            messagebox.showinfo("查询结果", f"坐标: X={geo_x:.6f}, Y={geo_y:.6f}\n高程: 无法读取")
    
    def on_mouse_up(self, event):
        """鼠标释放事件"""
        if self.is_panning:
            self.last_pan_position = (0, 0)
    
    def on_mouse_drag(self, event):
        """鼠标拖动事件"""
        if self.is_panning and self.last_pan_position != (0, 0):
            # 计算移动偏移
            dx = event.x - self.last_pan_position[0]
            dy = event.y - self.last_pan_position[1]
            
            # 更新移动偏移
            self.pan_offset = (self.pan_offset[0] + dx, self.pan_offset[1] + dy)
            
            # 更新最后位置
            self.last_pan_position = (event.x, event.y)
            
            # 重绘图像
            self.redraw_image()
    
    def on_tree_select(self, event):
        """表格选择事件处理"""
        selection = event.widget.selection()
        if selection:
            # 获取选中项的ID
            item_id = selection[0]
            # 获取选中项的索引
            index = int(item_id) - 1
            # 重置所有线段的样式
            for i, line_info in enumerate(self.lines_data):
                # 恢复原始颜色和宽度
                line_info['color'] = "#FFFF00"  # 亮黄色
                line_info['width'] = 2
            # 高亮选中的线段
            if index < len(self.lines_data):
                # 更新选中线段的颜色和宽度
                line_info = self.lines_data[index]
                line_info['color'] = "#00FFFF"  # 亮蓝色
                line_info['width'] = 4
                # 保存当前选中的线段索引
                self.current_line_index = index
                # 显示剖面面板
                self.profile_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=5)
                # 绘制DEM剖面
                self.draw_profile(index)
                # 将图像以这条线居中显示
                self.center_on_line(index)
    
    def draw_profile(self, line_index):
        """绘制DEM剖面"""
        import math
        if not hasattr(self, 'dem_dataset') or not self.dem_dataset:
            # 尝试打开DEM数据集
            if hasattr(self, 'current_file_path'):
                try:
                    self.dem_dataset = gdal.Open(self.current_file_path)
                except Exception as e:
                    print(f"打开DEM数据集失败: {e}")
                    return
            else:
                return
        
        # 获取选中的线段信息
        line_info = self.lines_data[line_index]
        
        # 使用原始影像坐标，确保所有点都在DEM范围内
        if 'original_coords' in line_info:
            x1, y1, x2, y2 = line_info['original_coords']
        else:
            x1, y1, x2, y2 = line_info['coords']
        
        # 计算地理坐标（使用DEM的地理变换）
        geotransform = self.dem_dataset.GetGeoTransform()
        
        # 计算第一个点的地理坐标
        geo_x1 = geotransform[0] + x1 * geotransform[1] + y1 * geotransform[2]
        geo_y1 = geotransform[3] + x1 * geotransform[4] + y1 * geotransform[5]
        
        # 计算第二个点的地理坐标
        geo_x2 = geotransform[0] + x2 * geotransform[1] + y2 * geotransform[2]
        geo_y2 = geotransform[3] + x2 * geotransform[4] + y2 * geotransform[5]
        
        # 确保总是从西到东绘制剖面（经度较小的为西端）
        if geo_x1 < geo_x2:
            # 点1是西端（经度较小），点2是东端
            start_x, start_y = x1, y1
            end_x, end_y = x2, y2
            geo_start = geo_x1
            geo_north_start = geo_y1
            geo_end = geo_x2
            geo_north_end = geo_y2
        else:
            # 点2是西端（经度较小），点1是东端
            start_x, start_y = x2, y2
            end_x, end_y = x1, y1
            geo_start = geo_x2
            geo_north_start = geo_y2
            geo_end = geo_x1
            geo_north_end = geo_y1
        
        # 计算线段上的点（从起点到终点）
        # 根据线段跨越的像元长度计算采样点数量
        # 计算线段长度（以像元为单位）
        line_length_pixels = math.sqrt((end_x - start_x) ** 2 + (end_y - start_y) ** 2)
        
        # 设置采样间隔（每3个像元一个点）
        sampling_interval = 1
        
        # 计算采样点数量
        # 确保至少有2个点（起点和终点）
        num_points = max(2, int(line_length_pixels / sampling_interval) + 1)
        
        # 限制最大采样点数量，避免过多计算
        max_points = 500
        num_points = min(num_points, max_points)
        
        points = []
        for i in range(num_points):
            t = i / (num_points - 1)
            x = start_x + t * (end_x - start_x)
            y = start_y + t * (end_y - start_y)
            points.append((x, y))
        
        # 读取DEM高程数据
        band = self.dem_dataset.GetRasterBand(1)
        geotransform = self.dem_dataset.GetGeoTransform()
        
        profile_data = []
        total_distance = 0  # 投影距离（平面距离）
        total_profile_distance = 0  # 剖面距离（考虑地形起伏）
        prev_point = None
        prev_elevation = None
        
        for i, (x, y) in enumerate(points):
            # 转换为地理坐标（使用原始影像坐标）
            # 直接使用原始坐标计算地理坐标，不需要考虑缩放和平移
            geo_x = geotransform[0] + x * geotransform[1] + y * geotransform[2]
            geo_y = geotransform[3] + x * geotransform[4] + y * geotransform[5]
            
            # 转换为DEM像素坐标
            dem_x = int((geo_x - geotransform[0]) / geotransform[1])
            dem_y = int((geo_y - geotransform[3]) / geotransform[5])
            
            # 确保坐标在有效范围内
            dem_width = self.dem_dataset.RasterXSize
            dem_height = self.dem_dataset.RasterYSize
            dem_x = max(0, min(dem_x, dem_width - 1))
            dem_y = max(0, min(dem_y, dem_height - 1))
            
            # 读取高程值
            try:
                elevation_data = band.ReadAsArray(dem_x, dem_y, 1, 1)
                if elevation_data is not None:
                    elevation = elevation_data[0, 0]
                    
                    # 计算距离
                    if prev_point and prev_elevation is not None:
                        # 计算投影距离（平面距离）
                        planar_distance = math.sqrt((geo_x - prev_point[0]) ** 2 + (geo_y - prev_point[1]) ** 2)
                        total_distance += planar_distance
                        
                        # 计算剖面距离（考虑地形起伏）
                        elevation_diff = elevation - prev_elevation
                        profile_distance = math.sqrt(planar_distance ** 2 + elevation_diff ** 2)
                        total_profile_distance += profile_distance
                    
                    profile_data.append((total_distance, total_profile_distance, elevation))
                    prev_point = (geo_x, geo_y)  # 保存地理坐标用于计算距离
                    prev_elevation = elevation  # 保存高程用于计算距离
                else:
                    print(f"读取高程数据失败: 数据为None")
                    profile_data.append((total_distance, total_profile_distance, 0))
            except Exception as e:
                print(f"读取高程数据失败: {e}")
                profile_data.append((total_distance, total_profile_distance, 0))
        
        # 绘制剖面
        self.profile_canvas.delete("all")
        
        if profile_data:
            # 计算画布尺寸
            canvas_width = self.profile_canvas.winfo_width()
            canvas_height = self.profile_canvas.winfo_height()
            
            if canvas_width <= 10 or canvas_height <= 10:
                # 画布尺寸无效，使用默认值
                canvas_width = 800
                canvas_height = 150
            
            # 计算数据范围
            distances = [d for d, pd, e in profile_data]
            elevations = [e for d, pd, e in profile_data]
            
            if not distances or not elevations:
                return
            
            max_distance = max(distances)
            min_elevation = min(elevations)
            max_elevation = max(elevations)
            elevation_range = max_elevation - min_elevation
            
            if elevation_range == 0:
                elevation_range = 1
            
            # 计算线段方向角（从正北开始，顺时针计算）
            # 计算地理坐标的差值（从起点到终点）
            delta_x = geo_end - geo_start
            delta_y = geo_north_end - geo_north_start
            
            # 计算方向角（弧度）
            angle_rad = math.atan2(delta_x, delta_y)  # 注意顺序，x,y
            
            # 转换为角度（0-360度）
            angle_deg = math.degrees(angle_rad)
            if angle_deg < 0:
                angle_deg += 360
            
            # 保存剖面数据，用于后续的距离检查
            self.current_profile_data = profile_data
            self.current_profile_range = (max_distance, min_elevation, max_elevation, elevation_range)
            
            # 更新线段的剖面长度
            if profile_data:
                # 获取最后一个点的剖面长度
                _, profile_length, _ = profile_data[-1]
                # 更新线段信息中的剖面长度
                if line_index < len(self.lines_data):
                    self.lines_data[line_index]['profile_length'] = profile_length
                    # 计算线粗糙度Rl = 剖面长/投影长 - 1
                    planar_length = self.lines_data[line_index]['length']
                    ratio = GeoUtils.calculate_rl(profile_length, planar_length)
                    # 获取线段方向
                    direction = self.lines_data[line_index]['direction']
                    # 更新表格中的数据
                    line_id = self.lines_data[line_index]['id']
                    # 找到表格中对应的项
                    if self.line_tree.exists(line_id):
                        self.line_tree.item(line_id, values=(f'L{line_id}', f'{planar_length:.2f}', f'{profile_length:.2f}', f'{ratio:.4f}', f'{direction:.1f}°'))
            
            # 绘制坐标轴
            margin_left = 60
            margin_right = 30
            margin_top = 20
            margin_bottom = 40
            plot_width = canvas_width - margin_left - margin_right
            plot_height = canvas_height - margin_top - margin_bottom
            
            # X轴 (距离)
            self.profile_canvas.create_line(margin_left, canvas_height - margin_bottom, canvas_width - margin_right, canvas_height - margin_bottom, width=2)
            self.profile_canvas.create_text((margin_left + canvas_width - margin_right) // 2, canvas_height - 5, text="距离", anchor=tk.CENTER, font=("SimHei", 9))
            
            # 绘制角度注记
            angle_text = f"→{angle_deg:.0f}°"
            self.profile_canvas.create_text((margin_left + canvas_width - margin_right) // 2, margin_top - 10, text=angle_text, anchor=tk.CENTER, font=("SimHei", 8, "bold"))
            
            # Y轴 (高程)
            self.profile_canvas.create_line(margin_left, margin_top, margin_left, canvas_height - margin_bottom, width=2)
            self.profile_canvas.create_text(15, (margin_top + canvas_height - margin_bottom) // 2, text="高程", anchor=tk.CENTER, angle=90, font=("SimHei", 9))
            
            # X轴刻度和标注
            num_x_ticks = 5
            x_tick_interval = max_distance / num_x_ticks
            for i in range(num_x_ticks + 1):
                x = margin_left + (i / num_x_ticks) * plot_width
                distance_value = i * x_tick_interval
                # 绘制刻度线
                self.profile_canvas.create_line(x, canvas_height - margin_bottom, x, canvas_height - margin_bottom + 5, width=1)
                # 绘制刻度值
                self.profile_canvas.create_text(x, canvas_height - margin_bottom + 15, text=f"{distance_value:.0f}", anchor=tk.CENTER, font=("SimHei", 8))
            
            # Y轴刻度和标注
            num_y_ticks = 5
            y_tick_interval = elevation_range / num_y_ticks
            for i in range(num_y_ticks + 1):
                y = canvas_height - margin_bottom - (i / num_y_ticks) * plot_height
                elevation_value = min_elevation + i * y_tick_interval
                # 绘制刻度线
                self.profile_canvas.create_line(margin_left - 5, y, margin_left, y, width=1)
                # 绘制刻度值
                self.profile_canvas.create_text(margin_left - 10, y, text=f"{elevation_value:.0f}", anchor=tk.E, font=("SimHei", 8))
            
            # 绘制网格线（可选）
            # 水平网格线
            for i in range(1, num_y_ticks):
                y = canvas_height - margin_bottom - (i / num_y_ticks) * plot_height
                self.profile_canvas.create_line(margin_left, y, canvas_width - margin_right, y, fill='#e0e0e0', dash=(2, 2))
            
            # 垂直网格线
            for i in range(1, num_x_ticks):
                x = margin_left + (i / num_x_ticks) * plot_width
                self.profile_canvas.create_line(x, margin_top, x, canvas_height - margin_bottom, fill='#e0e0e0', dash=(2, 2))
            
            # 绘制剖面线
            prev_x = None
            prev_y = None
            
            for distance, profile_distance, elevation in profile_data:
                x = margin_left + (distance / max_distance) * plot_width
                y = canvas_height - margin_bottom - ((elevation - min_elevation) / elevation_range) * plot_height
                
                if prev_x is not None:
                    self.profile_canvas.create_line(prev_x, prev_y, x, y, fill='blue', width=2)
                
                prev_x, prev_y = x, y
            
            # 更新标题
            self.profile_title.config(text=f"DEM剖面 - L{line_info['id']}")
            
            # 更新采样点个数
            self.profile_info_sampling_points.config(text=f"采样点个数: {len(points)}")
        else:
            self.profile_title.config(text="DEM剖面 - 无法读取高程数据")
            self.profile_info_sampling_points.config(text="采样点个数: 0")
    
    def center_on_line(self, line_index):
        """将图像以选中的线段居中显示并放大到全图"""
        if not self.current_image or line_index >= len(self.lines_data):
            return
        
        # 获取选中线段的信息
        line_info = self.lines_data[line_index]
        
        # 使用原始影像坐标
        if 'original_coords' in line_info:
            x1, y1, x2, y2 = line_info['original_coords']
        else:
            x1, y1, x2, y2 = line_info['coords']
        
        # 计算线段的中心点（在原始影像坐标系中）
        center_x = (x1 + x2) / 2
        center_y = (y1 + y2) / 2
        
        # 计算线段的包围盒
        min_x = min(x1, x2)
        max_x = max(x1, x2)
        min_y = min(y1, y2)
        max_y = max(y1, y2)
        
        # 计算线段的宽度和高度
        line_width = max_x - min_x
        line_height = max_y - min_y
        
        # 获取画布尺寸
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()
        
        if canvas_width <= 1 or canvas_height <= 1:
            return
        
        # 计算合适的缩放比例，使线段充满画布（留一些边距）
        # 留20%的边距
        margin_factor = 1.2
        
        # 计算水平和垂直方向的缩放比例
        scale_x = canvas_width / (line_width * margin_factor)
        scale_y = canvas_height / (line_height * margin_factor)
        
        # 选择较小的缩放比例，确保线段完全在画布中
        new_zoom_level = min(scale_x, scale_y)
        
        # 限制缩放比例，避免过大或过小
        max_zoom = 10.0  # 最大缩放比例
        min_zoom = 0.1   # 最小缩放比例
        new_zoom_level = max(min_zoom, min(max_zoom, new_zoom_level))
        
        # 更新缩放比例
        self.zoom_level = new_zoom_level
        
        # 计算平移偏移，使线段的中心点位于画布的中心
        # 画布中心点
        canvas_center_x = canvas_width / 2
        canvas_center_y = canvas_height / 2
        
        # 计算平移偏移
        # 线段中心点在画布上的位置应该是画布中心
        # canvas_x = center_x * zoom_level + pan_offset_x
        # canvas_y = center_y * zoom_level + pan_offset_y
        # 我们希望 canvas_x = canvas_center_x, canvas_y = canvas_center_y
        # 所以 pan_offset_x = canvas_center_x - center_x * zoom_level
        #      pan_offset_y = canvas_center_y - center_y * zoom_level
        
        self.pan_offset = (
            int(canvas_center_x - center_x * self.zoom_level),
            int(canvas_center_y - center_y * self.zoom_level)
        )
        
        # 重绘图像和线段
        self.redraw_image()
    
    def on_profile_click(self, event):
        """处理剖面画布上的鼠标点击事件"""
        if self.current_line_index is None or self.current_line_index >= len(self.lines_data):
            return
        
        # 获取画布尺寸和边距
        canvas_width = self.profile_canvas.winfo_width()
        canvas_height = self.profile_canvas.winfo_height()
        
        if canvas_width <= 10 or canvas_height <= 10:
            return
        
        margin_left = 60
        margin_right = 30
        margin_top = 20
        margin_bottom = 40
        plot_width = canvas_width - margin_left - margin_right
        plot_height = canvas_height - margin_top - margin_bottom
        
        # 检查点击是否在绘图区域内
        if event.x < margin_left or event.x > canvas_width - margin_right:
            return
        if event.y < margin_top or event.y > canvas_height - margin_bottom:
            return
        
        # 检查是否有保存的剖面数据
        if not hasattr(self, 'current_profile_data') or not self.current_profile_data:
            return
        
        # 获取剖面数据范围
        max_distance, min_elevation, max_elevation, elevation_range = self.current_profile_range
        
        # 找到剖面线上距离鼠标最近的点
        min_distance_to_line = float('inf')
        closest_x = event.x
        
        for i, (distance, profile_distance, elevation) in enumerate(self.current_profile_data):
            # 计算该点在画布上的位置
            point_x = margin_left + (distance / max_distance) * plot_width
            point_y = canvas_height - margin_bottom - ((elevation - min_elevation) / elevation_range) * plot_height
            
            # 计算鼠标位置到该点的距离
            dist = ((event.x - point_x) ** 2 + (event.y - point_y) ** 2) ** 0.5
            
            if dist < min_distance_to_line:
                min_distance_to_line = dist
                closest_x = point_x
        
        # 标记开始拖动
        self.is_dragging_profile = True
        self.drag_start_x = closest_x
        
        # 更新点的位置（吸附到剖面线上）
        self.update_profile_point(closest_x)
    
    def update_profile_point(self, x):
        """更新剖面上点的位置"""
        if self.current_line_index is None or self.current_line_index >= len(self.lines_data):
            return
        
        # 获取画布尺寸和边距
        canvas_width = self.profile_canvas.winfo_width()
        canvas_height = self.profile_canvas.winfo_height()
        
        if canvas_width <= 10 or canvas_height <= 10:
            return
        
        margin_left = 60
        margin_right = 30
        margin_top = 20
        margin_bottom = 40
        plot_width = canvas_width - margin_left - margin_right
        plot_height = canvas_height - margin_top - margin_bottom
        
        # 限制X坐标在绘图区域内
        x = max(margin_left, min(x, canvas_width - margin_right))
        
        # 获取选中线段的信息
        line_info = self.lines_data[self.current_line_index]
        
        # 使用原始影像坐标
        if 'original_coords' in line_info:
            x1, y1, x2, y2 = line_info['original_coords']
        else:
            x1, y1, x2, y2 = line_info['coords']
        
        # 确保与draw_profile方法使用相同的起点和终点顺序（从西到东）
        if hasattr(self, 'dem_dataset') and self.dem_dataset:
            geotransform = self.dem_dataset.GetGeoTransform()
            # 计算地理坐标
            geo_x1 = geotransform[0] + x1 * geotransform[1] + y1 * geotransform[2]
            geo_x2 = geotransform[0] + x2 * geotransform[1] + y2 * geotransform[2]
            
            # 确保从西到东（X坐标较小的为起点）
            if geo_x1 > geo_x2:
                # 调换起点和终点
                x1, y1, x2, y2 = x2, y2, x1, y1
        
        # 计算点击位置对应的距离比例
        distance_ratio = (x - margin_left) / plot_width
        distance_ratio = max(0, min(1, distance_ratio))  # 确保在0-1范围内
        
        # 计算对应的原始影像坐标
        point_x = x1 + distance_ratio * (x2 - x1)
        point_y = y1 + distance_ratio * (y2 - y1)
        
        # 应用缩放和平移，将原始坐标转换为画布坐标
        canvas_point_x = int(point_x * self.zoom_level) + self.pan_offset[0]
        canvas_point_y = int(point_y * self.zoom_level) + self.pan_offset[1]
        
        # 删除之前的点标记
        if self.point_marker:
            self.canvas.delete(self.point_marker)
        
        # 在DEM影像上显示这个点（红色圆点）
        marker_size = 5
        self.point_marker = self.canvas.create_oval(
            canvas_point_x - marker_size, canvas_point_y - marker_size,
            canvas_point_x + marker_size, canvas_point_y + marker_size,
            fill='red', outline='red', width=2
        )
        
        # 在剖面画布上显示一个标记和浅色竖线
        self.profile_canvas.delete("point_marker")
        self.profile_canvas.delete("profile_line")
        
        # 绘制浅色竖线（从顶部到底部）
        self.profile_canvas.create_line(
            x, margin_top,
            x, canvas_height - margin_bottom,
            fill='#CCCCCC', width=1, dash=(4, 2), tags="profile_line"
        )
        
        # 绘制红色圆点标记（在剖面线上）
        # 计算该点在剖面线上的Y坐标
        if hasattr(self, 'current_profile_data') and self.current_profile_data:
            # 找到最近的剖面数据点
            max_distance = self.current_profile_range[0]
            min_elevation = self.current_profile_range[1]
            max_elevation = self.current_profile_range[2]
            elevation_range = self.current_profile_range[3]
            
            # 计算当前距离对应的高程
            current_distance = distance_ratio * max_distance
            
            # 在剖面数据中找到最近的点
            closest_elevation = None
            min_dist = float('inf')
            for dist, profile_dist, elev in self.current_profile_data:
                if abs(dist - current_distance) < min_dist:
                    min_dist = abs(dist - current_distance)
                    closest_elevation = elev
            
            if closest_elevation is not None and elevation_range > 0:
                point_y_on_profile = canvas_height - margin_bottom - ((closest_elevation - min_elevation) / elevation_range) * plot_height
            else:
                point_y_on_profile = (margin_top + canvas_height - margin_bottom) / 2
        else:
            point_y_on_profile = (margin_top + canvas_height - margin_bottom) / 2
        
        self.profile_canvas.create_oval(
            x - 4, point_y_on_profile - 4,
            x + 4, point_y_on_profile + 4,
            fill='red', outline='red', width=2, tags="point_marker"
        )
        
        # 计算该点的地理坐标和高程
        geo_x, geo_y = self.pixel_to_geo(canvas_point_x, canvas_point_y)
        
        # 读取高程值
        elevation = None
        if hasattr(self, 'dem_dataset') and self.dem_dataset:
            try:
                band = self.dem_dataset.GetRasterBand(1)
                geotransform = self.dem_dataset.GetGeoTransform()
                
                # 转换为DEM像素坐标
                dem_x = int((geo_x - geotransform[0]) / geotransform[1])
                dem_y = int((geo_y - geotransform[3]) / geotransform[5])
                
                # 确保坐标在有效范围内
                dem_width = self.dem_dataset.RasterXSize
                dem_height = self.dem_dataset.RasterYSize
                dem_x = max(0, min(dem_x, dem_width - 1))
                dem_y = max(0, min(dem_y, dem_height - 1))
                
                # 读取高程值
                elevation_data = band.ReadAsArray(dem_x, dem_y, 1, 1)
                if elevation_data is not None:
                    elevation = elevation_data[0, 0]
            except Exception as e:
                print(f"读取高程数据失败: {e}")
        
        # 在状态栏显示信息
        if elevation is not None:
            self.status_bar.config(text=f"剖面点 - 坐标: X={geo_x:.2f}, Y={geo_y:.2f}, 高程: {elevation:.2f}m")
        else:
            self.status_bar.config(text=f"剖面点 - 坐标: X={geo_x:.2f}, Y={geo_y:.2f}")
        
        # 更新右侧信息面板
        self.update_profile_info(geo_x, geo_y, current_distance, elevation)
    
    def update_profile_info(self, geo_x, geo_y, proj_length, elevation):
        """更新剖面信息面板"""
        # 更新X和Y坐标
        self.profile_info_x.config(text=f"X: {geo_x:.2f}")
        self.profile_info_y.config(text=f"Y: {geo_y:.2f}")
        
        # 更新投影长度
        self.profile_info_proj_length.config(text=f"投影长度: {proj_length:.2f} m")
        
        # 计算剖面长度（如果有点的高程信息）
        if hasattr(self, 'current_profile_data') and self.current_profile_data and elevation is not None:
            # 找到当前点对应的剖面数据索引
            max_distance = self.current_profile_range[0]
            current_ratio = proj_length / max_distance if max_distance > 0 else 0
            index = int(current_ratio * (len(self.current_profile_data) - 1))
            index = max(0, min(index, len(self.current_profile_data) - 1))
            
            # 直接从current_profile_data中获取剖面长度
            _, profile_length, _ = self.current_profile_data[index]
            
            self.profile_info_profile_length.config(text=f"剖面长度: {profile_length:.2f} m")
            
            # 计算RI (剖面长度-投影长度)/投影长度
            ri = GeoUtils.calculate_ri(profile_length, proj_length)
            self.profile_info_ratio.config(text=f"RI: {ri:.4f}")
        else:
            self.profile_info_profile_length.config(text="剖面长度: N/A")
            self.profile_info_ratio.config(text="RI: N/A")
    
    def on_profile_drag(self, event):
        """处理剖面画布上的鼠标拖动事件"""
        if not self.is_dragging_profile:
            return
        
        # 获取画布尺寸和边距
        canvas_width = self.profile_canvas.winfo_width()
        canvas_height = self.profile_canvas.winfo_height()
        
        if canvas_width <= 10 or canvas_height <= 10:
            return
        
        margin_left = 60
        margin_right = 30
        margin_top = 20
        margin_bottom = 40
        plot_width = canvas_width - margin_left - margin_right
        plot_height = canvas_height - margin_top - margin_bottom
        
        # 限制X坐标在绘图区域内
        x = max(margin_left, min(event.x, canvas_width - margin_right))
        
        # 检查是否有保存的剖面数据
        if not hasattr(self, 'current_profile_data') or not self.current_profile_data:
            return
        
        # 获取剖面数据范围
        max_distance, min_elevation, max_elevation, elevation_range = self.current_profile_range
        
        # 找到剖面线上距离鼠标X坐标最近的点
        min_x_distance = float('inf')
        closest_x = x
        
        for i, (distance, profile_distance, elevation) in enumerate(self.current_profile_data):
            # 计算该点在画布上的X位置
            point_x = margin_left + (distance / max_distance) * plot_width
            
            # 计算鼠标X坐标到该点的X距离
            x_dist = abs(x - point_x)
            
            if x_dist < min_x_distance:
                min_x_distance = x_dist
                closest_x = point_x
        
        # 更新点的位置（沿着剖面线移动）
        self.update_profile_point(closest_x)
    
    def on_profile_release(self, event):
        """处理剖面画布上的鼠标释放事件"""
        # 结束拖动
        self.is_dragging_profile = False
        self.drag_start_x = None
    
    def on_configure(self, event):
        """窗口大小变化事件处理"""
        # 重新绘制当前选中的剖面
        selection = self.line_tree.selection()
        if selection:
            # 获取选中项的ID
            item_id = selection[0]
            # 获取选中项的索引
            index = int(item_id) - 1
            self.draw_profile(index)
    
    def on_mouse_move(self, event):
        """鼠标移动事件处理，显示坐标"""
        if self.current_image:
            # 转换为地理坐标
            geo_x, geo_y = self.pixel_to_geo(event.x, event.y)
            # 在状态栏显示坐标
            self.status_bar.config(text=f"坐标: X={geo_x:.6f}, Y={geo_y:.6f}")
        else:
            # 没有图像时显示鼠标在画布上的位置
            self.status_bar.config(text=f"坐标: X={event.x}, Y={event.y}")
    
    def close_file(self):
        if self.current_image:
            self.canvas.delete("all")
            self.current_image = None
            self.lines_data = []
            # 清空表格
            for item in self.line_tree.get_children():
                self.line_tree.delete(item)
            self.original_image_width = 0
            self.original_image_height = 0
            self.geotransform = None
            self.projection = None
            self.root.title("GeoInterpretation - 影像查看器")
            self.status_bar.config(text="坐标: X=0, Y=0")
    
    def calculate_line_direction(self, geo_start, geo_end):
        """计算线段方向，以西侧点为起点，返回0-180°范围的方向角
        
        Args:
            geo_start: 起点地理坐标 (x, y)
            geo_end: 终点地理坐标 (x, y)
            
        Returns:
            float: 方向角（0-180°）
        """
        # 确定西侧点作为起点
        if geo_start[0] < geo_end[0]:
            # 起点更西
            west_point = geo_start
            east_point = geo_end
        else:
            # 终点更西
            west_point = geo_end
            east_point = geo_start
        
        # 计算地理坐标的差值（从西侧点到东侧点）
        delta_x = east_point[0] - west_point[0]
        delta_y = east_point[1] - west_point[1]
        
        # 计算方向角（弧度）
        angle_rad = math.atan2(delta_x, delta_y)  # 注意顺序，x,y
        
        # 转换为角度（0-360度）
        angle_deg = math.degrees(angle_rad)
        if angle_deg < 0:
            angle_deg += 360
        
        # 转换为0-180°范围（因为线段是无向的）
        if angle_deg > 180:
            angle_deg = 360 - angle_deg
        
        return angle_deg
    
    def clear_all_lines(self):
        """清除所有线段和表格内容"""
        # 清空线段数据
        self.lines_data = []
        
        # 清空画布上的线段
        if hasattr(self, 'line_ids'):
            for line_id in self.line_ids:
                self.canvas.delete(line_id)
            self.line_ids = []
        
        # 清空表格内容
        for item in self.line_tree.get_children():
            self.line_tree.delete(item)
        
        # 清空玫瑰花图画布
        self.rose_canvas.delete("all")
        
        # 隐藏剖面面板
        if self.profile_frame.winfo_ismapped():
            self.profile_frame.pack_forget()
        
        # 清空剖面画布
        self.profile_canvas.delete("all")
        
        # 重绘图像
        self.redraw_image()
    
    def sort_tree(self, column):
        """表格排序功能"""
        # 切换排序顺序
        if self.sort_column == column:
            # 如果点击同一列，切换排序顺序
            self.sort_order = 'desc' if self.sort_order == 'asc' else 'asc'
        else:
            # 如果点击不同列，默认升序
            self.sort_column = column
            self.sort_order = 'asc'
        
        # 获取所有项并转换为列表
        items = list(self.line_tree.get_children(''))
        
        # 定义排序键函数
        def get_item_value(item):
            # 获取item的值
            values = self.line_tree.item(item, 'values')
            # 确定列索引
            if column == 'id':
                col_index = 0
            elif column == 'planar_length':
                col_index = 1
            elif column == 'profile_length':
                col_index = 2
            elif column == 'ratio':
                col_index = 3
            elif column == 'direction':
                col_index = 4
            else:
                col_index = 0
            
            value = values[col_index]
            # 尝试转换为数字进行排序
            try:
                # 移除单位和特殊字符
                if isinstance(value, str):
                    value = value.replace('m', '').replace('°', '').strip()
                return float(value)
            except (ValueError, TypeError):
                # 如果转换失败，按字符串排序
                return str(value)
        
        # 排序
        items.sort(key=get_item_value, reverse=(self.sort_order == 'desc'))
        
        # 重新排列表格
        for index, item in enumerate(items):
            self.line_tree.move(item, '', index)
    
    def pixel_to_geo(self, x, y):
        """将像素坐标转换为地理坐标"""
        if not self.geotransform:
            return (x, y)
        
        # 计算显示图像与原始图像的缩放比例
        if self.current_image and hasattr(self, 'original_image'):
            # 考虑移动偏移
            adjusted_x = (x - self.pan_offset[0]) / self.zoom_level
            adjusted_y = (y - self.pan_offset[1]) / self.zoom_level
            
            # 确保坐标在有效范围内
            adjusted_x = max(0, min(adjusted_x, self.original_image.width))
            adjusted_y = max(0, min(adjusted_y, self.original_image.height))
        else:
            adjusted_x, adjusted_y = x, y
        
        # 使用地理变换参数计算地理坐标
        # geotransform = (x_origin, pixel_width, 0, y_origin, 0, pixel_height)
        geo_x = self.geotransform[0] + adjusted_x * self.geotransform[1] + adjusted_y * self.geotransform[2]
        geo_y = self.geotransform[3] + adjusted_x * self.geotransform[4] + adjusted_y * self.geotransform[5]
        
        return (geo_x, geo_y)
    
    def calculate_distance(self, point1, point2):
        """计算两点之间的距离"""
        x1, y1 = point1
        x2, y2 = point2
        return math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)
    
    def draw_single_line(self, line_index, color="#FFFF00"):
        """绘制单条随机线段"""
        # 获取原始影像尺寸
        img_width = self.original_image.width
        img_height = self.original_image.height
        
        # 添加安全边界，确保线段不会接近影像边缘
        margin = 10  # 安全边界，避免线段接近影像边缘
        x1 = random.randint(margin, img_width - margin - 1)
        y1 = random.randint(margin, img_height - margin - 1)
        x2 = random.randint(margin, img_width - margin - 1)
        y2 = random.randint(margin, img_height - margin - 1)
        width = 3  # 固定宽度为3
        
        # 应用缩放和平移，将原始坐标转换为画布坐标
        canvas_x1 = int(x1 * self.zoom_level) + self.pan_offset[0]
        canvas_y1 = int(y1 * self.zoom_level) + self.pan_offset[1]
        canvas_x2 = int(x2 * self.zoom_level) + self.pan_offset[0]
        canvas_y2 = int(y2 * self.zoom_level) + self.pan_offset[1]
        
        # 绘制线段并保存ID
        line_id = self.canvas.create_line(canvas_x1, canvas_y1, canvas_x2, canvas_y2, fill=color, width=width)
        self.line_ids.append(line_id)
        
        # 转换为地理坐标
        geo_start = self.pixel_to_geo(canvas_x1, canvas_y1)
        geo_end = self.pixel_to_geo(canvas_x2, canvas_y2)
        
        # 计算投影长度
        length = self.calculate_distance(geo_start, geo_end)
        
        # 使用封装的方法计算线段方向（以西侧点为起点，0-180°）
        angle_deg = self.calculate_line_direction(geo_start, geo_end)
        
        # 保存线段信息
        line_info = {
            "id": line_index,
            "start": geo_start,
            "end": geo_end,
            "length": length,  # 平面长度
            "profile_length": 0,  # 剖面长度，初始化为0
            "direction": angle_deg,  # 线段方向（0-180°）
            "color": color,
            "width": width,
            "coords": (canvas_x1, canvas_y1, canvas_x2, canvas_y2),
            "original_coords": (x1, y1, x2, y2)  # 保存原始影像坐标
        }
        self.lines_data.append(line_info)
        
        # 在表格中添加线段信息
        self.line_tree.insert('', tk.END, iid=line_index, values=(f'L{line_index}', f'{length:.2f}', 'N/A', 'N/A', f'{angle_deg:.1f}°'))
        
        # 自动计算剖面长度
        if hasattr(self, 'dem_dataset') and self.dem_dataset:
            # 计算线段的索引（列表中的位置）
            line_index_in_list = len(self.lines_data) - 1
            # 绘制剖面，这会自动计算剖面长度并更新表格
            self.draw_profile(line_index_in_list)
    
    def draw_random_lines(self):
        if not self.current_image:
            messagebox.showwarning("警告", "请先打开一个影像文件")
            return
        
        # 获取原始影像尺寸
        if not hasattr(self, 'original_image'):
            messagebox.showwarning("警告", "影像未正确加载")
            return
        
        # 使用原始影像尺寸作为范围，确保线段在影像范围内
        img_width = self.original_image.width
        img_height = self.original_image.height
        
        if img_width <= 1 or img_height <= 1:
            messagebox.showwarning("警告", "影像尺寸无效")
            return
        
        # 绑定表格选择事件
        self.line_tree.bind('<<TreeviewSelect>>', self.on_tree_select)
        
        # 保存线段ID（如果不存在则创建）
        if not hasattr(self, 'line_ids'):
            self.line_ids = []
        
        # 绘制一条线段，使用当前线段数量+1作为新的线段ID
        new_line_id = len(self.lines_data) + 1
        self.draw_single_line(new_line_id, "#FFFF00")
    
    def draw_multiple_lines(self):
        """绘制多条随机线段"""
        if not self.current_image:
            messagebox.showwarning("警告", "请先打开一个影像文件")
            return
        
        # 获取原始影像尺寸
        if not hasattr(self, 'original_image'):
            messagebox.showwarning("警告", "影像未正确加载")
            return
        
        # 使用原始影像尺寸作为范围，确保线段在影像范围内
        img_width = self.original_image.width
        img_height = self.original_image.height
        
        if img_width <= 1 or img_height <= 1:
            messagebox.showwarning("警告", "影像尺寸无效")
            return
        
        # 弹出对话框让用户输入线段数量
        def get_line_count():
            count = entry.get()
            try:
                count = int(count)
                if count > 0:
                    return count
                else:
                    messagebox.showerror("错误", "请输入大于0的整数")
                    return None
            except ValueError:
                messagebox.showerror("错误", "请输入有效的整数")
                return None
        
        # 创建对话框
        dialog = tk.Toplevel(self.root)
        dialog.title("绘制多条线")
        dialog.geometry("300x120")
        dialog.transient(self.root)
        dialog.grab_set()
        
        # 标签
        label = tk.Label(dialog, text="请输入要绘制的线段数量:", font=("SimHei", 10))
        label.pack(pady=10)
        
        # 输入框
        entry = tk.Entry(dialog, width=10, font=("SimHei", 10))
        entry.pack(pady=5)
        entry.insert(0, "5")  # 默认值
        
        # 存储输入值
        line_count = [5]  # 默认值
        
        # 按钮
        button_frame = tk.Frame(dialog)
        button_frame.pack(pady=10)
        
        def on_ok():
            try:
                count = int(entry.get())
                if count > 0:
                    line_count[0] = count
                    dialog.destroy()
                else:
                    messagebox.showerror("错误", "请输入大于0的整数")
            except ValueError:
                messagebox.showerror("错误", "请输入有效的整数")
        
        ok_button = tk.Button(button_frame, text="确定", command=on_ok, font=("SimHei", 10))
        ok_button.pack(side=tk.LEFT, padx=10)
        
        cancel_button = tk.Button(button_frame, text="取消", command=dialog.destroy, font=("SimHei", 10))
        cancel_button.pack(side=tk.RIGHT, padx=10)
        
        # 等待对话框关闭
        self.root.wait_window(dialog)
        
        # 获取输入值
        count = line_count[0]
        if count <= 0:
            return
        
        # 绑定表格选择事件
        self.line_tree.bind('<<TreeviewSelect>>', self.on_tree_select)
        
        # 保存线段ID（如果不存在则创建）
        if not hasattr(self, 'line_ids'):
            self.line_ids = []
        
        # 绘制多条线段，全部使用亮黄色
        # 从当前线段数量+1开始编号
        start_id = len(self.lines_data) + 1
        for i in range(count):
            # 绘制单条线段，使用亮黄色
            self.draw_single_line(start_id + i, "#FFFF00")

    def draw_one_line(self):
        """绘制1条随机线段"""
        if not self.current_image:
            messagebox.showwarning("警告", "请先打开一个影像文件")
            return
        
        # 获取原始影像尺寸
        if not hasattr(self, 'original_image'):
            messagebox.showwarning("警告", "影像未正确加载")
            return
        
        # 使用原始影像尺寸作为范围，确保线段在影像范围内
        img_width = self.original_image.width
        img_height = self.original_image.height
        
        if img_width <= 1 or img_height <= 1:
            messagebox.showwarning("警告", "影像尺寸无效")
            return
        
        # 绑定表格选择事件
        self.line_tree.bind('<<TreeviewSelect>>', self.on_tree_select)
        
        # 保存线段ID（如果不存在则创建）
        if not hasattr(self, 'line_ids'):
            self.line_ids = []
        
        # 绘制1条线段，使用当前线段数量+1作为新的线段ID
        new_line_id = len(self.lines_data) + 1
        self.draw_single_line(new_line_id, "#FFFF00")

    def draw_ten_lines(self):
        """绘制10条随机线段"""
        if not self.current_image:
            messagebox.showwarning("警告", "请先打开一个影像文件")
            return
        
        # 获取原始影像尺寸
        if not hasattr(self, 'original_image'):
            messagebox.showwarning("警告", "影像未正确加载")
            return
        
        # 使用原始影像尺寸作为范围，确保线段在影像范围内
        img_width = self.original_image.width
        img_height = self.original_image.height
        
        if img_width <= 1 or img_height <= 1:
            messagebox.showwarning("警告", "影像尺寸无效")
            return
        
        # 绑定表格选择事件
        self.line_tree.bind('<<TreeviewSelect>>', self.on_tree_select)
        
        # 保存线段ID（如果不存在则创建）
        if not hasattr(self, 'line_ids'):
            self.line_ids = []
        
        # 绘制10条线段，全部使用亮黄色
        # 从当前线段数量+1开始编号
        start_id = len(self.lines_data) + 1
        for i in range(10):
            # 绘制单条线段，使用亮黄色
            self.draw_single_line(start_id + i, "#FFFF00")
    
    def draw_hundred_lines(self):
        """绘制100条随机线段"""
        if not self.current_image:
            messagebox.showwarning("警告", "请先打开一个影像文件")
            return
        
        # 获取原始影像尺寸
        if not hasattr(self, 'original_image'):
            messagebox.showwarning("警告", "影像未正确加载")
            return
        
        # 使用原始影像尺寸作为范围，确保线段在影像范围内
        img_width = self.original_image.width
        img_height = self.original_image.height
        
        if img_width <= 1 or img_height <= 1:
            messagebox.showwarning("警告", "影像尺寸无效")
            return
        
        # 绑定表格选择事件
        self.line_tree.bind('<<TreeviewSelect>>', self.on_tree_select)
        
        # 保存线段ID（如果不存在则创建）
        if not hasattr(self, 'line_ids'):
            self.line_ids = []
        
        # 绘制100条线段，全部使用亮黄色
        # 从当前线段数量+1开始编号
        start_id = len(self.lines_data) + 1
        for i in range(100):
            # 绘制单条线段，使用亮黄色
            self.draw_single_line(start_id + i, "#FFFF00")
    
    def show_rose_diagram(self):
        """显示玫瑰花图"""
        # 切换到玫瑰花图tab
        self.right_notebook.select(self.rose_frame)
        
        # 绘制玫瑰花图
        self.draw_rose_diagram()
    
    def draw_rose_diagram(self):
        """绘制玫瑰花图"""
        # 清空画布
        self.rose_canvas.delete("all")
        
        # 获取画布尺寸
        canvas_width = self.rose_canvas.winfo_width()
        canvas_height = self.rose_canvas.winfo_height()
        
        if canvas_width <= 1 or canvas_height <= 1:
            # 画布还没有准备好，稍后再绘制
            self.root.after(100, self.draw_rose_diagram)
            return
        
        # 计算中心点和半径（调整中心点更靠左，让数据居中显示，放大尺寸）
        center_x = canvas_width * 0.25  # 向左移动中心点，留出更多空间
        center_y = canvas_height / 2
        radius = min(canvas_width * 0.8, canvas_height) / 2 - 20  # 调整半径，使用画布宽度的80%，减少边距
        
        # 统计线段方向
        if not self.lines_data:
            # 绘制坐标轴
            self.rose_canvas.create_line(center_x, center_y, center_x + radius, center_y, fill="black", width=2)
            self.rose_canvas.create_line(center_x, center_y + radius, center_x, center_y - radius, fill="black", width=2)
            self.rose_canvas.create_text(center_x, center_y, text="没有线段数据", font=("SimHei", 12))
            return
        
        # 收集所有线段的RL值
        rl_values = []
        for line_info in self.lines_data:
            # 计算线粗糙度Rl = 剖面长/投影长 - 1
            planar_length = line_info['length']
            profile_length = line_info['profile_length']
            rl = GeoUtils.calculate_rl(profile_length, planar_length)
            rl_values.append(rl)
        
        # 找到最大RL值，用于归一化和刻度分级
        max_rl = max(rl_values) if rl_values else 1
        if max_rl == 0:
            max_rl = 1  # 避免除以0
        
        # 根据最大Rl值确定刻度分级
        tick_interval, max_tick = GeoUtils.calculate_tick_interval(max_rl)
        
        # 绘制坐标轴（只显示右边的部分）
        # X轴（从中心点到右侧）
        self.rose_canvas.create_line(center_x, center_y, center_x + radius, center_y, fill="black", width=2)
        # Y轴（从下到上）
        self.rose_canvas.create_line(center_x, center_y + radius, center_x, center_y - radius, fill="black", width=2)
        
        # 在Y轴上添加刻度（原点为0，北边和南边分别标注正值）
        # 计算刻度数量
        num_ticks = int(max_tick / tick_interval)
        
        # 绘制原点刻度（0）
        self.rose_canvas.create_line(center_x - 5, center_y, center_x, center_y, fill="black", width=1)
        self.rose_canvas.create_text(center_x - 15, center_y, text="0", font=("SimHei", 8), anchor=tk.E)
        
        # 绘制北边的刻度（正值，向上）
        for i in range(1, num_ticks + 1):
            tick_value = i * tick_interval
            # 计算刻度位置（向上）
            tick_position = center_y - (tick_value / max_tick) * radius
            # 绘制刻度线
            self.rose_canvas.create_line(center_x - 5, tick_position, center_x, tick_position, fill="black", width=1)
            # 添加刻度标签
            self.rose_canvas.create_text(center_x - 15, tick_position, text=f"{tick_value:.2f}", font=("SimHei", 8), anchor=tk.E)
        
        # 绘制南边的刻度（正值，向下）
        for i in range(1, num_ticks + 1):
            tick_value = i * tick_interval
            # 计算刻度位置（向下）
            tick_position = center_y + (tick_value / max_tick) * radius
            # 绘制刻度线
            self.rose_canvas.create_line(center_x - 5, tick_position, center_x, tick_position, fill="black", width=1)
            # 添加刻度标签
            self.rose_canvas.create_text(center_x - 15, tick_position, text=f"{tick_value:.2f}", font=("SimHei", 8), anchor=tk.E)
        
        # 绘制角度刻度（0°, 30°, 60°, 90°, 120°, 150°, 180°），以正北为0度顺时针递增
        angle_labels = [0, 30, 60, 90, 120, 150, 180]
        for angle in angle_labels:
            # 转换角度：正北为0度，顺时针递增
            # 将角度转换为笛卡尔坐标系中的角度
            cartesian_angle = GeoUtils.rose_to_cartesian_angle(angle)
            
            # 计算刻度线的端点
            angle_rad = math.radians(cartesian_angle)
            x = center_x + radius * math.cos(angle_rad)
            y = center_y - radius * math.sin(angle_rad)
            
            # 只绘制右边的刻度线（x >= center_x）
            if x >= center_x:
                # 绘制刻度线
                self.rose_canvas.create_line(center_x, center_y, x, y, fill="gray", width=1, dash=(2, 2))
                
                # 添加角度标签
                label_x = center_x + (radius + 15) * math.cos(angle_rad)
                label_y = center_y - (radius + 15) * math.sin(angle_rad)
                self.rose_canvas.create_text(label_x, label_y, text=f"{angle}°", font=("SimHei", 8))
        
        # 绘制每条线段的方向和RL值
        colors = ["#FF6B6B", "#4ECDC4", "#45B7D1", "#96CEB4", "#FFEAA7", "#DDA0DD"]
        for i, line_info in enumerate(self.lines_data):
            direction = line_info["direction"]
            
            # 计算线粗糙度Rl = 剖面长/投影长 - 1
            planar_length = line_info['length']
            profile_length = line_info['profile_length']
            if planar_length > 0:
                rl = profile_length / planar_length - 1
            else:
                rl = 0
            
            # 归一化RL值，计算线段长度（使用max_tick作为归一化基准）
            line_length = radius * (rl / max_tick) if max_tick > 0 else 0
            
            # 转换角度：正北为0度，顺时针递增
            angle_rad = math.radians(GeoUtils.rose_to_cartesian_angle(direction))
            
            # 计算线段的终点
            x = center_x + line_length * math.cos(angle_rad)
            y = center_y - line_length * math.sin(angle_rad)
            
            # 只绘制右边的线段（x >= center_x）
            if x >= center_x:
                # 绘制线段，使用红线
                self.rose_canvas.create_line(center_x, center_y, x, y, 
                                           fill="#FF0000", width=2)
        
        # 添加标题（居中显示）
        self.rose_canvas.create_text(canvas_width / 2, 20, text=f"线段总数: {len(self.lines_data)}", font=('SimHei', 10, 'bold'))
    
    def on_rose_canvas_click(self, event):
        """处理玫瑰花图上的鼠标点击事件"""
        # 获取画布尺寸
        canvas_width = self.rose_canvas.winfo_width()
        canvas_height = self.rose_canvas.winfo_height()
        
        # 计算中心点和半径
        center_x = canvas_width * 0.25
        center_y = canvas_height / 2
        radius = min(canvas_width * 0.8, canvas_height) / 2 - 20
        
        # 计算点击位置相对于中心点的坐标
        dx = event.x - center_x
        dy = center_y - event.y
        
        # 计算距离和角度
        distance = math.sqrt(dx ** 2 + dy ** 2)
        if distance > radius:
            # 点击位置在玫瑰花图之外，不处理
            return
        
        # 计算角度（弧度）
        if dx == 0 and dy == 0:
            # 点击在中心点，不处理
            return
        angle_rad = math.atan2(dy, dx)
        angle_deg = math.degrees(angle_rad)
        
        # 转换为玫瑰花图的角度系统（正北为0度，顺时针递增）
        rose_angle = GeoUtils.cartesian_to_rose_angle(angle_deg)
        
        # 找到最接近的线段
        closest_line_index = None
        min_angle_diff = float('inf')
        min_distance_diff = float('inf')
        
        # 收集所有线段的RL值，用于计算归一化因子
        rl_values = []
        for line_info in self.lines_data:
            planar_length = line_info['length']
            profile_length = line_info['profile_length']
            if planar_length > 0:
                rl = profile_length / planar_length - 1
            else:
                rl = 0
            rl_values.append(rl)
        
        max_rl = max(rl_values) if rl_values else 1
        if max_rl == 0:
            max_rl = 1
        
        # 根据最大Rl值确定刻度分级（与draw_rose_diagram保持一致）
        tick_interval, max_tick = GeoUtils.calculate_tick_interval(max_rl)
        
        for i, line_info in enumerate(self.lines_data):
            line_direction = line_info['direction']
            
            # 计算线粗糙度Rl
            planar_length = line_info['length']
            profile_length = line_info['profile_length']
            if planar_length > 0:
                rl = profile_length / planar_length - 1
            else:
                rl = 0
            
            # 归一化RL值，计算线段长度（使用max_tick作为归一化基准）
            line_length = radius * (rl / max_tick) if max_tick > 0 else 0
            
            # 计算线段的角度差
            angle_diff = GeoUtils.angle_difference(line_direction, rose_angle)
            
            # 计算距离差
            distance_diff = abs(distance - line_length)
            
            # 综合考虑角度差和距离差
            total_diff = angle_diff * 0.5 + distance_diff * 0.5
            
            if total_diff < min_angle_diff:
                min_angle_diff = total_diff
                closest_line_index = i
        
        # 如果找到最接近的线段，选中它并定位
        if closest_line_index is not None:
            # 重置所有线段的样式
            for i, line_info in enumerate(self.lines_data):
                line_info['color'] = "#FFFF00"  # 亮黄色
                line_info['width'] = 2
            
            # 高亮选中的线段
            line_info = self.lines_data[closest_line_index]
            line_info['color'] = "#00FFFF"  # 亮蓝色
            line_info['width'] = 4
            
            # 保存当前选中的线段索引
            self.current_line_index = closest_line_index
            
            # 显示剖面面板
            self.profile_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=5)
            
            # 绘制DEM剖面
            self.draw_profile(closest_line_index)
            
            # 将图像以这条线居中显示
            self.center_on_line(closest_line_index)
            
            # 更新表格选择
            line_id = self.lines_data[closest_line_index]['id']
            if self.line_tree.exists(line_id):
                # 清空之前的选择
                self.line_tree.selection_remove(self.line_tree.selection())
                # 选择当前线段
                self.line_tree.selection_add(line_id)
                # 滚动到选中项
                self.line_tree.see(line_id)


if __name__ == "__main__":
    root = tk.Tk()
    app = GeoInterpretationApp(root)
    root.mainloop()
