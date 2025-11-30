"""
系统配置文件 - 支持高德新版安全认证
"""
import os
import hashlib
import time
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / '.env')
load_dotenv(BASE_DIR / '.env.local')

class Config:
    # 高德地图 JS API（浏览器端，可选安全密钥）
    AMAP_JS_KEY = os.getenv("AMAP_JS_KEY", "")
    AMAP_JS_SECURITY_CODE = os.getenv("AMAP_JS_SECURITY_CODE", "")

    # 高德 Web 服务 API（后端 REST 调用）
    AMAP_WEB_SERVICE_KEY = os.getenv("AMAP_WEB_SERVICE_KEY") or os.getenv("AMAP_KEY", "")
    AMAP_WEB_SERVICE_SECRET = os.getenv("AMAP_WEB_SERVICE_SECRET") or os.getenv("AMAP_SECRET", "")

    # 兼容旧字段命名
    AMAP_KEY = AMAP_WEB_SERVICE_KEY
    AMAP_SECRET = AMAP_WEB_SERVICE_SECRET
    
    # API URLs
    AMAP_TRAFFIC_URL = "https://restapi.amap.com/v3/traffic/status/rectangle"
    AMAP_GEOCODE_URL = "https://restapi.amap.com/v3/geocode/geo"
    AMAP_DIRECTION_URL = os.getenv("AMAP_DIRECTION_URL", "https://restapi.amap.com/v5/direction/driving")
    AMAP_DISTANCE_URL = os.getenv("AMAP_DISTANCE_URL", "https://restapi.amap.com/v3/distance")
    ENABLE_AMAP_ROUTING = os.getenv("ENABLE_AMAP_ROUTING", "false").lower() == "true"
    AMAP_ROUTING_STRATEGY = os.getenv("AMAP_ROUTING_STRATEGY", "0")
    
    # 通义千问 API
    QWEN_API_KEY = os.getenv("QWEN_API_KEY", "your_qwen_key_here")
    QWEN_MODEL = "qwen-turbo"
    
    # WebSocket 配置
    WS_HOST = "0.0.0.0"
    WS_PORT = 8765
    
    # 规划参数
    GLOBAL_REPLAN_INTERVAL = 20  # 全局重规划周期（秒）
    LOCAL_AVOIDANCE_INTERVAL = 0.1  # 局部避碰周期（秒）
    CHASE_REFRESH_INTERVAL = float(os.getenv("CHASE_REFRESH_INTERVAL", "5"))  # 追击模式刷新周期（秒）
    
    # 车辆参数
    DEFAULT_VEHICLE_SPEED = 10  # 默认速度 m/s
    VEHICLE_RADIUS = 2  # 车辆半径 m
    MAX_VEHICLES = 20  # 最大车辆数
    
    # 地图范围（示例：北京中心区域）
    MAP_CENTER = [116.397428, 39.90923]
    MAP_BOUNDS = {
        "min_lng": 116.35,
        "max_lng": 116.45,
        "min_lat": 39.87,
        "max_lat": 39.95
    }
    
    # 拥堵系数
    CONGESTION_FACTORS = {
        1: 1.0,    # 畅通
        2: 1.5,    # 缓行
        3: 2.5,    # 拥堵
        4: 4.0     # 严重拥堵
    }
    
    @staticmethod
    def generate_signature(params: dict) -> str:
        """
        生成高德 API 数字签名
        签名规则: MD5(请求参数按key排序拼接 + 安全密钥)
        """
        # 按 key 排序
        sorted_params = sorted(params.items(), key=lambda x: x[0])
        
        # 拼接参数
        param_str = '&'.join([f"{k}={v}" for k, v in sorted_params])
        
        # 添加安全密钥
        sign_str = param_str + Config.AMAP_SECRET
        
        # MD5 加密
        signature = hashlib.md5(sign_str.encode('utf-8')).hexdigest()
        
        return signature