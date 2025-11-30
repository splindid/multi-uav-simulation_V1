/**
 * WebSocket 通信模块
 */
class WebSocketClient {
    constructor(url) {
        this.url = url;
        this.ws = null;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;
        this.reconnectInterval = 3000;
        this.messageHandlers = new Map();
        this.isConnected = false;
    }
    
    connect() {
        return new Promise((resolve, reject) => {
            try {
                this.ws = new WebSocket(this.url);
                
                this.ws.onopen = () => {
                    console.log('WebSocket 已连接');
                    this.isConnected = true;
                    this.reconnectAttempts = 0;
                    this._emit('connected');
                    resolve();
                };
                
                this.ws.onclose = (event) => {
                    console.log('WebSocket 已断开', event.code, event.reason);
                    this.isConnected = false;
                    this._emit('disconnected');
                    this._tryReconnect();
                };
                
                this.ws.onerror = (error) => {
                    console.error('WebSocket 错误:', error);
                    this._emit('error', error);
                    reject(error);
                };
                
                this.ws.onmessage = (event) => {
                    this._handleMessage(event.data);
                };
                
            } catch (error) {
                console.error('WebSocket 连接失败:', error);
                reject(error);
            }
        });
    }
    
    _handleMessage(data) {
        try {
            const message = JSON.parse(data);
            const type = message.type;
            
            // 触发对应类型的处理器
            if (this.messageHandlers.has(type)) {
                this.messageHandlers.get(type).forEach(handler => {
                    handler(message.data);
                });
            }
            
            // 触发通用消息处理器
            this._emit('message', message);
            
        } catch (error) {
            console.error('消息解析错误:', error, data);
        }
    }
    
    _tryReconnect() {
        if (this.reconnectAttempts >= this.maxReconnectAttempts) {
            console.error('WebSocket 重连失败，已达到最大尝试次数');
            this._emit('reconnect_failed');
            return;
        }
        
        this.reconnectAttempts++;
        console.log(`WebSocket 重连中... (${this.reconnectAttempts}/${this.maxReconnectAttempts})`);
        
        setTimeout(() => {
            this.connect().catch(() => {});
        }, this.reconnectInterval);
    }
    
    send(type, data) {
        if (!this.isConnected) {
            console.warn('WebSocket 未连接，无法发送消息');
            return false;
        }
        
        const message = JSON.stringify({ type, ...data });
        this.ws.send(message);
        return true;
    }
    
    sendChat(content) {
        return this.send('chat', { content });
    }
    
    sendAddVehicle(position) {
        return this.send('add_vehicle', { position });
    }
    
    sendRemoveVehicle(vehicleId) {
        return this.send('remove_vehicle', { vehicle_id: vehicleId });
    }
    
    sendPlayerPosition(position) {
        return this.send('player_position', { position });
    }
    
    sendSetMode(mode) {
        return this.send('set_mode', { mode });
    }
    
    sendManualTask(vehicleId, target) {
        return this.send('manual_task', { vehicle_id: vehicleId, target });
    }

    sendRoutingMode(mode) {
        return this.send('routing_mode', { mode });
    }
    
    on(type, handler) {
        if (!this.messageHandlers.has(type)) {
            this.messageHandlers.set(type, []);
        }
        this.messageHandlers.get(type).push(handler);
    }
    
    off(type, handler) {
        if (this.messageHandlers.has(type)) {
            const handlers = this.messageHandlers.get(type);
            const index = handlers.indexOf(handler);
            if (index > -1) {
                handlers.splice(index, 1);
            }
        }
    }
    
    _emit(type, data) {
        if (this.messageHandlers.has(type)) {
            this.messageHandlers.get(type).forEach(handler => {
                handler(data);
            });
        }
    }
    
    close() {
        if (this.ws) {
            this.ws.close();
            this.ws = null;
        }
    }
}

// 创建全局实例
window.wsClient = new WebSocketClient('ws://localhost:8765');