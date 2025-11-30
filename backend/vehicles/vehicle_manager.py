"""
车辆管理模块
"""
import logging
import uuid
import math
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field
from config import Config

logger = logging.getLogger(__name__)

@dataclass
class Vehicle:
    """车辆"""
    id: str
    position: Tuple[float, float]
    velocity: Tuple[float, float] = (0, 0)
    heading: float = 0  # 朝向角度
    speed: float = 0
    path: List[Tuple[float, float]] = field(default_factory=list)
    path_index: int = 0
    target: Optional[Tuple[float, float]] = None
    status: str = "idle"  # idle, moving, arrived
    patrol_route: List[Tuple[float, float]] = field(default_factory=list)
    patrol_index: int = 0
    route_mode: str = "internal"
    
    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "position": list(self.position),
            "velocity": list(self.velocity),
            "heading": self.heading,
            "speed": self.speed,
            "path": [list(p) for p in self.path],
            "path_index": self.path_index,
            "target": list(self.target) if self.target else None,
            "status": self.status,
            "route_mode": self.route_mode
        }

class VehicleManager:
    """车辆管理器"""
    
    def __init__(self):
        self.vehicles: Dict[str, Vehicle] = {}
        self.max_vehicles = Config.MAX_VEHICLES
        self.default_speed = Config.DEFAULT_VEHICLE_SPEED
        
    def add_vehicle(self, position: Tuple[float, float] = None) -> str:
        """添加车辆"""
        if len(self.vehicles) >= self.max_vehicles:
            logger.warning("已达到最大车辆数")
            return None
            
        vehicle_id = str(uuid.uuid4())[:8]
        
        if position is None:
            # 使用默认位置
            position = tuple(Config.MAP_CENTER)
        else:
            position = tuple(position)
            
        vehicle = Vehicle(
            id=vehicle_id,
            position=position
        )
        
        self.vehicles[vehicle_id] = vehicle
        logger.info(f"添加车辆: {vehicle_id} at {position}")
        
        return vehicle_id
        
    def remove_vehicle(self, vehicle_id: str) -> bool:
        """移除车辆"""
        if vehicle_id in self.vehicles:
            del self.vehicles[vehicle_id]
            logger.info(f"移除车辆: {vehicle_id}")
            return True
        return False
        
    def get_vehicle(self, vehicle_id: str) -> Optional[Vehicle]:
        """获取车辆"""
        return self.vehicles.get(vehicle_id)
        
    def get_vehicle_position(self, vehicle_id: str) -> Tuple[float, float]:
        """获取车辆位置"""
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle:
            return vehicle.position
        return (0, 0)
        
    def get_vehicle_state(self, vehicle_id: str) -> Optional[Dict]:
        """获取车辆状态"""
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle:
            return vehicle.to_dict()
        return None
        
    def get_all_vehicles(self) -> List[Dict]:
        """获取所有车辆"""
        return [v.to_dict() for v in self.vehicles.values()]
        
    def get_all_vehicles_state(self) -> List[Dict]:
        """获取所有车辆状态"""
        return self.get_all_vehicles()
    
    def get_total_vehicle_count(self) -> int:
        """当前系统的车辆总数"""
        return len(self.vehicles)
        
    def get_available_vehicle_ids(self) -> List[str]:
        """获取可用车辆 ID"""
        return [vid for vid, v in self.vehicles.items() 
                if v.status in ["idle", "arrived"]]
        
    def get_active_vehicles(self) -> List[str]:
        """获取活动中的车辆"""
        return [vid for vid, v in self.vehicles.items() 
                if v.status == "moving"]
        
    def set_vehicle_path(self, vehicle_id: str, 
                        path: List[Tuple[float, float]],
                        route_mode: str = "internal"):
        """设置车辆路径"""
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle and path:
            vehicle.path = path
            vehicle.path_index = 0
            vehicle.target = path[-1] if path else None
            vehicle.status = "moving"
            vehicle.route_mode = route_mode or "internal"
            logger.debug(f"车辆 {vehicle_id} 设置路径，共 {len(path)} 点")
            
    def set_vehicle_velocity(self, vehicle_id: str, 
                            velocity: Tuple[float, float]):
        """设置车辆速度"""
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle:
            vehicle.velocity = velocity
            
    def set_patrol_route(self, vehicle_id: str,
                        waypoints: List[Tuple[float, float]]):
        """设置巡逻路线"""
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle:
            vehicle.patrol_route = waypoints
            vehicle.patrol_index = 0
            
    def update_positions(self, dt: float):
        """更新所有车辆位置"""
        for vehicle in self.vehicles.values():
            if vehicle.status == "moving" and vehicle.path:
                self._update_vehicle_position(vehicle, dt)
                
    def _update_vehicle_position(self, vehicle: Vehicle, dt: float):
        """更新单个车辆位置"""
        if vehicle.path_index >= len(vehicle.path):
            vehicle.status = "arrived"
            return
            
        target_point = vehicle.path[vehicle.path_index]
        current = vehicle.position
        
        # 计算方向和距离
        dx = target_point[0] - current[0]
        dy = target_point[1] - current[1]
        distance = math.sqrt(dx * dx + dy * dy)
        
        # 转换为米（近似）
        distance_m = distance * 111000
        
        # 计算移动距离
        move_distance = self.default_speed * dt
        
        if distance_m <= move_distance:
            # 到达当前路径点
            vehicle.position = target_point
            vehicle.path_index += 1
            
            # 检查是否到达终点
            if vehicle.path_index >= len(vehicle.path):
                vehicle.status = "arrived"
                vehicle.velocity = (0, 0)
                vehicle.speed = 0
                
                # 检查巡逻模式
                if vehicle.patrol_route:
                    vehicle.patrol_index = (vehicle.patrol_index + 1) % len(vehicle.patrol_route)
                    # 需要外部重新规划到下一个巡逻点
        else:
            # 继续移动
            ratio = move_distance / distance_m
            new_lng = current[0] + dx * ratio
            new_lat = current[1] + dy * ratio
            vehicle.position = (new_lng, new_lat)
            
            # 更新速度和朝向
            vehicle.velocity = (dx / distance * self.default_speed,
                               dy / distance * self.default_speed)
            vehicle.heading = math.degrees(math.atan2(dy, dx))
            vehicle.speed = self.default_speed