import { test as base, expect, Page } from '@playwright/test';

// Re-export expect for convenience.
export { expect } from '@playwright/test';

interface TestFixtures {
  testEmail: string;
  testPassword: string;
  authenticatedPage: Page;
}

export const test = base.extend<TestFixtures>({
  // Generate a unique email/password pair for each test.
  testEmail: [async ({}, use) => { await use(`e2e-${Date.now()}@test.com`); }, { scope: 'test' }],
  testPassword: [async ({}, use) => { await use('TestPass123!'); }, { scope: 'test' }],

  // Register + log in once per test, returning an authenticated page.
  authenticatedPage: [
    async ({ page, request, testEmail, testPassword }, use) => {
      // Register via API.
      const registration = await request.post('/api/auth/register', {
        data: { email: testEmail, password: testPassword, name: 'E2E Test' },
      });
      if (!registration.ok()) {
        throw new Error(`Test account registration failed: ${await registration.text()}`);
      }

      // Log in through the UI.
      await page.goto('/', { waitUntil: 'domcontentloaded' });
      const signInBtn = page.getByRole('button', { name: /sign in|log in|login/i });
      if (await signInBtn.isVisible()) {
        await signInBtn.click();
      }

      await page.fill('input[name="email"]', testEmail);
      await page.fill('input[name="password"]', testPassword);
      const submitBtn = page.getByRole('button', { name: /sign in|log in/i }).last();
      await submitBtn.click();

      // The login form itself has a text input for MFA, so broad text-input
      // selectors can return before authentication has completed.
      await page.locator('#composer').waitFor({ state: 'visible', timeout: 30000 });
      await use(page);
    },
    { scope: 'test' },
  ],
});
