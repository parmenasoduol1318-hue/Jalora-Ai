import { test, expect } from './fixtures/test-fixtures';

/** E2E: Calendar view — month grid renders and event creation requires approval. */
test.describe('Calendar view', () => {
  test('renders the month grid', async ({ authenticatedPage }) => {
    await authenticatedPage
      .locator('.sidebar .nav-item', { hasText: /calendar/i })
      .click();

    await expect(
      authenticatedPage.locator('.view-header h2', { hasText: /calendar/i })
    ).toBeVisible({ timeout: 10000 });
    await expect(authenticatedPage.locator('.cal-grid').first()).toBeVisible();
    await expect(authenticatedPage.locator('.cal-cell').first()).toBeVisible();
  });

  test('keeps an event pending until approval, then shows it on the grid', async ({
    authenticatedPage,
  }) => {
    test.setTimeout(60_000);
    await authenticatedPage
      .locator('.sidebar .nav-item', { hasText: /calendar/i })
      .click();
    await expect(authenticatedPage.locator('.cal-grid').first()).toBeVisible({
      timeout: 10000,
    });

    // Open the New event form and fill it in.
    await authenticatedPage.getByRole('button', { name: /new event/i }).click();
    const form = authenticatedPage.locator('form.schedule-form');
    await expect(form).toBeVisible();

    const now = new Date();
    const day = String(Math.min(now.getDate() + 1, 28)).padStart(2, '0');
    const start = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${day}T10:00`;

    await form.locator('input').first().fill('E2E Calendar Event');
    await form.locator('input[type="datetime-local"]').first().fill(start);
    await form.getByRole('button', { name: /create/i }).click();

    await expect(authenticatedPage.locator('.toast')).toContainText(/awaiting approval/i);
    await expect(
      authenticatedPage.locator('.cal-event', { hasText: 'E2E Calendar Event' })
    ).toHaveCount(0);

    await authenticatedPage
      .locator('.sidebar .nav-item', { hasText: /tasks/i })
      .click();
    const task = authenticatedPage
      .locator('.task-card')
      .filter({ hasText: 'E2E Calendar Event' });
    await expect(task).toBeVisible({ timeout: 10000 });
    await task.getByRole('button', { name: /execution details/i }).click();

    const approval = task.locator('.task-approval').filter({ hasText: 'create_event' });
    await expect(approval.getByRole('button', { name: /^approve$/i })).toBeVisible();
    await approval.getByRole('button', { name: /^approve$/i }).click();
    await expect(approval).toContainText(/approved/i);

    await authenticatedPage
      .locator('.sidebar .nav-item', { hasText: /calendar/i })
      .click();
    await expect(
      authenticatedPage.locator('.cal-event', { hasText: 'E2E Calendar Event' })
    ).toBeVisible({ timeout: 10000 });
  });
});
