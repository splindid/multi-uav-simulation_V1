/**
 * Express 服务器
 */
const express = require('express');
const path = require('path');
const WebSocket = require('ws');
const dotenv = require('dotenv');

// 加载根目录下的环境变量（支持 .env 和 .env.local）
const rootDir = path.resolve(__dirname, '..');
dotenv.config({ path: path.join(rootDir, '.env') });
dotenv.config({ path: path.join(rootDir, '.env.local') });

const app = express();
const PORT = 3000;

const AMAP_JS_KEY = process.env.AMAP_JS_KEY || '';
const AMAP_JS_SECURITY_CODE = process.env.AMAP_JS_SECURITY_CODE || '';

if (!AMAP_JS_KEY) {
    console.warn('⚠️ 未设置 AMAP_JS_KEY，前端将无法加载高德地图');
}

// 静态文件服务
app.use(express.static(path.join(__dirname, 'public')));

// 向前端暴露配置脚本
app.get('/config.js', (_req, res) => {
    res.set('Content-Type', 'application/javascript');
    res.set('Cache-Control', 'no-store');
    const config = {
        amapJsKey: AMAP_JS_KEY,
        amapJsSecurityCode: AMAP_JS_SECURITY_CODE
    };
    res.send(`window.__APP_CONFIG__ = ${JSON.stringify(config)};`);
});

// 启动 HTTP 服务器
const server = app.listen(PORT, () => {
    console.log(`前端服务器运行在 http://localhost:${PORT}`);
});

// WebSocket 代理（可选，用于调试）
const wss = new WebSocket.Server({ server, path: '/ws-proxy' });

wss.on('connection', (ws) => {
    console.log('WebSocket 代理连接');
    
    // 连接到后端
    const backendWs = new WebSocket('ws://localhost:8765');
    
    backendWs.on('open', () => {
        console.log('已连接到后端');
    });
    
    backendWs.on('message', (data) => {
        ws.send(data);
    });
    
    ws.on('message', (data) => {
        backendWs.send(data);
    });
    
    ws.on('close', () => {
        backendWs.close();
    });
    
    backendWs.on('close', () => {
        ws.close();
    });
});