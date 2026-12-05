import { test, expect, Page } from '@playwright/test';

/**
 * E2E regressions for the reported issues:
 *   1. History page is reachable on desktop AND on narrow screens
 *      (the sidebar used to be display:none <= 820px with no fallback).
 *   2. The Workspace view has a "Start coding" button that sends the
 *      requirements description to the coding agent and keeps the run in the
 *      Workspace agent pane (it must not hand off to the Chat view).
 *   3. The Schedules view renders content (used to be a blank screen on the
 *      stale production build).
 */
async function loginFromApi(page: Page, request: any, tag: string) {
  const email = `${tag}-${Date.now()}@test.com`;
  const resp = await request.post('/api/auth/register', {
    data: { email, password: 'TestPass123!', name: 'E2E' },
  });
  const body = await resp.json();
  if (!body.access_token) throw new Error('register failed: ' + JSON.stringify(body));
  await page.addInitScript((tk: string) => {
    localStorage.setItem('jalora_token', tk);
  }, body.access_token);
  await page.goto('/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('.sidebar, #composer, textarea', { timeout: 20000 });
}

async function approveWorkspaceAction(page: Page, banner: ReturnType<Page['locator']>) {
  const approvalResponse = page.waitForResponse((response) => {
    const pathname = new URL(response.url()).pathname;
    return /^\/api\/approvals\/[^/]+\/approve$/.test(pathname)
      && response.request().method() === 'POST';
  });
  await banner.locator('.btn.primary').click();
  const response = await approvalResponse;
  expect(response.ok()).toBeTruthy();
  expect((await response.json()).status).toBe('completed');
}

test('slow chat responses explain that Jalora is still working', async ({ page, request }) => {
  test.setTimeout(90_000);
  await loginFromApi(page, request, 'slow-chat');

  let releaseReply!: () => void;
  const pendingReply = new Promise<void>((resolve) => {
    releaseReply = resolve;
  });
  let requestStarted!: () => void;
  const chatRequestStarted = new Promise<void>((resolve) => {
    requestStarted = resolve;
  });
  await page.route('**/api/chat', async (route) => {
    requestStarted();
    await pendingReply;
    await route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: 'event: done\ndata: {"type":"done","reply":"CHAT-STREAM-COMPLETE"}\n\n',
    });
  });

  try {
    await page.clock.install();
    await page.getByPlaceholder('Ask Jalora anything...').fill('Delayed response regression');
    await page.locator('.send-btn').click();
    await chatRequestStarted;
    await page.clock.fastForward(30_001);

    await expect(page.locator('.thinking [role="status"]')).toHaveText(
      'Still working. Local models and long tasks can take a little while; keep this chat open and avoid sending the same request again.',
    );

    releaseReply();
    await expect(page.getByText('CHAT-STREAM-COMPLETE')).toBeVisible();
    await expect(page.locator('.thinking [role="status"]')).toHaveCount(0);
  } finally {
    releaseReply();
  }
});

test('a chat stream ending early restores a saved completed task result', async ({
  page,
  request,
}) => {
  await loginFromApi(page, request, 'chat-recovery');
  await page.route('**/api/tasks/e2e-recovered-task', async (route) => {
    await route.fulfill({
      json: {
        id: 'e2e-recovered-task',
        status: 'completed',
        result: 'RECOVERED-TASK-OUTPUT',
      },
    });
  });
  await page.route('**/api/chat', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: 'event: meta\ndata: {"type":"meta","task_id":"e2e-recovered-task","run_id":"e2e-recovered-run"}\n\n',
    });
  });

  await page.getByPlaceholder('Ask Jalora anything...').fill('Recover completed task');
  await page.locator('.send-btn').click();

  await expect(page.getByText('RECOVERED-TASK-OUTPUT')).toBeVisible();
  await expect(page.locator('.thinking')).toHaveCount(0);
  await expect(page.locator('.send-btn')).toBeEnabled();
});

test('a chat stream ending before task metadata shows an explicit outcome message', async ({
  page,
  request,
}) => {
  await loginFromApi(page, request, 'chat-eof');
  await page.route('**/api/chat', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: '',
    });
  });

  await page.getByPlaceholder('Ask Jalora anything...').fill('Detect incomplete chat stream');
  await page.locator('.send-btn').click();

  await expect(page.getByText(
    "Jalora's connection ended before it confirmed a reply. Check Tasks before retrying to avoid duplicate work.",
  )).toBeVisible();
  await expect(page.locator('.thinking')).toHaveCount(0);
  await expect(page.locator('.send-btn')).toBeEnabled();
});

test.describe('History page reachability', () => {
  test('integrations shows capability scope, approval, and verification limits', async ({
    page, request,
  }) => {
    await loginFromApi(page, request, 'capability-scope');
    await page.locator('.sidebar .nav-item', { hasText: /integrations/i }).click();

    const catalog = page.locator('.panel', {
      has: page.getByRole('heading', { name: 'Supported capability scope' }),
    });
    await expect(catalog).toBeVisible();
    await expect(catalog).toContainText(
      'A registered capability or successful local test does not prove a live provider action',
    );

    const emailCard = catalog.locator('details.capability-scope', {
      has: page.getByText('Email', { exact: true }),
    });
    await expect(emailCard).toBeVisible();
    await emailCard.locator('summary').click();
    await expect(emailCard).toContainText('send_email');
    await expect(emailCard).toContainText('approval');
    await expect(emailCard).toContainText('Live provider behavior is not verified');
    await expect(emailCard).toContainText('tests/test_phase_e_email.py');
  });

  test('device access has a first-class view with accurate browser companion limits', async ({
    page, request,
  }) => {
    await loginFromApi(page, request, 'device-access');
    await page.locator('.sidebar .nav-item', { hasText: /devices & access/i }).click();

    await expect(page.locator('.view-header h2')).toHaveText('Devices & access');
    await expect(page.locator('.device-connection-guide')).toContainText(
      'not necessarily the device displaying this page',
    );
    await expect(page.locator('.device-connection-guide')).toContainText(
      'Browser JavaScript cannot inspect or control native Android apps.',
    );
    const devicePanels = page.locator('.device-access-panel');
    await expect(devicePanels).toHaveCount(2);
    await expect(devicePanels.nth(0)).toBeVisible();
    await expect(devicePanels.nth(1)).toBeVisible();
  });

  test('desktop shows the sidebar and History page via nav', async ({ page, request }) => {
    await loginFromApi(page, request, 'nav-desk');
    await page.setViewportSize({ width: 1280, height: 800 });
    await expect(page.locator('.sidebar')).toBeVisible();
    // History is now a standalone page reached via the sidebar nav.
    await page.locator('.sidebar .nav-item', { hasText: /history/i }).click();
    await expect(page.locator('.view-header h2', { hasText: /history/i })).toBeVisible();
    await expect(page.locator('.recents-view')).toBeVisible();
    await expect(page.locator('.recents-view .conv-list, .recents-view .conv-empty').first()).toBeVisible();
  });

  test('narrow screens can open the History page via the menu toggle', async ({
    page, request,
  }) => {
    await loginFromApi(page, request, 'nav-mob');
    await page.setViewportSize({ width: 390, height: 844 });

    // Sidebar is tucked away on mobile; the menu toggle is shown instead.
    await expect(page.locator('.sidebar.open')).toBeHidden();
    await expect(page.locator('.nav-toggle')).toBeVisible();

    // Open the drawer and navigate to the History page.
    await page.locator('.nav-toggle').click();
    await expect(page.locator('.sidebar.open')).toBeVisible();
    await page.locator('.sidebar .nav-item', { hasText: /history/i }).click();
    await expect(page.locator('.view-header h2', { hasText: /history/i })).toBeVisible();

    // Navigating closes the drawer — re-open it to reach workspace.
    await page.locator('.nav-toggle').click();
    await page.locator('.sidebar .nav-item', { hasText: /workspace/i }).click();
    await expect(page.locator('.sidebar.open')).toBeHidden();
  });

  test('searches, renames, and archives a persisted conversation', async ({ page, request }) => {
    const email = `chat-management-${Date.now()}@test.com`;
    const registered = await request.post('/api/auth/register', {
      data: { email, password: 'TestPass123!', name: 'E2E' },
    });
    const token = (await registered.json()).access_token;
    const headers = { Authorization: `Bearer ${token}` };
    const created = await request.post('/api/conversations', {
      headers, data: { title: 'Quarterly planning' },
    });
    expect(created.ok()).toBeTruthy();

    await page.addInitScript((tk: string) => localStorage.setItem('jalora_token', tk), token);
    await page.goto('/');
    await page.waitForSelector('.sidebar');
    await page.locator('.sidebar .nav-item', { hasText: /history/i }).click();
    await expect(page.locator('.conv-item', { hasText: 'Quarterly planning' })).toBeVisible();
    await page.getByLabel('Search conversations').fill('Quarterly');
    await expect(page.locator('.conv-item', { hasText: 'Quarterly planning' })).toHaveCount(1);

    page.once('dialog', (dialog) => void dialog.accept('Quarterly delivery'));
    await page.getByLabel('Rename Quarterly planning').click();
    await expect(page.locator('.conv-item', { hasText: 'Quarterly delivery' })).toBeVisible();
    await page.getByLabel('Archive Quarterly delivery').click();
    await expect(page.locator('.conv-item', { hasText: 'Quarterly delivery' })).toHaveCount(0);
  });
});

test.describe('Responsive primary workspaces', () => {
  test('keeps Real Estate, Creative Studio, and Devices within desktop, tablet, and mobile viewports', async ({
    page, request,
  }) => {
    test.setTimeout(90_000);
    await loginFromApi(page, request, 'responsive-primary');
    const viewports = [
      { width: 1280, height: 900 },
      { width: 768, height: 1024 },
      { width: 390, height: 844 },
    ];
    const workspaces = [
      { nav: /real estate/i, heading: /real estate/i },
      { nav: /creative studio/i, heading: /creative studio/i },
      { nav: /devices & access/i, heading: /devices & access/i },
    ];

    for (const viewport of viewports) {
      await page.setViewportSize(viewport);
      for (const workspace of workspaces) {
        const navItem = page.locator('.sidebar .nav-item', { hasText: workspace.nav });
        if (viewport.width <= 820) {
          await page.locator('.nav-toggle').click();
          await expect(page.locator('.sidebar.open')).toBeVisible();
        }
        await navItem.click();
        await expect(page.locator('.page-heading')).toContainText(workspace.heading);

        const horizontalOverflow = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
        );
        expect(
          horizontalOverflow,
          `${String(workspace.nav)} overflow at ${viewport.width}px`,
        ).toBeLessThanOrEqual(1);
      }
    }
  });
});

test.describe('Scroll-linked organization stage', () => {
  test('updates its progress as the application content panel scrolls', async ({
    page, request,
  }) => {
    await loginFromApi(page, request, 'scroll-stage');
    await page.locator('.sidebar .nav-item', { hasText: /organizations/i }).click();
    const suffix = Date.now();
    await page.getByPlaceholder('Organization name').fill(`Scroll stage ${suffix}`);
    await page.getByPlaceholder('Slug').fill(`scroll-stage-${suffix}`);
    await page.getByRole('button', { name: 'Create', exact: true }).click();

    const stage = page.locator('.sticky-scroll-stage');
    await expect(stage).toBeVisible();
    const scroller = page.locator('.content');
    const maxScroll = await scroller.evaluate(
      (element) => element.scrollHeight - element.clientHeight,
    );
    expect(maxScroll).toBeGreaterThan(0);
    const initialProgress = await stage.evaluate((element) =>
      Number.parseFloat(getComputedStyle(element).getPropertyValue('--sticky-scroll-progress')),
    );

    await scroller.evaluate((element) => {
      element.scrollTop = Math.min(300, element.scrollHeight - element.clientHeight);
    });
    await expect.poll(async () => stage.evaluate((element) =>
      Number.parseFloat(getComputedStyle(element).getPropertyValue('--sticky-scroll-progress')),
    )).toBeGreaterThan(initialProgress);
  });
});

test.describe('Creative Studio scroll video preview', () => {
  test('scrubs an explicitly selected video as its stage scrolls', async ({ page, request }) => {
    await page.addInitScript(() => {
      Object.defineProperty(HTMLMediaElement.prototype, 'duration', {
        configurable: true,
        get: () => 10,
      });
      Object.defineProperty(HTMLMediaElement.prototype, 'readyState', {
        configurable: true,
        get: () => 1,
      });
      Object.defineProperty(HTMLMediaElement.prototype, 'currentTime', {
        configurable: true,
        get() {
          return Number(this.dataset.jaloraCurrentTime || 0);
        },
        set(value: number) {
          this.dataset.jaloraCurrentTime = String(value);
        },
      });
    });
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    await loginFromApi(page, request, 'creative-scroll-video');

    const project = {
      id: 'scroll-video-project',
      title: 'Scroll preview project',
      project_type: 'video',
      aspect_ratio: '16:9',
      settings: {},
      tracks: [],
      assets: [{
        id: 'scroll-video-asset',
        filename: 'sample-clip.mp4',
        file_type: 'video',
        size_bytes: 4096,
        duration: 10,
        url: '/scroll-preview.mp4',
      }],
      transcripts: [],
    };
    await page.route('**/api/creative/**', async (route) => {
      const pathname = new URL(route.request().url()).pathname;
      if (pathname === '/api/creative/projects') {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({ success: true, projects: [project] }),
        });
      } else if (pathname === '/api/creative/projects/scroll-video-project') {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({ success: true, project }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({ success: true, filters: [], presets: [], brand_kits: [] }),
        });
      }
    });
    await page.route('**/scroll-preview.mp4**', (route) =>
      route.fulfill({ status: 200, contentType: 'video/mp4', body: '' }),
    );

    await page.locator('.sidebar .nav-item', { hasText: /creative studio/i }).click();
    await page.getByRole('heading', { name: 'Scroll preview project' }).click();
    await page.getByText('sample-clip.mp4', { exact: true }).click();
    await page.getByRole('button', { name: 'Enable scroll-scrub preview' }).click();

    const stage = page.getByRole('region', { name: 'Scroll-scrub preview for sample-clip.mp4' });
    const progress = page.getByRole('progressbar', { name: 'Scroll preview position' });
    const video = stage.locator('video');
    await expect(stage).toBeVisible();
    const initialTime = Number(await video.getAttribute('data-jalora-current-time') || 0);

    const scroller = page.locator('.creative-studio-body');
    const scrollHeight = await scroller.evaluate((element) => element.scrollHeight);
    const clientHeight = await scroller.evaluate((element) => element.clientHeight);
    expect(scrollHeight).toBeGreaterThan(clientHeight);
    await scroller.evaluate((element) => {
      element.scrollTop = Math.min(300, element.scrollHeight - element.clientHeight);
    });

    await expect.poll(async () =>
      Number(await video.getAttribute('data-jalora-current-time') || 0),
    ).toBeGreaterThan(initialTime);
    await expect(progress).toHaveAttribute('aria-valuenow', /[1-9]\d*/);
  });
});

test.describe('Workspace start-coding button', () => {
  test('sends the requirements description to the coding agent', async ({ page, request }) => {
    await loginFromApi(page, request, 'ws-send');
    let codingRequest: Record<string, unknown> | null = null;
    await page.route('**/api/workspace/chat', async route => {
      codingRequest = route.request().postDataJSON() as Record<string, unknown>;
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: [
          'data: {"type":"token","text":"Workspace coding request received."}',
          'data: {"type":"done","reply":"Workspace coding request received.","status":"completed"}',
        ].join('\n\n') + '\n\n',
      });
    });
    await page.locator('.sidebar .nav-item', { hasText: /workspace/i }).click();

    const emptyWorkspaceCreate = page.locator('.ws-empty-full .btn.primary');
    if (await emptyWorkspaceCreate.isVisible().catch(() => false)) {
      const createProjectResponse = page.waitForResponse((response) =>
        new URL(response.url()).pathname === '/api/workspace/sessions'
        && response.request().method() === 'POST',
      );
      page.once('dialog', (dialog) => void dialog.accept('E2E coding project'));
      await emptyWorkspaceCreate.click();
      const response = await createProjectResponse;
      expect([201, 202]).toContain(response.status());
      if (response.status() === 202) {
        const approvalBanner = page.locator('.approval-banner');
        await expect(approvalBanner).toBeVisible();
        await approveWorkspaceAction(page, approvalBanner);
      }
    }

    const textarea = page.locator('.ws-requirements-input');
    await expect(textarea).toBeVisible({ timeout: 15000 });

    const startBtn = page.locator('.ws-requirements-actions button', { hasText: /start coding/i });
    await expect(startBtn).toBeVisible();
    await expect(startBtn).toBeDisabled();

    await textarea.fill('Build a simple todo web app with React and a FastAPI backend.');
    await expect(startBtn).toBeEnabled();
    await startBtn.click();

    // The run stays in the Workspace agent pane — no hand-off to the Chat view.
    await expect(page.locator('.ws-msg.user')).toHaveCount(1, { timeout: 15000 });
    await expect(page.locator('.ws-bubble.user')).toContainText('todo');
    await expect(page.locator('.ws-agent-messages')).toBeVisible();
    expect(codingRequest).toMatchObject({
      message: 'Build a simple todo web app with React and a FastAPI backend.',
      stream: true,
    });
    await expect(page.locator('.ws-bubble.assistant')).toContainText(
      'Workspace coding request received.',
    );
    await expect(page.locator('#composer')).toHaveCount(0);
  });
});

test.describe('Workspace project lifecycle', () => {
  test('keeps the file editor editable when the Monaco CDN is unavailable', async ({
    page, request,
  }) => {
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort());
    await loginFromApi(page, request, 'ws-editor-fallback');
    await page.locator('.sidebar .nav-item', { hasText: /workspace/i }).click();

    const createProjectResponse = page.waitForResponse((response) =>
      new URL(response.url()).pathname === '/api/workspace/sessions'
      && response.request().method() === 'POST',
    );
    page.once('dialog', (dialog) => void dialog.accept('Editor fallback project'));
    await page.locator('.ws-empty-full .btn.primary').click();
    const projectResponse = await createProjectResponse;
    expect([201, 202]).toContain(projectResponse.status());
    if (projectResponse.status() === 202) {
      const projectApproval = page.locator('.approval-banner');
      await expect(projectApproval).toBeVisible();
      await approveWorkspaceAction(page, projectApproval);
    }
    await expect(page.locator('.ws-project-select')).toBeVisible();

    const createFileResponse = page.waitForResponse((response) =>
      new URL(response.url()).pathname === '/api/workspace/file'
      && response.request().method() === 'POST',
    );
    const readFileResponse = page.waitForResponse((response) =>
      new URL(response.url()).pathname === '/api/workspace/file'
      && response.request().method() === 'GET'
      && new URL(response.url()).searchParams.get('path') === 'fallback.py',
    );
    page.once('dialog', (dialog) => void dialog.accept('fallback.py'));
    await page.locator('.ws-file-actions .btn').filter({ hasText: 'File' }).click();
    const fileResponse = await createFileResponse;
    expect([201, 202]).toContain(fileResponse.status());
    if (fileResponse.status() === 202) {
      const fileApproval = page.locator('.approval-banner');
      await expect(fileApproval).toBeVisible();
      await approveWorkspaceAction(page, fileApproval);
    }
    await readFileResponse;

    const fallbackEditor = page.getByRole('textbox', { name: /Code editor fallback\.py/i });
    await expect(fallbackEditor).toBeVisible({ timeout: 15000 });
    await fallbackEditor.fill('print("saved without Monaco")\n');
    await expect(fallbackEditor).toHaveValue('print("saved without Monaco")\n');
    await expect(page.locator('.ws-editor-fallback-notice')).toContainText(
      'Enhanced editor unavailable',
      { timeout: 15000 },
    );
    await expect(fallbackEditor).toHaveValue('print("saved without Monaco")\n');

    const saveButton = page.locator('.ws-editor-head .btn').filter({ hasText: 'Save' });
    await expect(saveButton).toBeEnabled();
    const pendingSaveApproval = page.locator('.approval-banner').filter({
      hasText: 'save_workspace_file',
    });
    if (await pendingSaveApproval.isVisible()) {
      await pendingSaveApproval.locator('.btn.primary').click();
    } else {
      const saveFileResponse = page.waitForResponse((response) =>
        new URL(response.url()).pathname === '/api/workspace/file'
        && response.request().method() === 'PUT',
      );
      await saveButton.click();
      const saveResponse = await saveFileResponse;
      expect([200, 202]).toContain(saveResponse.status());
      if (saveResponse.status() === 202) {
        const saveApproval = page.locator('.approval-banner').filter({
          hasText: 'save_workspace_file',
        });
        await expect(saveApproval).toBeVisible();
        await approveWorkspaceAction(page, saveApproval);
      }
    }

    await expect(fallbackEditor).toHaveValue('print("saved without Monaco")\n');
    const token = await page.evaluate(() => localStorage.getItem('jalora_token'));
    const projectId = await page.locator('.ws-project-select').inputValue();
    const savedFile = await request.get(
      `/api/workspace/file?path=fallback.py&project_id=${encodeURIComponent(projectId)}`,
      { headers: { Authorization: `Bearer ${token}` } },
    );
    expect(savedFile.ok()).toBeTruthy();
    expect((await savedFile.json()).content).toBe('print("saved without Monaco")\n');
  });

  test('runs a persisted pytest file through the project test runner', async ({ page, request }) => {
    test.setTimeout(180_000);
    await loginFromApi(page, request, 'ws-project-test-runner');
    const token = await page.evaluate(() => localStorage.getItem('jalora_token'));
    const headers = { Authorization: `Bearer ${token}` };
    const settings = await request.patch('/api/settings', {
      headers,
      data: {
        autonomy: 3,
        tool_policies: {
          create_workspace_project: 'automatic',
          create_workspace_file: 'automatic',
          save_workspace_file: 'automatic',
          run_workspace_command: 'automatic',
        },
      },
    });
    expect(settings.ok()).toBeTruthy();
    await page.locator('.sidebar .nav-item', { hasText: /workspace/i }).click();

    const createProjectResponse = page.waitForResponse((response) =>
      new URL(response.url()).pathname === '/api/workspace/sessions'
      && response.request().method() === 'POST',
    );
    page.once('dialog', (dialog) => void dialog.accept('pytest runner project'));
    await page.locator('.ws-empty-full .btn.primary').click();
    const projectResponse = await createProjectResponse;
    expect([201, 202]).toContain(projectResponse.status());
    if (projectResponse.status() === 202) {
      await approveWorkspaceAction(page, page.locator('.approval-banner'));
    }

    const projectSelect = page.locator('.ws-project-select');
    await expect(projectSelect).not.toHaveValue('', { timeout: 15000 });
    const projectId = await projectSelect.inputValue();
    expect(projectId).toBeTruthy();
    const failingPytestSource = [
      'def test_saved_project_file_runs():',
      '    assert 20 + 22 == 42',
      '',
      'def test_failure_is_reported():',
      '    assert 1 == 2',
      '',
    ].join('\n');
    const fileResponse = await request.post(
      `/api/workspace/file?project_id=${encodeURIComponent(projectId)}`,
      { headers, data: { path: 'test_project.py', content: failingPytestSource } },
    );
    expect([201, 202]).toContain(fileResponse.status());
    if (fileResponse.status() === 202) {
      const approval = (await fileResponse.json()).approval;
      const approvalId = approval?.approval_id || approval?.id;
      expect(approvalId).toBeTruthy();
      const completed = await request.post(`/api/approvals/${approvalId}/approve`, { headers });
      expect(completed.ok()).toBeTruthy();
    }

    const savedFile = await request.get(
      `/api/workspace/file?path=test_project.py&project_id=${encodeURIComponent(projectId)}`,
      { headers },
    );
    expect(savedFile.ok()).toBeTruthy();
    expect((await savedFile.json()).content).toBe(failingPytestSource);

    const runResponse = page.waitForResponse((response) =>
      new URL(response.url()).pathname === '/api/workspace/exec'
      && response.request().method() === 'POST',
    );
    await page.locator('.ws-terminal-head .btn').filter({ hasText: /run tests/i }).click();
    const failingRun = await runResponse;
    expect(failingRun.status()).toBe(200);
    expect(failingRun.request().postDataJSON().argv).toEqual(['pytest', '-q']);
    const failedResult = await failingRun.json();
    expect(failedResult.ok).toBe(false);
    expect(failedResult.exit_code).toBe(1);
    expect(failedResult.stdout).toContain('1 failed, 1 passed');
    const terminalEntry = page.locator('.ws-term-entry').last();
    const terminalMeta = terminalEntry.locator('.ws-term-meta');
    await expect(terminalMeta).toContainText('failed');
    await expect(terminalMeta).toContainText('Exit code: 1');
    await expect(terminalMeta).toContainText(/Duration: \d+ ms/);
    await expect(terminalEntry.locator('.ws-term-out').first()).toContainText('1 failed, 1 passed');

    const passingPytestSource = 'def test_saved_project_file_runs():\n    assert 20 + 22 == 42\n';
    const savedResponse = await request.put(
      `/api/workspace/file?project_id=${encodeURIComponent(projectId)}`,
      { headers, data: { path: 'test_project.py', content: passingPytestSource } },
    );
    expect(savedResponse.status()).toBe(200);
    const updatedFile = await request.get(
      `/api/workspace/file?path=test_project.py&project_id=${encodeURIComponent(projectId)}`,
      { headers },
    );
    expect((await updatedFile.json()).content).toBe(passingPytestSource);

    const runTestsButton = page.locator('.ws-terminal-head .btn').filter({ hasText: /run tests/i });
    await expect(runTestsButton).toBeEnabled();
    const passingRunResponse = page.waitForResponse((response) =>
      new URL(response.url()).pathname === '/api/workspace/exec'
      && response.request().method() === 'POST',
    );
    await runTestsButton.click();
    const passingRun = await passingRunResponse;
    expect(passingRun.status()).toBe(200);
    const passingResult = await passingRun.json();
    expect(passingResult.ok).toBe(true);
    expect(passingResult.exit_code).toBe(0);
    expect(passingResult.stdout).toContain('1 passed');
    const passingEntry = page.locator('.ws-term-entry').last();
    await expect(passingEntry.locator('.ws-term-meta')).toContainText('passed');
    await expect(passingEntry.locator('.ws-term-meta')).toContainText('Exit code: 0');
    await expect(passingEntry.locator('.ws-term-out').first()).toContainText('1 passed');

    const historyResponse = await request.get(
      `/api/workspace/test-runs?project_id=${encodeURIComponent(projectId)}`,
      { headers },
    );
    expect(historyResponse.ok()).toBeTruthy();
    expect((await historyResponse.json()).map((run: { status: string }) => run.status))
      .toEqual(['passed', 'failed']);

    const history = page.getByTestId('ws-test-history');
    await expect(history.locator('summary')).toContainText('(2)');
    await history.locator('summary').click();
    const historyItems = page.getByTestId('ws-test-history-item');
    await expect(historyItems).toHaveCount(2);
    await expect(historyItems.nth(0).locator('.ws-term-meta')).toContainText('passed');
    await expect(historyItems.nth(1).locator('.ws-term-meta')).toContainText('failed');
    await expect(historyItems.nth(1).locator('.ws-term-out')).toContainText('1 failed');

    await page.reload();
    await page.locator('.sidebar .nav-item', { hasText: /workspace/i }).click();
    await expect(page.locator('.ws-project-select')).toHaveValue(projectId);
    const restoredHistory = page.getByTestId('ws-test-history');
    await expect(restoredHistory.locator('summary')).toContainText('(2)');
    await restoredHistory.locator('summary').click();
    await expect(page.getByTestId('ws-test-history-item')).toHaveCount(2);
  });

  test('workspace approval opens the canonical task details', async ({ page, request }) => {
    await loginFromApi(page, request, 'ws-task-details');
    await page.locator('.sidebar .nav-item', { hasText: /workspace/i }).click();

    page.once('dialog', (dialog) => void dialog.accept('E2E task details project'));
    await page.locator('.ws-empty-full .btn.primary').click();

    const approvalBanner = page.locator('.approval-banner');
    await expect(approvalBanner).toBeVisible();
    await expect(approvalBanner).toContainText('E2E task details project');
    await expect(approvalBanner).toContainText('Provider or device limits still apply');
    const openTask = approvalBanner.getByRole('button', { name: /open task details/i });
    await expect(openTask).toBeVisible();
    await openTask.click();

    await expect(page.locator('.view-header h2')).toHaveText('Tasks');
    await expect(page.locator('.task-card')).toBeVisible();
    await expect(page.locator('.task-detail')).toBeVisible();
  });

  test('creates, renames, and archives a project through the workspace UI', async ({
    page, request,
  }) => {
    await loginFromApi(page, request, 'ws-project-lifecycle');
    await page.locator('.sidebar .nav-item', { hasText: /workspace/i }).click();

    const projectSelect = page.locator('.ws-project-select');
    const initialTitle = `Stage 7 project ${Date.now()}`;
    const renamedTitle = `${initialTitle} renamed`;

    const createResponsePromise = page.waitForResponse((response) =>
      new URL(response.url()).pathname === '/api/workspace/sessions'
      && response.request().method() === 'POST',
    );
    page.once('dialog', (dialog) => void dialog.accept(initialTitle));
    await page.locator('.ws-empty-full .btn.primary').click();
    const createResponse = await createResponsePromise;
    const createBody = await createResponse.text();
    expect(createResponse.status(), createBody).toBe(202);
    const createApproval = page.locator('.approval-banner');
    await expect(
      createApproval,
      `Workspace after approval response: ${await page.locator('body').innerText()}`,
    ).toBeVisible();
    await createApproval.locator('.btn.primary').click();
    await expect(projectSelect.locator('option', { hasText: initialTitle })).toHaveCount(1);
    await expect(page.locator('.ws-editor-empty')).toContainText(
      'Select a file from the project tree or create one to start editing.',
    );
    await expect(page.locator('.ws-monaco-fallback')).toHaveCount(0);

    for (const width of [1280, 768, 390]) {
      await page.setViewportSize({ width, height: 900 });
      const editorBox = await page.locator('.ws-col-editor').boundingBox();
      expect(editorBox?.width, `editor width at ${width}px`).toBeGreaterThan(200);
      expect(editorBox?.height, `editor height at ${width}px`).toBeGreaterThan(200);

      const clippedControls = await page.locator('.ws-topbar').evaluate((toolbar) => {
        const toolbarBounds = toolbar.getBoundingClientRect();
        return Array.from(toolbar.querySelectorAll('button, select'))
          .filter((control) => {
            const bounds = control.getBoundingClientRect();
            return bounds.width > 0
              && (bounds.left < toolbarBounds.left - 1
                || bounds.right > toolbarBounds.right + 1);
          })
          .map((control) => control.textContent?.trim() || control.tagName);
      });
      expect(clippedControls, `toolbar controls at ${width}px`).toEqual([]);
      const horizontalOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(horizontalOverflow, `page overflow at ${width}px`).toBeLessThanOrEqual(1);
    }
    await page.setViewportSize({ width: 1280, height: 900 });

    page.once('dialog', (dialog) => void dialog.accept(renamedTitle));
    await page.getByRole('button', { name: /rename/i }).click();
    const renameApproval = page.locator('.approval-banner');
    await expect(renameApproval).toBeVisible();
    await renameApproval.locator('.btn.primary').click();
    await expect(projectSelect.locator('option', { hasText: renamedTitle })).toHaveCount(1);

    page.once('dialog', (dialog) => void dialog.accept());
    await page.locator('.ws-topbar button.danger').click();
    const archiveApproval = page.locator('.approval-banner');
    await expect(archiveApproval).toBeVisible();
    await archiveApproval.locator('.btn.primary').click();
    await expect(projectSelect.locator('option', { hasText: renamedTitle })).toHaveCount(0);
    await expect(page.locator('.ws-empty-full')).toBeVisible();
  });
});

test.describe('Schedules view rendering', () => {
  test('schedules view renders a header instead of a blank screen', async ({
    page, request,
  }) => {
    await loginFromApi(page, request, 'sched-view');
    await page.locator('.sidebar .nav-item', { hasText: /schedules/i }).click();
    await expect(page.locator('.view-header h2', { hasText: /schedules/i })).toBeVisible({
      timeout: 10000,
    });
  });

  test('calendar view renders a header instead of a blank screen', async ({
    page, request,
  }) => {
    await loginFromApi(page, request, 'cal-view');
    await page.locator('.sidebar .nav-item', { hasText: /calendar/i }).click();
    await expect(page.locator('.view-header h2', { hasText: /calendar/i })).toBeVisible({
      timeout: 10000,
    });
  });
});
