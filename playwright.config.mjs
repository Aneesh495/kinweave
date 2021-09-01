import { defineConfig } from '@playwright/test';

const port = process.env.KINWEAVE_TEST_PORT || '18765';
const baseURL = 'http://127.0.0.1:' + port;
export default defineConfig({
    testDir: './tests/browser',
    workers: 1,
    timeout: 40_000,
    outputDir: process.env.KINWEAVE_BROWSER_ARTIFACTS || 'test-results',
    use: { baseURL, headless: true, trace: 'on', viewport: { width: 1440, height: 960 } },
    webServer: {
        command: 'python3 -m kinweave.server --port ' + port,
        url: baseURL,
        timeout: 20_000,
        reuseExistingServer: false,
    },
});
