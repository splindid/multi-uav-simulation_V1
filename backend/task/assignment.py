"""
任务分配模块 - 匈牙利算法 / 拍卖算法
"""
import logging
import numpy as np
from typing import Dict, List, Tuple, Optional
from scipy.optimize import linear_sum_assignment
import math

logger = logging.getLogger(__name__)

class TaskAssignment:
    """任务分配器"""
    
    def __init__(self):
        self.method = "hungarian"  # hungarian 或 auction
        
    def assign(self, vehicle_ids: List[str],
               targets: List[Tuple[float, float]],
               vehicle_manager,
               distance_matrix: Optional[List[List[float]]] = None) -> Dict[str, Tuple[float, float]]:
        """分配任务给车辆"""
        n_vehicles = len(vehicle_ids)
        n_targets = len(targets)
        
        if n_vehicles == 0 or n_targets == 0:
            return {}
            
        # 计算代价矩阵
        cost_matrix = self._build_cost_matrix(
            vehicle_ids, targets, vehicle_manager, distance_matrix
        )
        
        # 使用匈牙利算法求解
        if self.method == "hungarian":
            assignments = self._hungarian_assignment(
                cost_matrix, vehicle_ids, targets
            )
        else:
            assignments = self._auction_assignment(
                cost_matrix, vehicle_ids, targets
            )
            
        return assignments
        
    def _build_cost_matrix(self, vehicle_ids: List[str],
                          targets: List[Tuple[float, float]],
                          vehicle_manager,
                          distance_matrix: Optional[List[List[float]]] = None) -> np.ndarray:
        """构建代价矩阵"""
        n_vehicles = len(vehicle_ids)
        n_targets = len(targets)
        
        # 处理不平衡情况
        size = max(n_vehicles, n_targets)
        cost_matrix = np.full((size, size), 1e9)
        
        for i, vid in enumerate(vehicle_ids):
            pos = vehicle_manager.get_vehicle_position(vid)
            for j, target in enumerate(targets):
                cost = None
                if distance_matrix and i < len(distance_matrix) and j < len(distance_matrix[i]):
                    road_cost = distance_matrix[i][j]
                    if road_cost and math.isfinite(road_cost):
                        cost = road_cost
                if cost is None:
                    cost = self._haversine_distance(
                        pos[0], pos[1], target[0], target[1]
                    )
                cost_matrix[i, j] = cost
                
        return cost_matrix
        
    def _haversine_distance(self, lng1: float, lat1: float,
                           lng2: float, lat2: float) -> float:
        """计算两点距离"""
        R = 6371000
        
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        delta_lat = math.radians(lat2 - lat1)
        delta_lng = math.radians(lng2 - lng1)
        
        a = (math.sin(delta_lat / 2) ** 2 +
             math.cos(lat1_rad) * math.cos(lat2_rad) *
             math.sin(delta_lng / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        
        return R * c
        
    def _hungarian_assignment(self, cost_matrix: np.ndarray,
                             vehicle_ids: List[str],
                             targets: List[Tuple[float, float]]) -> Dict[str, Tuple[float, float]]:
        """匈牙利算法分配"""
        row_ind, col_ind = linear_sum_assignment(cost_matrix)
        
        assignments = {}
        for i, j in zip(row_ind, col_ind):
            if i < len(vehicle_ids) and j < len(targets):
                assignments[vehicle_ids[i]] = targets[j]
                
        return assignments
        
    def _auction_assignment(self, cost_matrix: np.ndarray,
                           vehicle_ids: List[str],
                           targets: List[Tuple[float, float]]) -> Dict[str, Tuple[float, float]]:
        """拍卖算法分配"""
        n = len(vehicle_ids)
        m = len(targets)
        
        if n == 0 or m == 0:
            return {}
            
        # 将代价转换为收益（取负）
        benefit_matrix = -cost_matrix[:n, :m]
        
        # 初始化价格
        prices = np.zeros(m)
        epsilon = 1.0 / (n + 1)
        
        # 分配结果
        assignment = [-1] * n
        target_assigned = [-1] * m
        
        max_iterations = 1000
        iterations = 0
        
        while -1 in assignment and iterations < max_iterations:
            iterations += 1
            
            # 找一个未分配的车辆
            try:
                i = assignment.index(-1)
            except ValueError:
                break
                
            # 计算每个目标的价值
            values = benefit_matrix[i] - prices
            
            # 找最优和次优目标
            sorted_indices = np.argsort(-values)
            best_j = sorted_indices[0]
            
            if len(sorted_indices) > 1:
                second_best_value = values[sorted_indices[1]]
            else:
                second_best_value = -1e9
                
            # 竞价
            bid = values[best_j] - second_best_value + epsilon
            prices[best_j] += bid
            
            # 分配
            if target_assigned[best_j] != -1:
                # 释放之前的分配
                old_vehicle = target_assigned[best_j]
                assignment[old_vehicle] = -1
                
            assignment[i] = best_j
            target_assigned[best_j] = i
            
        # 构建结果
        assignments = {}
        for i, j in enumerate(assignment):
            if j != -1 and i < len(vehicle_ids) and j < len(targets):
                assignments[vehicle_ids[i]] = targets[j]
                
        return assignments
        
    def assign_vrp(self, vehicle_ids: List[str],
                  tasks: List[Dict],
                  vehicle_manager) -> Dict[str, List[Dict]]:
        """VRP 问题求解（简化版）"""
        # 简化处理：每辆车分配最近的若干任务
        n_vehicles = len(vehicle_ids)
        n_tasks = len(tasks)
        
        if n_vehicles == 0 or n_tasks == 0:
            return {vid: [] for vid in vehicle_ids}
            
        # 计算每辆车到每个任务的距离
        distances = {}
        for vid in vehicle_ids:
            pos = vehicle_manager.get_vehicle_position(vid)
            distances[vid] = []
            for task in tasks:
                target = task.get('target', [0, 0])
                dist = self._haversine_distance(
                    pos[0], pos[1], target[0], target[1]
                )
                distances[vid].append((dist, task))
                
        # 贪心分配
        assigned = set()
        result = {vid: [] for vid in vehicle_ids}
        
        while len(assigned) < n_tasks:
            for vid in vehicle_ids:
                if len(assigned) >= n_tasks:
                    break
                    
                # 找最近的未分配任务
                available = [(d, t) for d, t in distances[vid] 
                            if id(t) not in assigned]
                            
                if available:
                    available.sort(key=lambda x: x[0])
                    _, task = available[0]
                    result[vid].append(task)
                    assigned.add(id(task))
                    
                    # 更新该车辆位置为任务位置
                    # （用于后续贪心选择）
                    
        return result