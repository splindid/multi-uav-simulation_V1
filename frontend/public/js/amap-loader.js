(function () {
    'use strict';

    if (window.loadAmapPromise) {
        return; // 已经初始化
    }

    const config = window.__APP_CONFIG__ || {};
    const amapKey = config.amapJsKey || '';
    const securityJsCode = config.amapJsSecurityCode || '';

    window.loadAmapPromise = new Promise((resolve, reject) => {
        if (!amapKey) {
            const err = new Error('AMAP_JS_KEY 未配置，无法加载高德地图');
            console.error(err.message);
            reject(err);
            return;
        }

        if (securityJsCode) {
            window._AMapSecurityConfig = {
                securityJsCode: securityJsCode
            };
        }

        const script = document.createElement('script');
        script.type = 'text/javascript';
        script.async = true;
        script.src = `https://webapi.amap.com/maps?v=2.0&key=${encodeURIComponent(amapKey)}`;

        script.onload = () => {
            if (window.AMap) {
                resolve(window.AMap);
            } else {
                reject(new Error('高德地图脚本已加载但未找到 AMap 对象'));
            }
        };

        script.onerror = () => {
            reject(new Error('高德地图脚本加载失败'));
        };

        document.head.appendChild(script);
    });
})();
