import { test, expect } from './fixtures/test-fixtures';

test.describe('Account settings', () => {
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
});
