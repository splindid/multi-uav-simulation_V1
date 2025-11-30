"""
ORCA (Optimal Reciprocal Collision Avoidance) 局部避碰算法
"""
import math
import logging
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from config import Config

logger = logging.getLogger(__name__)

@dataclass
class Agent:
    """ORCA 智能体"""
    id: str
    position: np.ndarray
    velocity: np.ndarray
    preferred_velocity: np.ndarray
    radius: float
    max_speed: float

@dataclass
class Line:
    """ORCA 半平面线"""
    point: np.ndarray
    direction: np.ndarray

class ORCASimulator:
    """ORCA 局部避碰模拟器"""
    
    def __init__(self):
        self.time_horizon = 5.0  # 时间范围
        self.time_horizon_obst = 5.0  # 障碍物时间范围
        self.radius = Config.VEHICLE_RADIUS
        self.max_speed = Config.DEFAULT_VEHICLE_SPEED
        self.epsilon = 0.00001
        
    def compute_velocities(self, vehicles: List[Dict]) -> Dict[str, Tuple[float, float]]:
        """计算所有车辆的避碰速度"""
        if len(vehicles) < 2:
            return {}
            
        # 转换为 ORCA Agent
        agents = []
        for v in vehicles:
            pos = np.array([v['position'][0], v['position'][1]])
            vel = np.array([v.get('velocity', [0, 0])[0], v.get('velocity', [0, 0])[1]])
            pref_vel = np.array([v.get('preferred_velocity', [0, 0])[0], 
                                 v.get('preferred_velocity', [0, 0])[1]])
            
            agents.append(Agent(
                id=v['id'],
                position=pos,
                velocity=vel,
                preferred_velocity=pref_vel,
                radius=self.radius,
                max_speed=self.max_speed
            ))
            
        # 计算新速度
        new_velocities = {}
        
        for i, agent in enumerate(agents):
            other_agents = agents[:i] + agents[i+1:]
            new_vel = self._compute_new_velocity(agent, other_agents)
            
            # 转换回经纬度速度（简化处理）
            new_velocities[agent.id] = (float(new_vel[0]), float(new_vel[1]))
            
        return new_velocities
        
    def _compute_new_velocity(self, agent: Agent, 
                             neighbors: List[Agent]) -> np.ndarray:
        """计算单个智能体的新速度"""
        orca_lines: List[Line] = []
        
        # 为每个邻居生成 ORCA 线
        for neighbor in neighbors:
            orca_line = self._compute_orca_line(agent, neighbor)
            if orca_line:
                orca_lines.append(orca_line)
                
        # 线性规划求解最优速度
        new_velocity = self._linear_program(
            orca_lines, 
            agent.max_speed,
            agent.preferred_velocity
        )
        
        return new_velocity
        
    def _compute_orca_line(self, agent: Agent, 
                          neighbor: Agent) -> Optional[Line]:
        """计算两个智能体之间的 ORCA 线"""
        relative_position = neighbor.position - agent.position
        relative_velocity = agent.velocity - neighbor.velocity
        
        dist_sq = np.dot(relative_position, relative_position)
        combined_radius = agent.radius + neighbor.radius
        combined_radius_sq = combined_radius * combined_radius
        
        if dist_sq < combined_radius_sq:
            # 已经碰撞，需要立即分离
            w = relative_velocity - relative_position / self.time_horizon
            w_length = np.linalg.norm(w)
            
            if w_length < self.epsilon:
                return None
                
            unit_w = w / w_length
            
            return Line(
                direction=np.array([unit_w[1], -unit_w[0]]),
                point=agent.velocity + 0.5 * w
            )
            
        # 计算截断圆锥
        leg = math.sqrt(dist_sq - combined_radius_sq)
        
        # 左右两条腿
        if np.cross(relative_position, relative_velocity) > 0:
            # 左腿
            direction = np.array([
                relative_position[0] * leg - relative_position[1] * combined_radius,
                relative_position[0] * combined_radius + relative_position[1] * leg
            ]) / dist_sq
        else:
            # 右腿
            direction = -np.array([
                relative_position[0] * leg + relative_position[1] * combined_radius,
                -relative_position[0] * combined_radius + relative_position[1] * leg
            ]) / dist_sq
            
        # 计算 ORCA 线
        dot_product = np.dot(relative_velocity, direction)
        
        if dot_product < 0:
            # 投影到截断圆弧
            w = relative_velocity - relative_position / self.time_horizon
            w_length = np.linalg.norm(w)
            
            if w_length < self.epsilon:
                return None
                
            unit_w = w / w_length
            direction = np.array([unit_w[1], -unit_w[0]])
            u = (combined_radius / self.time_horizon - w_length) * unit_w
        else:
            # 投影到腿
            u = dot_product * direction - relative_velocity
            
        return Line(
            direction=direction,
            point=agent.velocity + 0.5 * u
        )
        
    def _linear_program(self, lines: List[Line],
                       max_speed: float,
                       preferred_velocity: np.ndarray) -> np.ndarray:
        """二维线性规划"""
        if len(lines) == 0:
            # 无约束，直接返回首选速度
            speed = np.linalg.norm(preferred_velocity)
            if speed > max_speed:
                return preferred_velocity / speed * max_speed
            return preferred_velocity
            
        result = preferred_velocity.copy()
        
        # 逐条约束处理
        for i, line in enumerate(lines):
            # 检查当前结果是否满足此约束
            if np.cross(line.direction, line.point - result) > 0:
                # 不满足，需要投影到约束边界
                
                # 计算投影
                temp_result = result.copy()
                
                if not self._linear_program_1(
                    lines[:i+1], i, max_speed, preferred_velocity, result
                ):
                    result = temp_result
                    
        return result
        
    def _linear_program_1(self, lines: List[Line], line_no: int,
                         max_speed: float, 
                         preferred_velocity: np.ndarray,
                         result: np.ndarray) -> bool:
        """一维线性规划"""
        line = lines[line_no]
        
        dot_product = np.dot(line.point, line.direction)
        discriminant = dot_product * dot_product + max_speed * max_speed - \
                      np.dot(line.point, line.point)
                      
        if discriminant < 0:
            return False
            
        sqrt_discriminant = math.sqrt(discriminant)
        t_left = -dot_product - sqrt_discriminant
        t_right = -dot_product + sqrt_discriminant
        
        for i in range(line_no):
            denominator = np.cross(line.direction, lines[i].direction)
            numerator = np.cross(lines[i].direction, line.point - lines[i].point)
            
            if abs(denominator) < self.epsilon:
                if numerator < 0:
                    return False
                continue
                
            t = numerator / denominator
            
            if denominator > 0:
                t_right = min(t_right, t)
            else:
                t_left = max(t_left, t)
                
            if t_left > t_right:
                return False
                
        # 在可行区间内找最优点
        t_pref = np.dot(line.direction, preferred_velocity - line.point)
        
        if t_pref < t_left:
            result[:] = line.point + t_left * line.direction
        elif t_pref > t_right:
            result[:] = line.point + t_right * line.direction
        else:
            result[:] = line.point + t_pref * line.direction
            
        return True
        
    def step(self, vehicles: List[Dict], dt: float) -> List[Dict]:
        """执行一步模拟"""
        new_velocities = self.compute_velocities(vehicles)
        
        updated_vehicles = []
        for v in vehicles:
            new_vel = new_velocities.get(v['id'], (0, 0))
            
            # 更新位置
            new_pos = [
                v['position'][0] + new_vel[0] * dt * 0.00001,  # 经度
                v['position'][1] + new_vel[1] * dt * 0.00001   # 纬度
            ]
            
            updated_vehicles.append({
                **v,
                'position': new_pos,
                'velocity': list(new_vel)
            })
            
        return updated_vehicles