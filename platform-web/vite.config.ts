import { defineApplicationConfig } from '@vben/vite-config';

import type { ProxyOptions } from 'vite';
import { viewColors } from './src/design/viewColors';

const localPlatformBackend = process.env.VITE_PLATFORM_BACKEND_TARGET || 'http://127.0.0.1:8000';
const localAuthService = 'http://127.0.0.1:8080';
const localDataService = 'http://127.0.0.1:8082';
const useFilePolling = process.env.VITE_USE_FILE_POLLING === 'true';

const externalMarketProxy: ProxyOptions = {
  changeOrigin: true,
  configure(proxy) {
    proxy.on('start', (req) => {
      delete req.headers.cookie;
      delete req.headers.authorization;
      delete req.headers['proxy-authorization'];
      delete req.headers['x-api-key'];
      delete req.headers['x-csrf-token'];
    });
    proxy.on('proxyRes', (res) => {
      delete res.headers['set-cookie'];
    });
  },
};

export default defineApplicationConfig({
  overrides: {
    css: { postcss: { plugins: [viewColors] } },
    build: {
      manifest: true,
      rollupOptions: {
        maxParallelFileOps: 1,
      },
    },
    optimizeDeps: {
      include: [
        'echarts/core',
        'echarts/charts',
        'echarts/components',
        'echarts/renderers',
        'qrcode',
        '@iconify/iconify',
        'ant-design-vue/es/locale/zh_CN',
        'ant-design-vue/es/locale/en_US',
      ],
    },
    server: {
      port: 4373,
      strictPort: true,
      // Native filesystem events are substantially cheaper on Windows. Enable
      // polling only for network/Docker-mounted workspaces that need it.
      watch: useFilePolling
        ? {
            usePolling: true,
            interval: 1000,
          }
        : undefined,
      proxy: {
        '/login': {
          target: localPlatformBackend,
          changeOrigin: true,
        },
        '/me': {
          target: localPlatformBackend,
          changeOrigin: true,
        },
        '/logout': {
          target: localPlatformBackend,
          changeOrigin: true,
        },
        '/getPermCode': {
          target: localPlatformBackend,
          changeOrigin: true,
        },
        '/health': {
          target: localPlatformBackend,
          changeOrigin: true,
        },
        // Canonical Platform API, including browser identity and Session routes.
        '/api/v1': {
          target: localPlatformBackend,
          changeOrigin: true,
        },
        // Legacy services remain available to unrelated pages during the bounded migration.
        '/api/auth': {
          target: localAuthService,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api\/auth/, ''),
        },
        '/api/data': {
          target: localDataService,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api\/data/, ''),
        },
        '/external-market/okx': {
          ...externalMarketProxy,
          target: 'https://www.okx.com',
          rewrite: (path) =>
            path.replace(new RegExp(`^/external-market/okx`), '/v3/c2c/tradingOrders/books'),
        },
        '/external-market/barker': {
          ...externalMarketProxy,
          target: 'https://app.barker.money',
          headers: {
            accept: 'application/json, text/plain, */*',
            origin: 'https://app.barker.money',
            referer: 'https://app.barker.money/campaigns',
            'user-agent': 'Mozilla/5.0',
          },
          rewrite: (path) => path.replace(new RegExp(`^/external-market/barker`), '/api'),
        },
      },
    },
  },
});
