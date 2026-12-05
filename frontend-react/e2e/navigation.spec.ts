import { test, expect } from './fixtures/test-fixtures';

test.describe('Responsive navigation', () => {
  test('mobile menu exposes the current view and closes accessibly', async ({
    authenticatedPage: page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });

    const menuButton = page.getByRole('button', { name: 'Menu', exact: true });
    const sidebar = page.locator('aside.sidebar');
    const navigation = page.getByRole('navigation', { name: 'Primary navigation' });

    await expect(menuButton).toHaveAttribute('aria-expanded', 'false');
    await expect(sidebar).toHaveAttribute('aria-hidden', 'true');
    await expect(sidebar).toHaveAttribute('inert', '');

    await menuButton.click();
    await expect(menuButton).toHaveAttribute('aria-expanded', 'true');
    await expect(sidebar).not.toHaveAttribute('aria-hidden', 'true');
    await expect(navigation.getByRole('button', { name: 'Chats' })).toBeFocused();
    await expect(navigation.getByRole('button', { name: 'Chats' }))
      .toHaveAttribute('aria-current', 'page');

    await page.keyboard.press('Escape');
    await expect(menuButton).toHaveAttribute('aria-expanded', 'false');
    await expect(menuButton).toBeFocused();

    await menuButton.click();
    const settingsButton = page.locator('#primary-navigation .nav-item')
      .filter({ hasText: /^Settings$/ });
    await settingsButton.click();
    await expect(settingsButton).toHaveAttribute('aria-current', 'page');
    await expect(menuButton).toHaveAttribute('aria-expanded', 'false');
    await expect(menuButton).toBeFocused();
    await expect(page.locator('.page-heading')).toHaveText('Settings');
  });
});
