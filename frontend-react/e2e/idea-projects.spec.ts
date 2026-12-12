import { mkdirSync } from 'node:fs';
import type { Page } from '@playwright/test';
import { test, expect } from './fixtures/test-fixtures';

async function prepareFullPageCapture(page: Page) {
  await page.evaluate(() => {
    window.getSelection()?.removeAllRanges();
    const sidebar = document.querySelector<HTMLElement>('.sidebar');
    if (sidebar) sidebar.scrollTop = 0;
    const navigation = document.querySelector<HTMLElement>('.nav-section');
    if (navigation) navigation.scrollTop = 0;
  });
}

test('idea projects can be created, edited, archived, reopened, and survive reload', async ({
  authenticatedPage,
}) => {
  await authenticatedPage.locator('.sidebar .nav-item', { hasText: /idea projects/i }).click();
  await authenticatedPage.getByRole('button', { name: /new idea/i }).click();

  await authenticatedPage.getByTestId('idea-title').fill('Neighborhood garden');
  await authenticatedPage.getByTestId('idea-brief').fill('A shared growing space.');
  await authenticatedPage.getByLabel('Next steps').fill('Ask neighbors to join');
  await authenticatedPage.getByRole('button', { name: /save project/i }).click();

  const projectRow = authenticatedPage.locator('.idea-project-row', {
    hasText: 'Neighborhood garden',
  });
  await expect(projectRow).toBeVisible();
  await authenticatedPage.getByLabel('Next steps').fill('Reserve a location');
  await authenticatedPage.getByRole('button', { name: /save project/i }).click();

  const archiveResponse = authenticatedPage.waitForResponse((response) =>
    response.url().includes('/api/idea-projects/')
    && response.url().endsWith('/archive')
    && response.request().method() === 'POST',
  );
  await authenticatedPage.getByRole('button', { name: /^archive$/i }).click();
  expect((await archiveResponse).status()).toBe(200);
  const archivedProjectsResponse = authenticatedPage.waitForResponse((response) =>
    response.url().includes('/api/idea-projects?include_archived=true')
    && response.request().method() === 'GET',
  );
  await authenticatedPage.getByRole('button', { name: /show archived/i }).click();
  const archivedProjects = await archivedProjectsResponse;
  expect(archivedProjects.status()).toBe(200);
  expect(
    (await archivedProjects.json()).some(
      (project: { title: string; archived: boolean }) =>
        project.title === 'Neighborhood garden' && project.archived,
    ),
  ).toBe(true);
  await expect(projectRow).toContainText('Archived');
  await authenticatedPage.getByRole('button', { name: /^reopen$/i }).click();
  await expect(projectRow).not.toContainText('Archived');

  await authenticatedPage.reload();
  await authenticatedPage.locator('.sidebar .nav-item', { hasText: /idea projects/i }).click();
  await expect(authenticatedPage.locator('.idea-project-row', {
    hasText: 'Neighborhood garden',
  })).toBeVisible();
});

test('starting project development sends the project context to chat', async ({
  authenticatedPage,
}) => {
  await authenticatedPage.locator('.sidebar .nav-item', { hasText: /idea projects/i }).click();
  await authenticatedPage.getByRole('button', { name: /new idea/i }).click();
  await authenticatedPage.getByTestId('idea-title').fill('Solar greenhouse');
  await authenticatedPage.getByTestId('idea-brief').fill('Design a low-cost greenhouse.');
  await authenticatedPage.getByRole('button', { name: /save project/i }).click();

  await authenticatedPage.route('**/api/chat', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: 'data: {"type":"done","reply":"Project started","status":"completed"}\n\n',
    });
  });
  const chatRequest = authenticatedPage.waitForRequest((request) =>
    request.url().includes('/api/chat') && request.method() === 'POST',
  );
  await authenticatedPage.getByRole('button', {
    name: /start developing with jalora/i,
  }).click();
  const body = (await chatRequest).postDataJSON() as {
    idea_project_id?: string;
    message?: string;
  };
  expect(body.idea_project_id).toMatch(/^[a-f0-9]{32}$/i);
  expect(body.message).toContain('Solar greenhouse');
});

test('dashboard scroll journey has eight scenes and opens a real project form', async ({
  authenticatedPage,
}) => {
  await authenticatedPage.locator('.sidebar .nav-item', { hasText: /^dashboard$/i }).click();
  const stage = authenticatedPage.locator('.jalora-journey-stage');
  await expect(stage.locator('.jalora-journey-scenes [role="listitem"]')).toHaveCount(8);
  await authenticatedPage.locator('.content').evaluate((element) => {
    element.scrollTo(0, element.scrollHeight);
  });
  await expect.poll(async () =>
    Number(await stage.evaluate((element) =>
      getComputedStyle(element).getPropertyValue('--sticky-scroll-progress'),
    )),
  ).toBeGreaterThan(0.6);
  await authenticatedPage.locator('.jalora-journey-cta')
    .getByRole('button', { name: /create a project/i }).click();
  await expect(authenticatedPage.getByTestId('idea-title')).toBeVisible();
});

test('dashboard remains visible when local model memory is disabled', async ({
  authenticatedPage,
}) => {
  const pageErrors: string[] = [];
  authenticatedPage.on('pageerror', (error) => pageErrors.push(error.message));
  await authenticatedPage.route('**/api/ollama/memory', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ enabled: false, connected: false }),
    }),
  );

  await authenticatedPage.locator('.sidebar .nav-item', {
    hasText: /^dashboard$/i,
  }).click();

  await expect(authenticatedPage.locator('.dashboard')).toBeVisible();
  await expect(
    authenticatedPage.locator('.dashboard-card')
      .filter({ hasText: 'System health' })
      .getByText('Local model memory monitoring is disabled.'),
  ).toBeVisible();
  expect(pageErrors).toEqual([]);
});

test('scroll journey remains usable on mobile with reduced motion', async ({
  authenticatedPage,
}) => {
  await authenticatedPage.emulateMedia({ reducedMotion: 'reduce' });
  await authenticatedPage.setViewportSize({ width: 390, height: 844 });
  await authenticatedPage.getByRole('button', { name: /menu/i }).click();
  await authenticatedPage.getByRole('navigation', { name: /primary navigation/i })
    .getByRole('button', { name: /^dashboard$/i }).click();
  await expect(authenticatedPage.getByRole('heading', { name: /good to see you/i }))
    .toBeVisible();
  const stage = authenticatedPage.locator('.jalora-journey-stage');
  await expect(stage.locator('.jalora-journey-scenes [role="listitem"]')).toHaveCount(8);
  await expect.poll(async () =>
    Number(await stage.evaluate((element) =>
      getComputedStyle(element).getPropertyValue('--sticky-scroll-progress'),
    )),
  ).toBe(1);
  const contentWidth = await authenticatedPage.locator('.content').evaluate((element) => ({
    client: element.clientWidth,
    scroll: element.scrollWidth,
  }));
  expect(contentWidth.scroll).toBeLessThanOrEqual(contentWidth.client);
});

test('Discover hands a sourced research request to the existing Jalora chat flow', async ({
  authenticatedPage,
}) => {
  await authenticatedPage.locator('.sidebar .nav-item', { hasText: /^discover$/i }).click();
  await expect(authenticatedPage.getByRole('heading', {
    name: /turn a question into a clear picture/i,
  })).toBeVisible();
  await authenticatedPage.getByRole('button', { name: 'Technology' }).click();
  await expect(authenticatedPage.getByRole('button', { name: 'Technology' }))
    .toHaveAttribute('aria-pressed', 'true');
  await authenticatedPage.getByLabel('What would you like to understand?')
    .fill('Recent battery recycling methods');

  await authenticatedPage.route('**/api/chat', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: 'data: {"type":"done","reply":"Research request received","status":"completed"}\n\n',
    });
  });
  const chatRequest = authenticatedPage.waitForRequest((request) =>
    request.url().includes('/api/chat') && request.method() === 'POST',
  );
  await authenticatedPage.getByRole('button', { name: /research with jalora/i }).click();
  const body = (await chatRequest).postDataJSON() as { message?: string };
  expect(body.message).toContain('Recent battery recycling methods');
  expect(body.message).toContain('Focus area: Technology');
  expect(body.message).toContain('cite the exact URLs');
});

test('desktop navigation can collapse without hiding destinations from assistive technology', async ({
  authenticatedPage,
}) => {
  await authenticatedPage.getByRole('button', { name: /collapse navigation/i }).click();
  await expect(authenticatedPage.locator('.app')).toHaveClass(/sidebar-collapsed/);
  await expect(authenticatedPage.locator('#primary-navigation')).toBeVisible();
  await expect(authenticatedPage.locator('#primary-navigation .nav-item'))
    .toHaveCount(19);
  const sidebarWidth = await authenticatedPage.locator('.sidebar').evaluate(
    (element) => element.getBoundingClientRect().width,
  );
  expect(sidebarWidth).toBe(76);
  await authenticatedPage.getByRole('button', { name: /expand navigation/i }).click();
  await expect(authenticatedPage.locator('.app')).not.toHaveClass(/sidebar-collapsed/);
});

test('dashboard and Discover desktop/mobile screenshot evidence', async ({
  authenticatedPage,
}) => {
  const screenshotDir = process.env.JALORA_DESIGN_SCREENSHOT_DIR
    || test.info().outputPath('jalora-visual-evidence');
  mkdirSync(screenshotDir, { recursive: true });

  await authenticatedPage.setViewportSize({ width: 1440, height: 1000 });
  await authenticatedPage.locator('.sidebar .nav-item', { hasText: /^dashboard$/i }).click();
  await expect(authenticatedPage.locator('.dashboard'))
    .toHaveAttribute('data-data-ready', 'true', { timeout: 15_000 });
  await expect(authenticatedPage.getByRole('heading', { name: /good to see you/i }))
    .toBeVisible();
  await prepareFullPageCapture(authenticatedPage);
  await authenticatedPage.screenshot({
    path: `${screenshotDir}/dashboard-desktop.png`,
    animations: 'disabled',
    fullPage: true,
  });

  await authenticatedPage.locator('.sidebar .nav-item', { hasText: /^discover$/i }).click();
  await expect(authenticatedPage.getByRole('heading', {
    name: /turn a question into a clear picture/i,
  })).toBeVisible();
  await prepareFullPageCapture(authenticatedPage);
  await authenticatedPage.screenshot({
    path: `${screenshotDir}/discover-desktop.png`,
    animations: 'disabled',
    fullPage: true,
  });

  await authenticatedPage.setViewportSize({ width: 390, height: 844 });
  await authenticatedPage.getByRole('button', { name: /menu/i }).click();
  await authenticatedPage.getByRole('navigation', { name: /primary navigation/i })
    .getByRole('button', { name: /^dashboard$/i }).click();
  await expect(authenticatedPage.locator('.dashboard'))
    .toHaveAttribute('data-data-ready', 'true', { timeout: 15_000 });
  await prepareFullPageCapture(authenticatedPage);
  await authenticatedPage.screenshot({
    path: `${screenshotDir}/dashboard-mobile.png`,
    animations: 'disabled',
    fullPage: true,
  });

  await authenticatedPage.getByRole('button', { name: /menu/i }).click();
  await authenticatedPage.getByRole('navigation', { name: /primary navigation/i })
    .getByRole('button', { name: /^discover$/i }).click();
  const contentWidth = await authenticatedPage.locator('.content').evaluate((element) => ({
    client: element.clientWidth,
    scroll: element.scrollWidth,
  }));
  expect(contentWidth.scroll).toBeLessThanOrEqual(contentWidth.client);
  await prepareFullPageCapture(authenticatedPage);
  await authenticatedPage.screenshot({
    path: `${screenshotDir}/discover-mobile.png`,
    animations: 'disabled',
    fullPage: true,
  });
});

test('global search navigates to matching Jalora pages', async ({ authenticatedPage }) => {
  const search = authenticatedPage.getByRole('combobox', { name: /search jalora/i });
  await search.fill('discover');
  await expect(authenticatedPage.getByRole('listbox')).toBeVisible();
  await authenticatedPage.getByRole('option', { name: /^discover$/i }).click();
  await expect(authenticatedPage.getByRole('heading', {
    name: /turn a question into a clear picture/i,
  })).toBeVisible();
  await expect(search).toHaveValue('');
});

test('all existing destinations retain distinct screens and visual snapshots', async ({
  authenticatedPage,
}) => {
  test.setTimeout(180_000);
  const screenshotDir = process.env.JALORA_DESIGN_SCREENSHOT_DIR
    || test.info().outputPath('jalora-visual-evidence');
  mkdirSync(screenshotDir, { recursive: true });
  await authenticatedPage.setViewportSize({ width: 1440, height: 1000 });

  const destinations = [
    { view: 'chat', file: 'chat' },
    { view: 'dashboard', file: 'dashboard' },
    { view: 'discover', file: 'discover' },
    { view: 'tasks', file: 'tasks' },
    { view: 'schedules', file: 'schedules' },
    { view: 'calendar', file: 'calendar' },
    { view: 'memory', file: 'memory' },
    { view: 'workspace', file: 'coding-workspace' },
    { view: 'ideaProjects', file: 'projects' },
    { view: 'documents', file: 'documents' },
    { view: 'integrations', file: 'integrations' },
    { view: 'devices', file: 'devices' },
    { view: 'people', file: 'people' },
    { view: 'organizations', file: 'organizations' },
    { view: 'billing', file: 'billing' },
    { view: 'settings', file: 'settings' },
    { view: 'history', file: 'history' },
    { view: 'creative', file: 'creative-studio' },
    { view: 'realEstate', file: 'real-estate' },
  ];

  for (const destination of destinations) {
    const navigationButton = authenticatedPage.locator(
      `.sidebar .nav-item[data-view="${destination.view}"]`,
    );
    await expect(navigationButton).toBeVisible();
    await navigationButton.click();
    await expect(authenticatedPage.locator('.content')).toBeVisible();
    if (destination.view === 'dashboard') {
      await expect(authenticatedPage.locator('.dashboard'))
        .toHaveAttribute('data-data-ready', 'true', { timeout: 15_000 });
      await expect(authenticatedPage.getByRole('heading', { name: /good to see you/i }))
        .toBeVisible();
    } else if (destination.view === 'discover') {
      await expect(authenticatedPage.getByRole('heading', {
        name: /turn a question into a clear picture/i,
      })).toBeVisible();
    } else if (destination.view === 'realEstate') {
      await expect(authenticatedPage.getByRole('heading', { name: /real estate/i }))
        .toBeVisible();
    } else {
      await authenticatedPage.waitForTimeout(500);
    }
    await prepareFullPageCapture(authenticatedPage);
    await authenticatedPage.screenshot({
      path: `${screenshotDir}/${destination.file}-desktop.png`,
      animations: 'disabled',
      fullPage: true,
    });
  }
});

test('all application destinations fit a mobile viewport without horizontal scrolling', async ({
  authenticatedPage,
}) => {
  test.setTimeout(180_000);
  const screenshotDir = process.env.JALORA_DESIGN_SCREENSHOT_DIR
    || test.info().outputPath('jalora-visual-evidence');
  mkdirSync(screenshotDir, { recursive: true });
  await authenticatedPage.setViewportSize({ width: 390, height: 844 });

  const destinations = [
    { view: 'chat', file: 'chat' },
    { view: 'dashboard', file: 'dashboard' },
    { view: 'discover', file: 'discover' },
    { view: 'tasks', file: 'tasks' },
    { view: 'schedules', file: 'schedules' },
    { view: 'calendar', file: 'calendar' },
    { view: 'memory', file: 'memory' },
    { view: 'workspace', file: 'coding-workspace' },
    { view: 'ideaProjects', file: 'projects' },
    { view: 'documents', file: 'documents' },
    { view: 'integrations', file: 'integrations' },
    { view: 'devices', file: 'devices' },
    { view: 'people', file: 'people' },
    { view: 'organizations', file: 'organizations' },
    { view: 'billing', file: 'billing' },
    { view: 'settings', file: 'settings' },
    { view: 'history', file: 'history' },
    { view: 'creative', file: 'creative-studio' },
    { view: 'realEstate', file: 'real-estate' },
  ];

  for (const destination of destinations) {
    await authenticatedPage.getByRole('button', { name: /menu/i }).click();
    await authenticatedPage.locator(
      `.sidebar .nav-item[data-view="${destination.view}"]`,
    ).click();
    const content = authenticatedPage.locator('.content');
    await expect(content).toBeVisible();
    const width = await content.evaluate((element) => ({
      client: element.clientWidth,
      scroll: element.scrollWidth,
    }));
    expect(
      width.scroll,
      `${destination.view} overflows at 390px`,
    ).toBeLessThanOrEqual(width.client);
    if (destination.view === 'dashboard') {
      await expect(authenticatedPage.locator('.dashboard'))
        .toHaveAttribute('data-data-ready', 'true', { timeout: 15_000 });
      await expect(authenticatedPage.getByRole('heading', { name: /good to see you/i }))
        .toBeVisible();
    } else if (destination.view === 'discover') {
      await expect(authenticatedPage.getByRole('heading', {
        name: /turn a question into a clear picture/i,
      })).toBeVisible();
    } else {
      await authenticatedPage.waitForTimeout(300);
    }
    await prepareFullPageCapture(authenticatedPage);
    await authenticatedPage.screenshot({
      path: `${screenshotDir}/${destination.file}-mobile.png`,
      animations: 'disabled',
      fullPage: true,
    });
  }
});
