"""
对抗策略模块 - 追逃与包围
"""
import math
import logging
import numpy as np
from typing import Dict, List, Tuple, Optional
from config import Config

logger = logging.getLogger(__name__)

class AdversarialStrategy:
    """对抗策略"""
    
    def __init__(self):
        self.chase_vehicles: List[str] = []
        self.chase_refresh_interval = 10
        self.last_player_positions: List[Tuple[float, float]] = []
        self.prediction_weight = 0.3
        
    def set_chase_mode(self, vehicle_ids: List[str], 
                      refresh_interval: int = 10):
        """设置追击模式"""
        self.chase_vehicles = vehicle_ids
        self.chase_refresh_interval = refresh_interval
        
    def get_chase_vehicles(self) -> List[str]:
        """获取追击车辆列表"""
        return self.chase_vehicles
        
    def calculate_surround_positions(self, target: Tuple[float, float],
                                    n_vehicles: int,
                                    radius: float = 0.002) -> List[Tuple[float, float]]:
        """计算包围点位置"""
        positions = []
        
        for i in range(n_vehicles):
            angle = 2 * math.pi * i / n_vehicles
            lng = target[0] + radius * math.cos(angle)
            lat = target[1] + radius * math.sin(angle)
            positions.append((lng, lat))
            
        return positions
        
    def calculate_intercept_points(self, player_position: Tuple[float, float],
                                  vehicle_positions: List[Tuple[float, float]],
                                  n_vehicles: int) -> List[Tuple[float, float]]:
        """计算拦截点 - 预测型追踪"""
        # 记录玩家位置历史
        self.last_player_positions.append(player_position)
        if len(self.last_player_positions) > 10:
            self.last_player_positions.pop(0)
            
        # 预测玩家移动方向
        predicted_position = self._predict_player_position()
        
        if predicted_position is None:
            predicted_position = player_position
            
        # 计算拦截点
        intercept_points = []
        
        # 策略1: 部分车辆直接追击当前位置
        direct_chase_count = max(1, n_vehicles // 2)
        
        # 策略2: 部分车辆前往预测位置
        intercept_count = n_vehicles - direct_chase_count
        
        # 直接追击点
        for i in range(direct_chase_count):
            # 略微分散，避免拥挤
            angle = 2 * math.pi * i / direct_chase_count
            offset = 0.0003
            point = (
                player_position[0] + offset * math.cos(angle),
                player_position[1] + offset * math.sin(angle)
            )
            intercept_points.append(point)
            
        # 拦截点（预测位置周围）
        if intercept_count > 0:
            surround_points = self.calculate_surround_positions(
                predicted_position,
                intercept_count,
                radius=0.001
            )
            intercept_points.extend(surround_points)
            
        return intercept_points[:n_vehicles]
        
    def _predict_player_position(self) -> Optional[Tuple[float, float]]:
        """预测玩家下一位置"""
        if len(self.last_player_positions) < 2:
            return None
            
        # 使用最近几个位置计算移动趋势
        positions = np.array(self.last_player_positions[-5:])
        
        if len(positions) < 2:
            return None
            
        # 计算平均速度向量
        velocities = np.diff(positions, axis=0)
        avg_velocity = np.mean(velocities, axis=0)
        
        # 预测位置
        current = np.array(self.last_player_positions[-1])
        predicted = current + avg_velocity * self.prediction_weight * 10
        
        return (float(predicted[0]), float(predicted[1]))
        
    def generate_search_pattern(self, area: Dict,
                               n_vehicles: int) -> List[List[Tuple[float, float]]]:
        """生成搜索路径模式"""
        center = area.get("center", [116.397428, 39.90923])
        radius = area.get("radius", 1000)
        
        # 转换半径为经纬度
        radius_deg = radius / 111000  # 约111km/度
        
        paths = []
        
        if n_vehicles == 1:
            # 单车螺旋搜索
            path = self._generate_spiral_path(center, radius_deg)
            paths.append(path)
        else:
            # 多车扇形分区搜索
            for i in range(n_vehicles):
                start_angle = 2 * math.pi * i / n_vehicles
                end_angle = 2 * math.pi * (i + 1) / n_vehicles
                path = self._generate_sector_path(
                    center, radius_deg, start_angle, end_angle
                )
                paths.append(path)
                
        return paths
        
    def _generate_spiral_path(self, center: List[float],
                             radius: float,
                             turns: int = 5) -> List[Tuple[float, float]]:
        """生成螺旋搜索路径"""
        path = []
        total_points = turns * 20
        
        for i in range(total_points):
            t = i / total_points
            r = radius * t
            angle = turns * 2 * math.pi * t
            
            lng = center[0] + r * math.cos(angle)
            lat = center[1] + r * math.sin(angle)
            path.append((lng, lat))
            
        return path
        
    def _generate_sector_path(self, center: List[float],
                             radius: float,
                             start_angle: float,
                             end_angle: float) -> List[Tuple[float, float]]:
        """生成扇形区域搜索路径"""
        path = []
        
        # 锯齿形搜索
        n_rings = 5
        points_per_ring = 10
        
        for ring in range(n_rings):
            r = radius * (ring + 1) / n_rings
            
            angles = np.linspace(start_angle, end_angle, points_per_ring)
            if ring % 2 == 1:
                angles = angles[::-1]
                
            for angle in angles:
                lng = center[0] + r * math.cos(angle)
                lat = center[1] + r * math.sin(angle)
                path.append((lng, lat))
                
        return path
        
    def calculate_encirclement_strategy(self, target: Tuple[float, float],
                                       vehicle_positions: List[Tuple[float, float]],
                                       vehicle_ids: List[str]) -> Dict[str, Dict]:
        """计算包围策略"""
        n = len(vehicle_ids)
        if n == 0:
            return {}
            
        # 计算每辆车到目标的角度
        angles = []
        for pos in vehicle_positions:
            dx = pos[0] - target[0]
            dy = pos[1] - target[1]
            angle = math.atan2(dy, dx)
            angles.append(angle)
            
        # 计算理想包围角度
        ideal_angles = [2 * math.pi * i / n for i in range(n)]
        
        # 分配车辆到角度位置（贪心匹配）
        strategy = {}
        assigned = set()
        
        for ideal_angle in ideal_angles:
            best_idx = -1
            best_diff = float('inf')
            
            for i, angle in enumerate(angles):
                if i in assigned:
                    continue
                diff = abs(self._angle_diff(angle, ideal_angle))
                if diff < best_diff:
                    best_diff = diff
                    best_idx = i
                    
            if best_idx >= 0:
                assigned.add(best_idx)
                
                # 计算目标位置
                radius = 0.001
                target_lng = target[0] + radius * math.cos(ideal_angle)
                target_lat = target[1] + radius * math.sin(ideal_angle)
                
                strategy[vehicle_ids[best_idx]] = {
                    "target": (target_lng, target_lat),
                    "role": "encircle",
                    "angle": ideal_angle
                }
                
        return strategy
        
    def _angle_diff(self, a1: float, a2: float) -> float:
        """计算角度差"""
        diff = a1 - a2
        while diff > math.pi:
            diff -= 2 * math.pi
        while diff < -math.pi:
            diff += 2 * math.pi
        return diff
        
    def evaluate_encirclement(self, target: Tuple[float, float],
                             vehicle_positions: List[Tuple[float, float]]) -> Dict:
        """评估包围效果"""
        n = len(vehicle_positions)
        if n == 0:
            return {"score": 0, "gaps": [], "coverage": 0}
            
        # 计算各车辆角度
        angles = []
        distances = []
        
        for pos in vehicle_positions:
            dx = pos[0] - target[0]
            dy = pos[1] - target[1]
            angle = math.atan2(dy, dx)
            dist = math.sqrt(dx * dx + dy * dy)
            angles.append(angle)
            distances.append(dist)
            
        # 排序角度
        sorted_angles = sorted(angles)
        
        # 计算角度间隙
        gaps = []
        for i in range(len(sorted_angles)):
            next_i = (i + 1) % len(sorted_angles)
            gap = sorted_angles[next_i] - sorted_angles[i]
            if gap < 0:
                gap += 2 * math.pi
            gaps.append(gap)
            
        # 理想间隙
        ideal_gap = 2 * math.pi / n
        
        # 计算分数
        max_gap = max(gaps) if gaps else 2 * math.pi
        coverage = 1 - (max_gap - ideal_gap) / (2 * math.pi)
        coverage = max(0, min(1, coverage))
        
        # 距离一致性
        avg_dist = np.mean(distances)
        dist_variance = np.var(distances) if len(distances) > 1 else 0
        dist_score = 1 / (1 + dist_variance * 1000)
        
        final_score = 0.7 * coverage + 0.3 * dist_score
        
        return {
            "score": final_score,
            "gaps": gaps,
            "coverage": coverage,
            "max_gap": max_gap,
            "avg_distance": avg_dist
        }