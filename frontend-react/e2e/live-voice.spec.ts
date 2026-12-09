import { test, expect } from './fixtures/test-fixtures';

test('live voice is available from Chat and Tasks', async ({ authenticatedPage }) => {
  await authenticatedPage
    .getByRole('button', { name: 'Start live voice call' })
    .click();
  await expect(
    authenticatedPage.getByRole('button', { name: 'Start live call' }),
  ).toBeVisible();

  await authenticatedPage
    .locator('.sidebar .nav-item', { hasText: /tasks/i })
    .click();
  await expect(
    authenticatedPage.getByRole('button', { name: 'Start live call' }),
  ).toBeVisible();
});

test('browser speech completes a live conversation turn', async ({ authenticatedPage }) => {
  await authenticatedPage.addInitScript(() => {
    let recognitionSent = false;

    class FakeRecognition {
      lang = '';
      continuous = false;
      interimResults = false;
      maxAlternatives = 1;
      onresult: ((event: unknown) => void) | null = null;
      onerror: ((event: unknown) => void) | null = null;
      onend: (() => void) | null = null;
      onstart: (() => void) | null = null;

      start() {
        if (recognitionSent) return;
        recognitionSent = true;
        window.setTimeout(() => {
          const results = [{
            0: { transcript: 'Hello Jalora' },
            isFinal: true,
            length: 1,
          }];
          this.onresult?.({ resultIndex: 0, results });
        }, 50);
      }

      stop() {}
      abort() {}
    }

    class FakeWebSocket {
      static CONNECTING = 0;
      static OPEN = 1;
      static CLOSING = 2;
      static CLOSED = 3;
      binaryType = '';
      readyState = FakeWebSocket.CONNECTING;
      onopen: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onclose: (() => void) | null = null;
      onmessage: ((event: { data: string }) => void) | null = null;

      constructor() {
        window.setTimeout(() => {
          this.readyState = FakeWebSocket.OPEN;
          this.onopen?.();
          window.setTimeout(() => {
            this.emit({ type: 'ready', call_id: 'test-call', sample_rate: 16000 });
            this.emit({ type: 'greeting', text: 'Hello, I am Jalora.' });
            this.emit({ type: 'audio_end' });
          }, 0);
        }, 0);
      }

      send(data: string | ArrayBuffer) {
        if (typeof data !== 'string') return;
        const message = JSON.parse(data) as { type?: string; text?: string };
        if (message.type !== 'text') return;
        this.emit({ type: 'turn_status', status: 'processing' });
        this.emit({ type: 'user', text: message.text });
        this.emit({ type: 'agent', text: 'Hello! It is good to hear you.' });
        this.emit({ type: 'audio_end' });
        this.emit({ type: 'turn_status', status: 'listening' });
      }

      close() {
        this.readyState = FakeWebSocket.CLOSED;
        this.onclose?.();
      }

      private emit(payload: Record<string, unknown>) {
        this.onmessage?.({ data: JSON.stringify(payload) });
      }
    }

    Object.defineProperty(window, 'SpeechRecognition', { value: FakeRecognition });
    Object.defineProperty(window, 'WebSocket', { value: FakeWebSocket });
  });
  await authenticatedPage.reload();
  await authenticatedPage.locator('#composer').waitFor();

  await authenticatedPage
    .getByRole('button', { name: 'Start live voice call' })
    .click();
  await authenticatedPage
    .getByRole('button', { name: 'Start live call' })
    .click();

  await expect(authenticatedPage.getByText('Hello Jalora', { exact: true }))
    .toBeVisible({ timeout: 10000 });
  await expect(
    authenticatedPage.getByText('Hello! It is good to hear you.', { exact: true }),
  ).toBeVisible();
});
