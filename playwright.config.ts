import { defineConfig } from '@playwright/test';

// Agent instances are per-issue. Never hardcode 8069 or the template database
// in a spec — odoo-agent-evidence.sh exports these for the run.
const baseURL = process.env.ODOO_BASE_URL;
const db = process.env.ODOO_DB;

if (!db || !baseURL) {
  throw new Error(
    'ODOO_DB or ODOO_BASE_URL is not set. Run specs through scripts/odoo-agent-evidence.sh ' +
    'so they target the issue instance and not the template database.',
  );
}

export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  reporter: [['list'], ['html', { open: 'never' }]],
  timeout: 120_000,
  expect: { timeout: 15_000 },

  use: {
    baseURL,
    ...(process.env.ODOO_BROWSER_CHANNEL ? { channel: process.env.ODOO_BROWSER_CHANNEL } : {}),
    // 'on' rather than 'retain-on-failure': the success video is the
    // deliverable, so it has to survive a passing run.
    video: 'on',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    actionTimeout: 20_000,
    // Odoo's own JS throws benign console errors; don't fail the run on them.
    ignoreHTTPSErrors: true,
  },

  projects: [
    {
      name: 'odoo',
      use: {
        // Wider than default so list views don't collapse to mobile layout.
        viewport: { width: 1600, height: 900 },
        storageState: undefined,
      },
    },
  ],
});

// Helper for specs: the login URL for this run's database.
export const loginURL = `${baseURL}/web/login?db=${db}&debug=1`;
