import { test, expect } from '@playwright/test';

test('configured issue database authenticates', async ({ page }) => {
  const base = process.env.ODOO_BASE_URL;
  const db = process.env.ODOO_DB;
  if (!base || !db || !/_i\d+$/.test(db)) throw new Error('Run through odoo-agent-evidence.sh');
  await page.goto(`${base}/web/login?db=${encodeURIComponent(db)}`);
  await page.locator('[name="login"]').fill(process.env.ODOO_AGENT_ADMIN_LOGIN ?? 'admin');
  await page.locator('[name="password"]').fill(process.env.ODOO_AGENT_ADMIN_PASSWORD ?? '123');
  await page.locator('button[type="submit"]').click();
  await expect(page).not.toHaveURL(/\/web\/login/);
  const reply = await page.request.post(`${base}/web/session/get_session_info`, {
    data: { jsonrpc: '2.0', method: 'call', params: {}, id: 1 },
  });
  const session = (await reply.json()).result;
  expect(session.uid).toBeGreaterThan(0);
  expect(session.db).toBe(db);
});
