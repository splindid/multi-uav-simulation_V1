"""
A* 路径规划算法
"""
import heapq
import logging
from typing import Dict, List, Tuple, Optional, Set
from .graph import DynamicGraph

logger = logging.getLogger(__name__)

class AStarPlanner:
    """A* 路径规划器"""
    
    def __init__(self):
        self.max_iterations = 10000
        
    async def plan(self, graph: DynamicGraph, 
                   start: Tuple[float, float], 
                   goal: Tuple[float, float],
                   heuristic_scale: float = 1.0) -> List[Tuple[float, float]]:
        """规划从起点到终点的路径"""
        start_node = graph.get_nearest_node(start)
        goal_node = graph.get_nearest_node(goal)
        
        if not start_node or not goal_node:
            logger.warning("起点或终点无效")
            return [start, goal]
            
        path_nodes = self._astar(graph, start_node, goal_node, heuristic_scale)
        
        if not path_nodes:
            logger.warning("未找到路径")
            return [start, goal]
            
        # 转换为坐标
        path = graph.path_to_coordinates(path_nodes)
        
        # 添加精确的起点和终点
        if path:
            path[0] = start
            path[-1] = goal
            
        return path
        
    def _astar(self, graph: DynamicGraph, 
               start: str, goal: str,
               heuristic_scale: float = 1.0) -> Optional[List[str]]:
        """A* 算法核心"""
        # 开放列表: (f_score, g_score, node_id, path)
        start_h = graph.heuristic(start, goal) * heuristic_scale
        open_set = [(start_h, 0, start, [start])]
        heapq.heapify(open_set)
        
        # 已访问集合
        closed_set: Set[str] = set()
        
        # g_score 记录
        g_scores: Dict[str, float] = {start: 0}
        
        iterations = 0
        
        while open_set and iterations < self.max_iterations:
            iterations += 1
            
            _, current_g, current, path = heapq.heappop(open_set)
            
            if current == goal:
                logger.debug(f"A* 找到路径，迭代次数: {iterations}")
                return path
                
            if current in closed_set:
                continue
                
            closed_set.add(current)
            
            # 遍历邻居
            for neighbor, weight in graph.get_neighbors(current):
                if neighbor in closed_set:
                    continue
                    
                tentative_g = current_g + weight
                
                if neighbor not in g_scores or tentative_g < g_scores[neighbor]:
                    g_scores[neighbor] = tentative_g
                    heuristic = graph.heuristic(neighbor, goal) * heuristic_scale
                    f_score = tentative_g + heuristic
                    new_path = path + [neighbor]
                    heapq.heappush(open_set, (f_score, tentative_g, neighbor, new_path))
                    
        logger.warning(f"A* 达到最大迭代次数: {self.max_iterations}")
        return None
        
    async def plan_with_constraints(self, graph: DynamicGraph,
                                   start: Tuple[float, float],
                                   goal: Tuple[float, float],
                                   constraints: List[Dict]) -> List[Tuple[float, float]]:
        """带约束的路径规划（用于 CBS）"""
        start_node = graph.get_nearest_node(start)
        goal_node = graph.get_nearest_node(goal)
        
        if not start_node or not goal_node:
            return [start, goal]
            
        # 将约束转换为时间-节点映射
        blocked = set()
        for c in constraints:
            if c.get("type") == "vertex":
                blocked.add((c["node"], c["time"]))
            elif c.get("type") == "edge":
                blocked.add((c["from"], c["to"], c["time"]))
                
        path_nodes = self._astar_constrained(graph, start_node, goal_node, blocked)
        
        if not path_nodes:
            return [start, goal]
            
        path = graph.path_to_coordinates(path_nodes)
        if path:
            path[0] = start
            path[-1] = goal
            
        return path
        
    def _astar_constrained(self, graph: DynamicGraph,
                          start: str, goal: str,
                          blocked: Set) -> Optional[List[str]]:
        """带约束的 A* 算法"""
        # (f_score, g_score, time, node_id, path)
        open_set = [(0, 0, 0, start, [start])]
        heapq.heapify(open_set)
        
        closed_set: Set[Tuple[str, int]] = set()
        g_scores: Dict[Tuple[str, int], float] = {(start, 0): 0}
        
        iterations = 0
        
        while open_set and iterations < self.max_iterations:
            iterations += 1
            
            _, current_g, time, current, path = heapq.heappop(open_set)
            
            if current == goal:
                return path
                
            state = (current, time)
            if state in closed_set:
                continue
                
            closed_set.add(state)
            
            # 等待动作
            next_time = time + 1
            if (current, next_time) not in blocked:
                wait_state = (current, next_time)
                if wait_state not in closed_set:
                    wait_g = current_g + 1
                    if wait_state not in g_scores or wait_g < g_scores[wait_state]:
                        g_scores[wait_state] = wait_g
                        f_score = wait_g + graph.heuristic(current, goal)
                        heapq.heappush(open_set, 
                                      (f_score, wait_g, next_time, current, path))
            
            # 移动动作
            for neighbor, weight in graph.get_neighbors(current):
                if (neighbor, next_time) in blocked:
                    continue
                if (current, neighbor, time) in blocked:
                    continue
                    
                neighbor_state = (neighbor, next_time)
                if neighbor_state in closed_set:
                    continue
                    
                tentative_g = current_g + weight
                
                if neighbor_state not in g_scores or tentative_g < g_scores[neighbor_state]:
                    g_scores[neighbor_state] = tentative_g
                    f_score = tentative_g + graph.heuristic(neighbor, goal)
                    new_path = path + [neighbor]
                    heapq.heappush(open_set,
                                  (f_score, tentative_g, next_time, neighbor, new_path))
                    
        return None