/**
 * 主入口文件
 */
(function() {
    'use strict';
    
    // 应用状态
    const appState = {
        initialized: false,
        mapReady: false,
        wsConnected: false
    };
    
    // 初始化应用
    async function initApp() {
        console.log('初始化多无人车智能仿真系统...');
        
        // 显示加载
        window.uiManager.showLoading('正在初始化系统...');
        
        try {
            // 初始化 UI
            window.uiManager.init();
            
            // 初始化地图
            await initMap();
            
            // 初始化 WebSocket
            await initWebSocket();
            
            // 隐藏加载
            window.uiManager.hideLoading();
            
            appState.initialized = true;
            console.log('系统初始化完成');
            
        } catch (error) {
            console.error('系统初始化失败:', error);
            window.uiManager.hideLoading();
            window.uiManager.showToast('系统初始化失败，请刷新页面重试', 5000);
        }
    }
    
    // 初始化地图
    async function initMap() {
        try {
            if (window.loadAmapPromise) {
                await window.loadAmapPromise;
            } else {
                console.warn('未检测到 loadAmapPromise，将尝试直接使用现有的 AMap 对象');
            }

            if (typeof AMap === 'undefined') {
                throw new Error('高德地图 API 未加载');
            }
            
            window.mapManager.init();
            appState.mapReady = true;
            console.log('地图初始化成功');
        } catch (error) {
            console.error('地图初始化失败:', error);
            throw error;
        }
    }
    
    // 初始化 WebSocket
    function initWebSocket() {
        return new Promise((resolve, reject) => {
            const ws = window.wsClient;
            
            // 连接事件
            ws.on('connected', () => {
                appState.wsConnected = true;
                window.uiManager.updateConnectionStatus(true);
                window.uiManager.showToast('已连接到服务器');
                resolve();
            });
            
            // 断开事件
            ws.on('disconnected', () => {
                appState.wsConnected = false;
                window.uiManager.updateConnectionStatus(false);
                window.uiManager.showToast('与服务器断开连接', 3000);
            });
            
            // 错误事件
            ws.on('error', (error) => {
                console.error('WebSocket 错误:', error);
            });
            
            // 重连失败
            ws.on('reconnect_failed', () => {
                window.uiManager.showToast('无法连接到服务器，请检查后端是否启动', 5000);
            });
            
            // 初始化数据
            ws.on('init', (data) => {
                handleInitData(data);
            });
            
            // 车辆更新
            ws.on('vehicles_update', (data) => {
                window.vehicleManager.updateVehicles(data);
            });
            
            // 车辆添加
            ws.on('vehicle_added', (data) => {
                window.vehicleManager.addVehicle(data);
                window.uiManager.showToast(`车辆 ${data.id.substring(0, 8)} 已添加`);
            });
            
            // 车辆移除
            ws.on('vehicle_removed', (data) => {
                window.vehicleManager.removeVehicle(data.vehicle_id);
            });
            
            // 路径更新
            ws.on('paths_update', (data) => {
                window.vehicleManager.updatePaths(data);
            });
            
            // 交通更新
            
            // 聊天响应
            ws.on('chat_response', (data) => {
                handleChatResponse(data);
            });

            // 系统提示
            ws.on('system_message', (data) => {
                if (data?.message) {
                    window.uiManager.addChatMessage('system', data.message);
                }
            });
            
            // 模式切换
            ws.on('mode_change', (data) => {
                handleModeChange(data);
            });

            // 地图聚焦
            ws.on('map_focus', (data) => {
                if (data?.center) {
                    window.mapManager.setCenter(data.center);
                    if (window.mapManager.map) {
                        window.mapManager.map.setZoom(14);
                    }
                }
            });

            // 路径偏好
            ws.on('routing_mode', (data) => {
                if (data?.mode) {
                    window.uiManager.setRoutingMode(data.mode);
                    const toast = data.mode === 'gaode'
                        ? '已切换到真实道路规划'
                        : '已切换到内部规划';
                    window.uiManager.showToast(toast, 2000);
                }
            });
            
            // 错误消息
            ws.on('error', (data) => {
                window.uiManager.addChatMessage('system', `错误: ${data.message}`);
            });
            
            // 开始连接
            window.uiManager.showLoading('正在连接服务器...');
            
            ws.connect().catch((error) => {
                console.warn('初始连接失败，将自动重试');
                // 不 reject，让重连机制处理
                resolve();
            });
            
            // 设置超时
            setTimeout(() => {
                if (!appState.wsConnected) {
                    resolve(); // 超时也 resolve，允许继续
                }
            }, 5000);
        });
    }
    
    // 处理初始化数据
    function handleInitData(data) {
        console.log('收到初始化数据:', data);
        
        // 更新地图中心
        if (data.mapCenter) {
            window.mapManager.setCenter(data.mapCenter);
        }
        if (data.routingMode) {
            window.uiManager.setRoutingMode(data.routingMode);
        }
        
        // 初始化车辆
        if (data.vehicles && data.vehicles.length > 0) {
            window.vehicleManager.updateVehicles(data.vehicles);
        }
        
        window.uiManager.addChatMessage('system', '系统已就绪，可以开始操作');
    }
    // 处理聊天响应
    function handleChatResponse(data) {
        const { original, parsed, timestamp } = data;
        
        let responseText = '';
        
        if (parsed.success) {
            responseText = parsed.message || '任务已接收';
            
            // 添加任务详情
            if (parsed.task_type) {
                responseText += `\n任务类型: ${getTaskTypeName(parsed.task_type)}`;
            }
            if (parsed.target_name) {
                responseText += `\n目标: ${parsed.target_name}`;
            }
            if (parsed.vehicle_count) {
                responseText += `\n车辆数量: ${parsed.vehicle_count}`;
            }
        } else {
            responseText = parsed.message || '无法理解您的命令，请重新输入';
        }
        
        window.uiManager.addChatMessage('assistant', responseText, { parsed });
    }
    
    // 获取任务类型名称
    function getTaskTypeName(type) {
        const names = {
            'goto': '前往目标',
            'surround': '包围目标',
            'chase': '追击目标',
            'search': '区域搜索',
            'patrol': '路线巡逻'
        };
        return names[type] || type;
    }
    
    // 处理模式切换
    function handleModeChange(data) {
        const { mode, vehicles } = data;
        
        if (mode === 'chase') {
            window.uiManager.addChatMessage('system', 
                `追击模式已启动，${vehicles ? vehicles.length : 0} 辆车参与追击`);
        }
        
        // 更新 UI
        const modeSelect = document.getElementById('mode-select');
        if (modeSelect && mode) {
            modeSelect.value = mode === 'chase' ? 'adversarial' : mode;
        }
    }
    
    // 页面加载完成后初始化
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initApp);
    } else {
        initApp();
    }
    
    // 页面卸载时清理
    window.addEventListener('beforeunload', () => {
        if (window.wsClient) {
            window.wsClient.close();
        }
    });
    
    // 暴露调试接口
    window.debugApp = {
        getState: () => appState,
        getVehicles: () => window.vehicleManager.getAllVehicles(),
        sendCommand: (cmd) => window.wsClient.sendChat(cmd),
        addTestVehicles: (count = 3) => {
            for (let i = 0; i < count; i++) {
                setTimeout(() => {
                    window.wsClient.sendAddVehicle(null);
                }, i * 200);
            }
        }
    };
    
})();