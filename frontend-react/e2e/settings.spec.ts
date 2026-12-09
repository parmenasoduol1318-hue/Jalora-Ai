import { test, expect } from './fixtures/test-fixtures';

test.describe('Account settings', () => {
  test('does not mark the backend unreachable for structured degraded health', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.setViewportSize({ width: 390, height: 844 });
    await authenticatedPage.route('**/api/health', (route) =>
      route.fulfill({
        status: 503,
        contentType: 'application/json',
        body: JSON.stringify({
          status: 'degraded',
          version: '0.1.0',
          env: 'test',
          database: 'ok',
          providers: {},
          warnings: [],
          timestamp: new Date().toISOString(),
          capabilities: { redis: 'error: ConnectionError', storage: 'ok' },
        }),
      }),
    );
    await authenticatedPage.reload();

    await expect(authenticatedPage.locator('#composer')).toBeVisible();
    await expect(authenticatedPage.locator('.backend-down-banner')).toHaveCount(0);
  });

  test('shows AI providers when health reports degraded dependencies', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.route('**/api/health', (route) =>
      route.fulfill({
        status: 503,
        contentType: 'application/json',
        body: JSON.stringify({
          status: 'degraded',
          version: '0.1.0',
          env: 'test',
          database: 'ok',
          providers: {},
          warnings: [],
          timestamp: new Date().toISOString(),
          capabilities: { redis: 'error: ConnectionError', storage: 'ok' },
        }),
      }),
    );
    await authenticatedPage
      .locator('.sidebar .nav-item', { hasText: /settings/i })
      .click();

    await expect(authenticatedPage.getByText('openai', { exact: true })).toBeVisible();
  });

  test('persists the selected interface language across browser reloads', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage
      .locator('.sidebar .nav-item', { hasText: /settings/i })
      .click();

    const savedSettings = authenticatedPage.waitForResponse((response) =>
      response.url().endsWith('/api/settings')
      && response.request().method() === 'PATCH',
    );
    await authenticatedPage.getByRole('button', { name: 'Kiswahili' }).click();
    expect((await savedSettings).ok()).toBe(true);

    await authenticatedPage.evaluate(() => localStorage.removeItem('jalora_locale'));
    await authenticatedPage.reload();
    await expect.poll(() =>
      authenticatedPage.evaluate(() => localStorage.getItem('jalora_locale')),
    ).toBe('sw');

    await authenticatedPage
      .locator('.sidebar .nav-item', { hasText: /settings|mipangilio/i })
      .click();
    await expect(
      authenticatedPage.getByRole('button', { name: 'Kiswahili' }),
    ).toHaveClass(/primary/);
    await expect(
      authenticatedPage.getByRole('button', { name: 'English' }),
    ).not.toHaveClass(/primary/);
  });

  test('shows integration providers when health reports degraded dependencies', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.route('**/api/health', (route) =>
      route.fulfill({
        status: 503,
        contentType: 'application/json',
        body: JSON.stringify({
          status: 'degraded',
          version: '0.1.0',
          env: 'test',
          database: 'ok',
          providers: {},
          warnings: [],
          timestamp: new Date().toISOString(),
          capabilities: { redis: 'error: ConnectionError', storage: 'ok' },
        }),
      }),
    );
    await authenticatedPage
      .locator('.sidebar .nav-item', { hasText: /integrations/i })
      .click();

    await expect(
      authenticatedPage.getByText('Local address book (feeds SMS/calls/email).'),
    ).toBeVisible();
  });

  test('shows registered task agents in Integrations', async ({ authenticatedPage }) => {
    await authenticatedPage.route('**/api/capabilities', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          capabilities: [],
          agents: [{
            name: 'Calendar agent',
            action_type: 'calendar',
            permission_label: 'read/write',
            description: 'Creates and updates calendar events.',
            requires_internet: true,
            requires_approval: true,
            tags: ['calendar'],
          }],
        }),
      }),
    );
    await authenticatedPage
      .locator('.sidebar .nav-item', { hasText: /integrations/i })
      .click();

    await expect(authenticatedPage.getByText('Registered task agents')).toBeVisible();
    await expect(authenticatedPage.getByText('Calendar agent')).toBeVisible();
    await expect(authenticatedPage.getByText('internet required')).toBeVisible();
  });

  test('explains cloud-first automatic provider routing in Settings', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage
      .locator('.sidebar .nav-item', { hasText: /settings/i })
      .click();

    await expect(
      authenticatedPage.getByText(/Automatic routing tries configured cloud providers first/),
    ).toBeVisible();
  });

  test('keeps Ollama disconnected until the user explicitly connects it', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.locator('.sidebar .nav-item[data-view="settings"]').click();
    const ollamaRow = authenticatedPage
    .locator('.provider-row')
    .filter({ hasText: 'ollama' });
    await expect(ollamaRow.getByRole('button', { name: 'Connect' })).toBeVisible();

    const connected = authenticatedPage.waitForResponse((response) =>
    response.url().endsWith('/api/settings')
    && response.request().method() === 'PATCH',
    );
    await ollamaRow.getByRole('button', { name: 'Connect' }).click();
    expect((await connected).ok()).toBe(true);
    await expect(ollamaRow.getByRole('button', { name: 'Disconnect' })).toBeVisible();

    const disconnected = authenticatedPage.waitForResponse((response) =>
    response.url().endsWith('/api/settings')
    && response.request().method() === 'PATCH',
    );
    await ollamaRow.getByRole('button', { name: 'Disconnect' }).click();
    expect((await disconnected).ok()).toBe(true);
    await expect(ollamaRow.getByRole('button', { name: 'Connect' })).toBeVisible();
  });

  test('settings section navigation jumps to the real configuration controls', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.locator('.sidebar .nav-item[data-view="settings"]').click();
    const settingsNav = authenticatedPage.getByRole('navigation', {
      name: /settings sections/i,
    });
    await expect(settingsNav.getByRole('link')).toHaveCount(9);
    await settingsNav.getByRole('link', { name: 'Appearance' }).click();
    await expect(authenticatedPage.locator('#settings-appearance')).toBeInViewport();
    await expect(authenticatedPage).toHaveURL(/#settings-appearance$/);
  });
});
