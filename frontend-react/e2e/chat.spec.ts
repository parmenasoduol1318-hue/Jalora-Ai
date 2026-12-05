import { test, expect } from './fixtures/test-fixtures';

/** E2E: Chat + streaming — send a message and see a streamed response. */
test.describe('Chat & streaming', () => {
  test('can send a message and receive a (possibly streamed) response', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.route('**/api/chat', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: 'event: done\ndata: {"type":"done","success":true,"reply":"A deterministic test response.","intent":"chat","sources":[]}\n\n',
      });
    });
    const input = authenticatedPage.locator('#composer');

    await input.fill('Hello, this is a test message');
    await input.press('Enter');

    await expect(authenticatedPage.locator('.msg.user')).toContainText(
      'Hello, this is a test message',
    );
    await expect(authenticatedPage.locator('.msg.assistant')).toContainText(
      'A deterministic test response.',
    );
  });

  test('shows when a calculation uses the direct SymPy path', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.route('**/api/chat', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: [
          'event: math_fast_path',
          'data: {"type":"math_fast_path","method":"sympy","intent":"arithmetic"}',
          '',
          'event: done',
          'data: {"type":"done","success":true,"reply":"2 + 2 = 4.","intent":"math","sources":[]}',
          '',
          '',
        ].join('\n'),
      });
    });

    await authenticatedPage.locator('#composer').fill('2+2');
    await authenticatedPage.locator('#composer').press('Enter');

    await expect(authenticatedPage.locator('.msg.assistant')).toContainText('2 + 2 = 4.');
    await expect(authenticatedPage.locator('.msg.assistant [role="status"]'))
      .toContainText('Using SymPy for the calculation');
  });

  test('restores attached media when reopening conversation history', async ({
    authenticatedPage,
  }) => {
    const conversation = await authenticatedPage.evaluate(async () => {
      const response = await fetch('/api/conversations', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${localStorage.getItem('jalora_token')}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ title: 'Conversation image history E2E' }),
      });
      if (!response.ok) throw new Error(await response.text());
      return await response.json() as { id: string };
    });
    const userFilesUrl = `/api/artifacts/${'a'.repeat(32)}/media`;
    const documentUrl = `/api/documents/${'b'.repeat(32)}/file`;
    await authenticatedPage.route(
      `**/api/conversations/${conversation.id}/messages`,
      async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([{
            id: 'history-image',
            role: 'user',
            content: 'What is in this picture?',
            meta: {
              attachments: [
                {
                  id: 'history-image',
                  name: 'picture.png',
                  kind: 'image',
                  mime_type: 'image/png',
                  url: `${userFilesUrl}/history-image.png`,
                },
                {
                  id: 'history-audio',
                  name: 'memo.mp3',
                  kind: 'audio',
                  mime_type: 'audio/mpeg',
                  url: `${userFilesUrl}/history-audio.mp3`,
                },
                {
                  id: 'history-video',
                  name: 'clip.mp4',
                  kind: 'video',
                  mime_type: 'video/mp4',
                  url: `${userFilesUrl}/history-video.mp4`,
                },
                {
                  id: 'history-document',
                  name: 'notes.txt',
                  kind: 'document',
                  mime_type: 'text/plain',
                  url: documentUrl,
                },
              ],
            },
            created_at: '2026-03-16T12:00:00Z',
          }]),
        });
      },
    );
    await authenticatedPage.route('**/api/artifacts/**', async (route) => {
      const url = route.request().url();
      if (url.includes('/history-image.png')) {
        await route.fulfill({
          status: 200,
          contentType: 'image/png',
          body: Buffer.from(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAF'
            + 'gAI/ScC7AAAAAElFTkSuQmCC',
            'base64',
          ),
        });
        return;
      }
      if (url.includes('/history-audio.mp3')) {
        await route.fulfill({
          status: 200,
          contentType: 'audio/mpeg',
          body: Buffer.alloc(0),
        });
        return;
      }
      if (url.includes('/history-video.mp4')) {
        await route.fulfill({
          status: 200,
          contentType: 'video/mp4',
          body: Buffer.alloc(0),
        });
        return;
      }
      await route.continue();
    });

    await authenticatedPage.getByRole('button', { name: 'History' }).click();
    await authenticatedPage.locator('#btn-refresh-recents').click();
    await authenticatedPage.getByRole('button', {
      name: 'Conversation image history E2E',
      exact: true,
    }).click();

    const restoredImage = authenticatedPage.locator('.msg.user .message-attachment-image');
    await expect(restoredImage).toBeVisible();
    await expect(restoredImage).toHaveAttribute('src', new RegExp(`${userFilesUrl}/history-image\\.png\\?token=`));
    await expect(authenticatedPage.locator('.msg.user audio')).toBeVisible();
    await expect(authenticatedPage.locator('.msg.user video')).toBeVisible();
    await expect(authenticatedPage.getByRole('link', { name: 'notes.txt' }))
      .toHaveAttribute('href', new RegExp(`${documentUrl}\\?token=`));
    await expect(authenticatedPage.getByRole('link', { name: 'notes.txt' }))
      .toHaveAttribute('download', '');
  });

  test('persists a conversation language override when reopening the chat', async ({
    authenticatedPage,
  }) => {
    const conversation = await authenticatedPage.evaluate(async () => {
      const response = await fetch('/api/conversations', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${localStorage.getItem('jalora_token')}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ title: 'Conversation language E2E' }),
      });
      if (!response.ok) throw new Error(await response.text());
      return await response.json() as { id: string };
    });

    await authenticatedPage.getByRole('button', { name: 'History' }).click();
    await authenticatedPage.locator('#btn-refresh-recents').click();
    await authenticatedPage.getByRole('button', {
      name: 'Conversation language E2E',
      exact: true,
    }).click();

    const language = authenticatedPage.getByRole('combobox', {
      name: "This chat's language",
    });
    const saved = authenticatedPage.waitForResponse((response) =>
      response.url().endsWith(`/api/conversations/${conversation.id}`)
      && response.request().method() === 'PATCH',
    );
    await language.selectOption('sw');
    expect((await saved).ok()).toBeTruthy();

    await authenticatedPage.reload();
    await authenticatedPage.getByRole('button', { name: 'History' }).click();
    await authenticatedPage.locator('#btn-refresh-recents').click();
    await authenticatedPage.getByRole('button', {
      name: 'Conversation language E2E',
      exact: true,
    }).click();
    await expect(language).toHaveValue('sw');
  });

  test('keeps a completed reply when the SSE connection drops after done', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.evaluate(() => {
      const originalFetch = window.fetch.bind(window);
      window.fetch = async (input, init) => {
        const requestUrl = typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.toString()
            : input.url;
        if (new URL(requestUrl, window.location.href).pathname !== '/api/chat') {
          return originalFetch(input, init);
        }

        const frame = `data: ${JSON.stringify({
          type: 'done',
          success: true,
          reply: 'The phone action was verified.',
          intent: 'task',
          sources: [],
        })}\n\n`;
        const body = new ReadableStream<Uint8Array>({
          start(controller) {
            controller.enqueue(new TextEncoder().encode(frame));
            setTimeout(() => controller.error(new TypeError('Failed to fetch')), 50);
          },
        });
        return new Response(body, {
          status: 200,
          headers: { 'Content-Type': 'text/event-stream' },
        });
      };
    });

    await authenticatedPage.locator('#composer').fill('Open an app');
    await authenticatedPage.locator('#composer').press('Enter');

    await expect(
      authenticatedPage.getByText('The phone action was verified.', { exact: true }),
    ).toBeVisible();
    await expect(authenticatedPage.getByText('Failed to fetch', { exact: true })).toHaveCount(0);
  });

  test('recovers a completed task result after the SSE connection drops before done', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.route('**/api/tasks/task-recovered', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: 'task-recovered',
          goal: 'Open an app',
          status: 'completed',
          result: 'The saved task receipt verified the app launch.',
        }),
      });
    });
    await authenticatedPage.evaluate(() => {
      const originalFetch = window.fetch.bind(window);
      window.fetch = async (input, init) => {
        const requestUrl = typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.toString()
            : input.url;
        if (new URL(requestUrl, window.location.href).pathname !== '/api/chat') {
          return originalFetch(input, init);
        }

        const frame = `data: ${JSON.stringify({
          type: 'meta',
          run_id: 'run-recovered',
          task_id: 'task-recovered',
        })}\n\n`;
        const body = new ReadableStream<Uint8Array>({
          start(controller) {
            controller.enqueue(new TextEncoder().encode(frame));
            setTimeout(() => controller.error(new TypeError('Failed to fetch')), 50);
          },
        });
        return new Response(body, {
          status: 200,
          headers: { 'Content-Type': 'text/event-stream' },
        });
      };
    });

    await authenticatedPage.locator('#composer').fill('Open an app');
    await authenticatedPage.locator('#composer').press('Enter');

    await expect(
      authenticatedPage.getByText(
        'The saved task receipt verified the app launch.',
        { exact: true },
      ),
    ).toBeVisible();
    await expect(authenticatedPage.getByText('Failed to fetch', { exact: true })).toHaveCount(0);
  });

  test('does not claim completion when a recovered task is still running', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.route('**/api/tasks/task-running', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: 'task-running',
          goal: 'Open an app',
          status: 'running',
          result: null,
        }),
      });
    });
    await authenticatedPage.evaluate(() => {
      const originalFetch = window.fetch.bind(window);
      window.fetch = async (input, init) => {
        const requestUrl = typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.toString()
            : input.url;
        if (new URL(requestUrl, window.location.href).pathname !== '/api/chat') {
          return originalFetch(input, init);
        }

        const frame = `data: ${JSON.stringify({
          type: 'meta',
          run_id: 'run-running',
          task_id: 'task-running',
        })}\n\n`;
        const body = new ReadableStream<Uint8Array>({
          start(controller) {
            controller.enqueue(new TextEncoder().encode(frame));
            setTimeout(() => controller.error(new TypeError('Failed to fetch')), 50);
          },
        });
        return new Response(body, {
          status: 200,
          headers: { 'Content-Type': 'text/event-stream' },
        });
      };
    });

    await authenticatedPage.locator('#composer').fill('Open an app');
    await authenticatedPage.locator('#composer').press('Enter');

    await expect(authenticatedPage.locator('.msg.assistant')).toContainText(
      'The chat connection was interrupted, and Jalora could not verify the saved task result. Check Tasks before retrying.',
    );
    await expect(
      authenticatedPage.getByText('The phone action', { exact: false }),
    ).toHaveCount(0);
  });

  test('message input is cleared after sending', async ({ authenticatedPage }) => {
    const input = authenticatedPage.locator('#composer');
    await input.fill('Another test message');
    await input.press('Enter');

    await expect(input).toHaveValue('', { timeout: 15000 });
  });

  test('can copy Jalora replies and user tasks', async ({ authenticatedPage }) => {
    await authenticatedPage.context().grantPermissions(['clipboard-read', 'clipboard-write']);
    await authenticatedPage.route('**/api/chat', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: 'event: done\ndata: {"type":"done","success":true,"reply":"A copyable answer.","intent":"chat","sources":[]}\n\n',
      });
    });

    const task = 'Please summarize this policy.';
    const input = authenticatedPage.locator('#composer');
    await input.fill(task);
    await input.press('Enter');
    await expect(authenticatedPage.getByText('A copyable answer.', { exact: true })).toBeVisible();

    await authenticatedPage.getByRole('button', { name: 'Copy response' }).click();
    await expect.poll(() =>
      authenticatedPage.evaluate(() => navigator.clipboard.readText()),
    ).toBe('A copyable answer.');

    await authenticatedPage.getByRole('button', { name: 'Copy task' }).click();
    await expect.poll(() =>
      authenticatedPage.evaluate(() => navigator.clipboard.readText()),
    ).toBe(task);
  });

  test('copies math replies exactly, including LaTeX and whitespace', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.context().grantPermissions(['clipboard-read', 'clipboard-write']);
    const reply = [
      '',
      '### Step 1: Calculate the subtotal',
      '',
      '* **Formula:**',
      '  $$\\text{Subtotal} = \\text{Quantity} \\times \\text{Price per ton}$$',
      '* **Calculation:**',
      '  $$14.5 \\times 110,000 = 1,595,000$$',
      '',
      '> **Answer:** KES 1,850,200 (Inclusive of 16% VAT)',
      '',
    ].join('\n');
    await authenticatedPage.route('**/api/chat', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: `event: done\ndata: ${JSON.stringify({
          type: 'done',
          success: true,
          reply,
          intent: 'math',
          sources: [],
        })}\n\n`,
      });
    });

    const input = authenticatedPage.locator('#composer');
    await input.fill('Calculate the total cost including VAT.');
    await input.press('Enter');
    await expect(authenticatedPage.getByRole('button', { name: 'Copy response' })).toBeVisible();
    await authenticatedPage.getByRole('button', { name: 'Copy response' }).click();

    await expect.poll(() =>
      authenticatedPage.evaluate(() => navigator.clipboard.readText()),
    ).toBe(process.platform === 'win32' ? reply.replace(/\n/g, '\r\n') : reply);
  });

  test('renders markdown tables with clear borders and copies equation source', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.context().grantPermissions(['clipboard-read', 'clipboard-write']);
    const reply = [
      '| Team | Hours |',
      '| --- | ---: |',
      '| Team A | 12 |',
      '',
      'The limit is $$12 \\le 16$$.',
    ].join('\n');
    await authenticatedPage.route('**/api/chat', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: `event: done\ndata: ${JSON.stringify({
          type: 'done',
          success: true,
          reply,
          intent: 'math',
          sources: [],
        })}\n\n`,
      });
    });

    const input = authenticatedPage.locator('#composer');
    await input.fill('Check these hours.');
    await input.press('Enter');
    const table = authenticatedPage.locator('.msg .content table');
    await expect(table).toBeVisible();
    await expect(table.locator('thead th')).toHaveText(['Team', 'Hours']);
    await expect(table.locator('tbody td')).toHaveText(['Team A', '12']);
    await expect(table.locator('th').first()).toHaveCSS('border-bottom-style', 'solid');

    const equationCopy = authenticatedPage.locator('.math-copy');
    await expect(equationCopy).toBeVisible();
    await equationCopy.click();
    await expect.poll(() =>
      authenticatedPage.evaluate(() => navigator.clipboard.readText()),
    ).toBe('12 \\le 16');
  });

  test('home shortcuts select capability intents and send the user text unchanged', async ({
    authenticatedPage,
  }) => {
    const requests: Array<{
      message: string;
      intent_hint?: string;
      capability_hint?: string;
    }> = [];
    await authenticatedPage.route('**/api/chat', async route => {
      requests.push(route.request().postDataJSON() as {
        message: string;
        intent_hint?: string;
        capability_hint?: string;
      });
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: 'event: done\ndata: {"type":"done","success":true,"reply":"Shortcut accepted.","intent":"chat","sources":[]}\n\n',
      });
    });

    const shortcuts = [
      { label: /Search Web/, intent: 'web_search', category: 'research' },
      { label: /Write an Email/, intent: 'email', category: 'email' },
      { label: /Do Mathematics/, intent: 'math', category: 'math' },
      { label: /Create a Plan/, intent: 'task', category: 'internal' },
      { label: /Summarise/, intent: 'research', category: 'research' },
      { label: /Code/, intent: 'coding', category: 'coding' },
      { label: /Job Search/, intent: 'research', category: 'jobs' },
    ];

    for (const [index, shortcut] of shortcuts.entries()) {
      if (index > 0) {
        await authenticatedPage.locator('#btn-new-chat').click();
        await expect(authenticatedPage.locator('.suggestions-grid')).toBeVisible();
      }
      await authenticatedPage.getByRole('button', { name: shortcut.label }).click();
      await expect(authenticatedPage.locator('.quick-action-context')).toContainText(
        (await authenticatedPage.getByRole('button', { name: shortcut.label }).innerText())
          .split('\n')[0],
      );
      await expect(authenticatedPage.locator('.prompt-dialog')).toHaveCount(0);
      const input = authenticatedPage.locator('#composer');
      await input.fill('Explain this request in plain language.');
      await input.press('Enter');
      await expect(authenticatedPage.getByText('Shortcut accepted.', { exact: true })).toBeVisible();
      expect(requests[index]).toMatchObject({
        message: 'Explain this request in plain language.',
        intent_hint: shortcut.intent,
        capability_hint: shortcut.category,
      });
    }

    await authenticatedPage.locator('#btn-new-chat').click();
    await authenticatedPage.getByRole('button', { name: /More/ }).click();
    for (const [index, shortcut] of [
      { label: /Call/, intent: 'task', category: 'comms' },
      { label: /Translate/, intent: 'task', category: 'translate' },
      { label: /Analyze Document/, intent: 'task', category: 'documents' },
    ].entries()) {
      if (index > 0) {
        await authenticatedPage.locator('#btn-new-chat').click();
        await authenticatedPage.getByRole('button', { name: /More/ }).click();
      }
      await authenticatedPage.getByRole('button', { name: shortcut.label }).click();
      await expect(authenticatedPage.locator('.prompt-backdrop')).toHaveCount(0);
      await authenticatedPage.locator('#composer').fill('Explain this request in plain language.');
      await authenticatedPage.locator('#composer').press('Enter');
      await expect(authenticatedPage.getByText('Shortcut accepted.', { exact: true })).toBeVisible();
      expect(requests[index + shortcuts.length]).toMatchObject({
        message: 'Explain this request in plain language.',
        intent_hint: shortcut.intent,
        capability_hint: shortcut.category,
      });
    }
  });

  test('composer returns to its compact height after sending a multiline task', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.route('**/api/chat', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: 'event: done\ndata: {"type":"done","success":true,"reply":"Task received.","intent":"task","sources":[]}\n\n',
      });
    });

    const input = authenticatedPage.locator('#composer');
    await input.fill('Line one\nLine two\nLine three\nLine four');
    expect(await input.evaluate((element) => parseFloat((element as HTMLTextAreaElement).style.height)))
      .toBeGreaterThan(32);
    await input.press('Enter');
    await expect(input).toHaveValue('');
    await expect.poll(() =>
      input.evaluate((element) => parseFloat((element as HTMLTextAreaElement).style.height)),
    ).toBeLessThanOrEqual(40);
  });

  test('multi-intent task reaches chat intact without a shortcut override', async ({
    authenticatedPage,
  }) => {
    let requestBody: Record<string, unknown> | undefined;
    await authenticatedPage.route('**/api/chat', async route => {
      requestBody = route.request().postDataJSON() as Record<string, unknown>;
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: 'event: done\ndata: {"type":"done","success":true,"reply":"Combined task received.","intent":"task","sources":[]}\n\n',
      });
    });

    const task = 'Search the latest Kenya inflation rate, calculate a 10% adjustment, then draft a short report.';
    await authenticatedPage.locator('#composer').fill(task);
    await authenticatedPage.locator('#composer').press('Enter');
    await expect(authenticatedPage.getByText('Combined task received.', { exact: true })).toBeVisible();
    expect(requestBody?.message).toBe(task);
    expect(requestBody?.intent_hint).toBeUndefined();
  });

  test('can edit a prior task and resend it as a new message', async ({
    authenticatedPage,
  }) => {
    const sentMessages: string[] = [];
    let responseNumber = 0;
    await authenticatedPage.route('**/api/chat', async route => {
      const request = route.request().postDataJSON() as { message: string };
      sentMessages.push(request.message);
      responseNumber += 1;
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: `event: done\ndata: ${JSON.stringify({
          type: 'done',
          success: true,
          reply: `Response ${responseNumber}.`,
          intent: 'chat',
          sources: [],
        })}\n\n`,
      });
    });

    const input = authenticatedPage.locator('#composer');
    await input.fill('Find laptop options.');
    await input.press('Enter');
    await expect(authenticatedPage.getByText('Response 1.', { exact: true })).toBeVisible();

    await authenticatedPage.getByRole('button', { name: 'Edit task' }).click();
    await expect(input).toHaveValue('Find laptop options.');
    await expect(authenticatedPage.getByText('Editing task')).toBeVisible();
    await input.fill('Find laptop options under KSh 80,000.');
    await authenticatedPage.locator('#btn-send').click();

    await expect(authenticatedPage.getByText('Response 2.', { exact: true })).toBeVisible();
    expect(sentMessages).toEqual([
      'Find laptop options.',
      'Find laptop options under KSh 80,000.',
    ]);
    await expect(authenticatedPage.getByText('Find laptop options.', { exact: true })).toBeVisible();
    await expect(authenticatedPage.getByText(
      'Find laptop options under KSh 80,000.',
      { exact: true },
    )).toBeVisible();
    await expect(authenticatedPage.getByText('Editing task')).not.toBeVisible();
  });

  test('done event reply remains authoritative after streaming cleanup', async ({ authenticatedPage }) => {
    await authenticatedPage.route('**/api/chat', async route => {
      const body = [
        'event: token\ndata: {"type":"token","text":"model draft"}\n\n',
        'event: done\ndata: {"type":"done","success":true,"reply":"authoritative final","intent":"chat","sources":[]}\n\n',
      ].join('');
      await route.fulfill({ status: 200, contentType: 'text/event-stream', body });
    });
    const input = authenticatedPage.locator('#composer');
    await input.fill('test terminal reply');
    await input.press('Enter');
    await expect(authenticatedPage.getByText('authoritative final', { exact: true })).toBeVisible({ timeout: 10000 });
    await expect(authenticatedPage.getByText('model draft', { exact: true })).not.toBeVisible();
  });

  test('multi-step task with an email dispatch uses the agent workflow', async ({
    authenticatedPage,
  }) => {
    let emailTaskCalled = false;
    let chatRequest: Record<string, unknown> | undefined;
    await authenticatedPage.route('**/api/emails/task', async route => {
      emailTaskCalled = true;
      await route.fulfill({ status: 500, body: 'Must use the agent workflow' });
    });
    await authenticatedPage.route('**/api/chat', async route => {
      chatRequest = route.request().postDataJSON() as Record<string, unknown>;
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: 'event: done\ndata: {"type":"done","success":true,"reply":"Workflow started.","intent":"research","sources":[]}\n\n',
      });
    });

    const message = [
      'Please execute the following fully dependent sequence:',
      'Step 1: Search the current steel price in Kenya.',
      'Step 2: Calculate a budget from the retrieved price.',
      'Step 3: Generate a procurement report.',
      'Step 4: Create a calendar event, then send an email to parmenas@example.com with the report.',
    ].join('\n');
    const input = authenticatedPage.locator('#composer');
    await input.fill(message);
    await input.press('Enter');

    await expect(authenticatedPage.getByText('Workflow started.', { exact: true })).toBeVisible();
    expect(emailTaskCalled).toBe(false);
    expect(chatRequest?.message).toBe(message);
  });

  test('standalone email request still uses the editable email draft flow', async ({
    authenticatedPage,
  }) => {
    let chatCalled = false;
    await authenticatedPage.route('**/api/emails/task', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          status: 'paused_approval',
          approval: {
            id: 'email-approval-test',
            tool_name: 'send_email',
            arguments: {
              to: 'junior@example.com',
              subject: 'A quick update',
              body: 'I am ready to share the update.',
              regards: 'Regards,',
              attachments: [],
            },
            level: 3,
            status: 'pending',
            standalone: true,
          },
        }),
      });
    });
    await authenticatedPage.route('**/api/chat', async route => {
      chatCalled = true;
      await route.fulfill({ status: 500, body: 'Standalone email must not use chat' });
    });

    const input = authenticatedPage.locator('#composer');
    await input.fill('Send an email to junior@example.com saying I am ready to share the update.');
    await input.press('Enter');

    await expect(authenticatedPage.getByText(
      'Review and edit the email below. It will only be sent if you approve.',
      { exact: true },
    ).last()).toBeVisible();
    expect(chatCalled).toBe(false);
  });

  test('first message keeps its text visible when a date separator is shown', async ({
    authenticatedPage,
  }) => {
    await authenticatedPage.route('**/api/chat', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: 'event: done\ndata: {"type":"done","success":true,"reply":"Acknowledged.","intent":"chat","sources":[]}\n\n',
      });
    });

    const message = 'First message of the day stays visible';
    const input = authenticatedPage.locator('#composer');
    await input.fill(message);
    await input.press('Enter');

    const userContent = authenticatedPage.locator('.msg.user .content');
    await expect(userContent).toContainText(message);
    const dateSeparator = authenticatedPage.locator('.date-separator').first();
    await expect(dateSeparator).toBeVisible();
    const insideMessageRow = await dateSeparator.evaluate(
      element => element.parentElement?.classList.contains('msg') ?? false,
    );
    expect(insideMessageRow).toBe(false);

    const firstBounds = await userContent.first().boundingBox();
    expect(firstBounds?.width).toBeGreaterThan(100);

    await expect(authenticatedPage.getByText('Acknowledged.', { exact: true })).toBeVisible();
    await input.fill('A second message on the same date');
    await input.press('Enter');
    await expect(userContent).toHaveCount(2);
    await expect(userContent.nth(1)).toContainText('A second message on the same date');
    const secondBounds = await userContent.nth(1).boundingBox();
    expect(secondBounds?.width).toBeGreaterThan(100);
    await expect(authenticatedPage.locator('.date-separator')).toHaveCount(1);
  });

  test('invalid saved timezone does not crash chat date rendering', async ({
    authenticatedPage, request,
  }) => {
    const pageErrors: string[] = [];
    authenticatedPage.on('pageerror', error => pageErrors.push(error.message));
    const token = await authenticatedPage.evaluate(
      () => localStorage.getItem('jalora_token'),
    );
    if (!token) throw new Error('Authenticated test session has no access token.');
    const storedSettingsResponse = await request.get('/api/settings', {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!storedSettingsResponse.ok()) {
      throw new Error(`Could not load test settings: ${storedSettingsResponse.status()}`);
    }
    const settings = await storedSettingsResponse.json();
    await authenticatedPage.route('**/api/settings', route =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...settings, timezone: 'UTC+3' }),
      }),
    );
    await authenticatedPage.route('**/api/chat', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: 'event: done\ndata: {"type":"done","success":true,"reply":"Timezone fallback works.","intent":"chat","sources":[]}\n\n',
      });
    });
    const settingsResponse = authenticatedPage.waitForResponse(response =>
      response.url().endsWith('/api/settings'),
    );
    await authenticatedPage.reload();
    await settingsResponse;

    const input = authenticatedPage.locator('#composer');
    await input.waitFor({ state: 'visible' });
    await input.fill('Check message dates with a legacy timezone');
    await input.press('Enter');

    await expect(authenticatedPage.getByText('Timezone fallback works.', { exact: true })).toBeVisible();
    await expect(authenticatedPage.locator('.date-separator')).toBeVisible();
    expect(pageErrors).toEqual([]);
  });
});
