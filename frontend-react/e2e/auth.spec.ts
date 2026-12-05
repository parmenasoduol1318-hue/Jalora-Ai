import { test, expect } from './fixtures/test-fixtures';

/** E2E: Login flow — register via UI, then log in. */
test.describe('Authentication', () => {
  test('public property discovery is available before sign-in', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('button', {
      name: 'Explore public properties',
    }).click();
    await expect(page.getByRole('region', {
      name: 'Public property discovery',
    })).toBeVisible();
    await expect(page.getByPlaceholder('City, title or property')).toBeVisible();
    await expect(page.getByText(/public active Jalora listings only/i)).toBeVisible();
  });

  test('user can register and log in via the UI', async ({ page }) => {
    const email = `login-${Date.now()}@test.com`;
    const password = 'LoginPass123!';

    await page.goto('/');
    await page.getByRole('link', { name: /sign up|register/i }).click();

    await page.fill('input[name="name"]', 'Login User');
    await page.fill('input[name="email"]', email);
    await page.fill('input[name="password"]', password);
    await page.getByRole('button', { name: /sign up|register|create/i }).click();

    await page.waitForSelector('#btn-logout', { timeout: 15000 });
  });

  test('login with valid credentials works', async ({ page, request, testEmail, testPassword }) => {
    // Register the user via API first so login has valid credentials.
    await request.post('/api/auth/register', {
      data: { email: testEmail, password: testPassword, name: 'E2E Test' },
    });

    await page.goto('/');

    // Click sign-in if on landing page.
    const signInBtn = page.getByRole('button', { name: /sign in|log in/i }).last();
    if (await signInBtn.isVisible()) {
      await signInBtn.click();
    }

    await page.fill('input[name="email"]', testEmail);
    await page.fill('input[name="password"]', testPassword);
    await signInBtn.click();

    // Wait for the chat input to appear, confirming login succeeded.
    await page.waitForSelector(
      '#composer, textarea[placeholder*="Ask Jalora"], input[placeholder*="Message"], textarea, input[type="text"]',
      {
      timeout: 15000,
      },
    );
  });

  test('login with wrong password shows error', async ({ page }) => {
    await page.goto('/');
    const signInBtn = page.getByRole('button', { name: /sign in|log in/i });
    if (await signInBtn.isVisible()) {
      await signInBtn.click();
    }

    await page.fill('input[name="email"]', 'wrong@test.com');
    await page.fill('input[name="password"]', 'wrongpassword');
    await page.getByRole('button', { name: /sign in|log in/i }).click();

    // Should see an error message.
    await expect(page.locator('text=/invalid|error|wrong/i')).toBeVisible({ timeout: 10000 });
  });

  test('restores an expired session and keeps logout revoked after reload', async ({ page }) => {
    const email = `session-${Date.now()}@test.com`;
    const password = 'SessionPass123!';

    await page.goto('/');
    await page.getByRole('link', { name: /sign up|register/i }).click();
    await page.fill('input[name="name"]', 'Session User');
    await page.fill('input[name="email"]', email);
    await page.fill('input[name="password"]', password);
    await page.getByRole('button', { name: /create account|sign up|register/i }).click();
    await page.waitForSelector('#btn-logout', { timeout: 15000 });

    expect(await page.evaluate(() => document.cookie)).not.toContain('jalora_refresh');
    await page.evaluate(() => localStorage.setItem('jalora_token', 'expired.invalid.token'));
    const secondTab = await page.context().newPage();
    await Promise.all([page.reload(), secondTab.goto('/')]);
    await page.waitForSelector('#btn-logout', { timeout: 15000 });
    await secondTab.waitForSelector('#btn-logout', { timeout: 15000 });
    expect(await page.evaluate(() => localStorage.getItem('jalora_token')))
      .not.toBe('expired.invalid.token');

    await page.locator('#btn-logout').click();
    await page.waitForSelector('input[name="email"]', { timeout: 10000 });
    await secondTab.waitForSelector('input[name="email"]', { timeout: 10000 });
    await Promise.all([page.reload(), secondTab.reload()]);
    await Promise.all([
      page.waitForSelector('input[name="email"]', { timeout: 10000 }),
      secondTab.waitForSelector('input[name="email"]', { timeout: 10000 }),
    ]);
    await secondTab.close();
  });
});
