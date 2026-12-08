import { defineConfig } from '@playwright/test';
import original from '../playwright.platform-visual.config';
const servers = Array.isArray(original.webServer) ? original.webServer : [original.webServer!];
export default defineConfig({
  ...original,
  testDir: '../e2e/platform-visual',
  use: {
    ...original.use,
    launchOptions: { executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' },
  },
  webServer: servers.map((entry, index) =>
    index === 2
      ? {
          ...entry,
          timeout: 30000,
          command: 'node .codex/funding-static-e2e.cjs',
        }
      : entry,
  ),
});
