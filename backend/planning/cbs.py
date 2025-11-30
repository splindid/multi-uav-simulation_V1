"""
CBS (Conflict-Based Search) 多智能体路径规划
"""
import heapq
import logging
from typing import Dict, List, Tuple, Optional, Set
from dataclasses import dataclass, field
from .graph import DynamicGraph
from .astar import AStarPlanner

logger = logging.getLogger(__name__)

@dataclass
class Conflict:
    """冲突"""
    type: str  # "vertex" 或 "edge"
    agent1: int
    agent2: int
    location: str  # 节点ID
    location2: str = ""  # 边冲突的第二个节点
    time: int = 0

@dataclass
class Constraint:
    """约束"""
    agent: int
    type: str
    node: str
    node2: str = ""
    time: int = 0

@dataclass
class CBSNode:
    """CBS 搜索树节点"""
    constraints: List[Constraint] = field(default_factory=list)
    paths: Dict[int, List[str]] = field(default_factory=dict)
    cost: float = 0
    
    def __lt__(self, other):
        return self.cost < other.cost

class CBSPlanner:
    """CBS 多智能体路径规划器"""
    
    def __init__(self):
        self.astar = AStarPlanner()
        self.max_iterations = 1000
        
    async def plan(self, graph: DynamicGraph,
                   starts: List[Tuple[float, float]],
                   goals: List[Tuple[float, float]]) -> Dict[int, List[Tuple[float, float]]]:
        """规划多个智能体的无冲突路径"""
        n_agents = len(starts)
        
        if n_agents == 0:
            return {}
            
        if n_agents == 1:
            path = await self.astar.plan(graph, starts[0], goals[0])
            return {0: path}
            
        # 转换为节点ID
        start_nodes = [graph.get_nearest_node(s) for s in starts]
        goal_nodes = [graph.get_nearest_node(g) for g in goals]
        
        # CBS 主循环
        result = self._cbs_search(graph, start_nodes, goal_nodes)
        
        # 转换为坐标路径
        coord_paths = {}
        for agent_id, node_path in result.items():
            coord_path = graph.path_to_coordinates(node_path)
            if coord_path:
                coord_path[0] = starts[agent_id]
                coord_path[-1] = goals[agent_id]
            coord_paths[agent_id] = coord_path
            
        return coord_paths
        
    async def plan_multi(self, graph: DynamicGraph,
                        start_goal_pairs: List[Tuple[Tuple[float, float], Tuple[float, float]]]) -> List[List[Tuple[float, float]]]:
        """规划多组起点-终点对"""
        starts = [pair[0] for pair in start_goal_pairs]
        goals = [pair[1] for pair in start_goal_pairs]
        
        result = await self.plan(graph, starts, goals)
        
        return [result.get(i, [starts[i], goals[i]]) for i in range(len(starts))]
        
    def _cbs_search(self, graph: DynamicGraph,
                    starts: List[str],
                    goals: List[str]) -> Dict[int, List[str]]:
        """CBS 搜索"""
        n_agents = len(starts)
        
        # 创建根节点
        root = CBSNode()
        root.paths = {}
        
        # 为每个智能体计算初始路径
        for i in range(n_agents):
            path = self._low_level_search(graph, starts[i], goals[i], [])
            if path:
                root.paths[i] = path
            else:
                root.paths[i] = [starts[i], goals[i]]
                
        root.cost = self._calculate_cost(root.paths)
        
        # 开放列表
        open_list = [root]
        heapq.heapify(open_list)
        
        iterations = 0
        
        while open_list and iterations < self.max_iterations:
            iterations += 1
            
            # 取出代价最小的节点
            node = heapq.heappop(open_list)
            
            # 检测冲突
            conflict = self._find_first_conflict(node.paths)
            
            if conflict is None:
                # 无冲突，返回解
                logger.debug(f"CBS 找到解，迭代次数: {iterations}")
                return node.paths
                
            # 为两个冲突智能体分别创建子节点
            for agent in [conflict.agent1, conflict.agent2]:
                # 创建新约束
                new_constraint = Constraint(
                    agent=agent,
                    type=conflict.type,
                    node=conflict.location,
                    node2=conflict.location2,
                    time=conflict.time
                )
                
                # 创建子节点
                child = CBSNode()
                child.constraints = node.constraints + [new_constraint]
                child.paths = dict(node.paths)
                
                # 为受约束的智能体重新规划
                agent_constraints = [c for c in child.constraints if c.agent == agent]
                new_path = self._low_level_search(
                    graph, starts[agent], goals[agent],
                    self._constraints_to_dict(agent_constraints)
                )
                
                if new_path:
                    child.paths[agent] = new_path
                    child.cost = self._calculate_cost(child.paths)
                    heapq.heappush(open_list, child)
                    
        logger.warning(f"CBS 达到最大迭代次数: {self.max_iterations}")
        return root.paths
        
    def _low_level_search(self, graph: DynamicGraph,
                         start: str, goal: str,
                         constraints: List[Dict]) -> Optional[List[str]]:
        """底层搜索（带约束的 A*）"""
        # 将约束转换为集合便于查询
        blocked_vertices = set()
        blocked_edges = set()
        
        for c in constraints:
            if c.get("type") == "vertex":
                blocked_vertices.add((c["node"], c["time"]))
            elif c.get("type") == "edge":
                blocked_edges.add((c["node"], c["node2"], c["time"]))
                
        # 时空 A*
        # (f_score, g_score, time, node, path)
        open_set = [(0, 0, 0, start, [start])]
        heapq.heapify(open_set)
        
        closed_set: Set[Tuple[str, int]] = set()
        max_time = 500
        
        while open_set:
            _, g, t, current, path = heapq.heappop(open_set)
            
            if current == goal:
                return path
                
            state = (current, t)
            if state in closed_set:
                continue
            closed_set.add(state)
            
            if t >= max_time:
                continue
                
            next_t = t + 1
            
            # 等待动作
            if (current, next_t) not in blocked_vertices:
                wait_state = (current, next_t)
                if wait_state not in closed_set:
                    h = graph.heuristic(current, goal)
                    heapq.heappush(open_set, (g + 1 + h, g + 1, next_t, current, path))
                    
            # 移动动作
            for neighbor, weight in graph.get_neighbors(current):
                if (neighbor, next_t) in blocked_vertices:
                    continue
                if (current, neighbor, t) in blocked_edges:
                    continue
                    
                neighbor_state = (neighbor, next_t)
                if neighbor_state in closed_set:
                    continue
                    
                new_g = g + weight
                h = graph.heuristic(neighbor, goal)
                new_path = path + [neighbor]
                heapq.heappush(open_set, (new_g + h, new_g, next_t, neighbor, new_path))
                
        return None
        
    def _find_first_conflict(self, paths: Dict[int, List[str]]) -> Optional[Conflict]:
        """检测第一个冲突"""
        agents = list(paths.keys())
        
        # 找出最长路径长度
        max_len = max(len(p) for p in paths.values()) if paths else 0
        
        for t in range(max_len):
            # 顶点冲突检测
            positions = {}
            for agent in agents:
                path = paths[agent]
                pos = path[min(t, len(path) - 1)]
                
                if pos in positions:
                    return Conflict(
                        type="vertex",
                        agent1=positions[pos],
                        agent2=agent,
                        location=pos,
                        time=t
                    )
                positions[pos] = agent
                
            # 边冲突检测（交换位置）
            if t > 0:
                for i, agent1 in enumerate(agents):
                    for agent2 in agents[i + 1:]:
                        path1 = paths[agent1]
                        path2 = paths[agent2]
                        
                        pos1_prev = path1[min(t - 1, len(path1) - 1)]
                        pos1_curr = path1[min(t, len(path1) - 1)]
                        pos2_prev = path2[min(t - 1, len(path2) - 1)]
                        pos2_curr = path2[min(t, len(path2) - 1)]
                        
                        if pos1_prev == pos2_curr and pos1_curr == pos2_prev:
                            return Conflict(
                                type="edge",
                                agent1=agent1,
                                agent2=agent2,
                                location=pos1_prev,
                                location2=pos1_curr,
                                time=t - 1
                            )
                            
        return None
        
    def _calculate_cost(self, paths: Dict[int, List[str]]) -> float:
        """计算总代价（所有路径长度之和）"""
        return sum(len(p) for p in paths.values())
        
    def _constraints_to_dict(self, constraints: List[Constraint]) -> List[Dict]:
        """转换约束格式"""
        result = []
        for c in constraints:
            result.append({
                "type": c.type,
                "node": c.node,
                "node2": c.node2,
                "time": c.time
            })
        return result