import { test, expect } from './fixtures/test-fixtures';

test.describe('Responsive navigation', () => {
  test('global back arrow returns to the previous app page', async ({
    authenticatedPage: page,
  }) => {
    const backButton = page.getByRole('button', { name: 'Back to previous page' });
    const navigation = page.getByRole('navigation', { name: 'Primary navigation' });
    await expect(backButton).toBeDisabled();

    await page.locator('.quick-action.more').click();
    await expect(backButton).toBeEnabled();
    await backButton.click();
    await expect(page.locator('.prompt-dialog')).toHaveCount(0);
    await expect(backButton).toBeDisabled();

    await navigation.getByRole('button', { name: 'Dashboard' }).click();
    await expect(page.locator('.page-heading')).toHaveText('Dashboard');
    await expect(backButton).toBeEnabled();

    await backButton.click();
    await expect(navigation.getByRole('button', { name: 'Chats' }))
      .toHaveAttribute('aria-current', 'page');
    await expect(backButton).toBeDisabled();
  });

  test('context sidebar closes when resizing from desktop to mobile', async ({
    authenticatedPage: page,
  }) => {
    const contextToggle = page.getByRole('button', { name: /context/i });
    await expect(contextToggle).toHaveAttribute('aria-expanded', 'true');

    await page.setViewportSize({ width: 390, height: 844 });

    await expect(contextToggle).toHaveAttribute('aria-expanded', 'false');
    await expect(page.locator('.app')).not.toHaveClass(/with-context/);
  });

  test('mobile navigation sidebar scrolls to the profile and final actions', async ({
    authenticatedPage: page,
  }) => {
    await page.setViewportSize({ width: 390, height: 500 });
    await page.getByRole('button', { name: 'Menu', exact: true }).click();

    const sidebar = page.locator('aside.sidebar');
    const dimensions = await sidebar.evaluate((element) => ({
      clientHeight: element.clientHeight,
      scrollHeight: element.scrollHeight,
    }));
    expect(dimensions.scrollHeight).toBeGreaterThan(dimensions.clientHeight);

    const bounds = await sidebar.boundingBox();
    if (!bounds) throw new Error('Sidebar is not visible after opening the mobile menu.');
    await page.mouse.move(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
    await page.mouse.wheel(0, 1000);
    await expect.poll(() => sidebar.evaluate((element) => element.scrollTop))
      .toBeGreaterThan(0);
    await expect(page.getByRole('button', { name: /stop all agents/i })).toBeVisible();
  });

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
