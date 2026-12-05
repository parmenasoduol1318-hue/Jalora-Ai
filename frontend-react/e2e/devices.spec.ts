import { test, expect } from './fixtures/test-fixtures';

test('shows screen polling separately from a recent device heartbeat', async ({
  authenticatedPage,
}) => {
  await authenticatedPage.route('**/api/devices', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([{
        id: 'android-poller-e2e',
        name: 'Test Android',
        platform: 'android',
        status: 'active',
        registration_status: 'paired',
        connectivity: 'online',
        scopes: ['remote.screen.control', 'location.report'],
        last_seen_at: new Date().toISOString(),
        screen_control_status: 'not_checking_in',
        screen_poller_seen_at: null,
        last_location: {
          latitude: -1.2921,
          longitude: 36.8219,
          accuracy_m: 25,
          reported_at: new Date().toISOString(),
          captured_at: new Date().toISOString(),
        },
      }]),
    });
  });

  await authenticatedPage.getByRole('button', { name: 'Devices & access' }).click();

  await expect(
    authenticatedPage.getByText('Test Android · android · online'),
  ).toBeVisible();
  await expect(
    authenticatedPage.getByText(/Command polling not polling/),
  ).toBeVisible();
  await expect(
    authenticatedPage.getByText(/Required: Jalora Companion and Android Accessibility/),
  ).toBeVisible();
  await expect(
    authenticatedPage.getByText(/Polling normally restores when Android reconnects/),
  ).toBeVisible();
  await expect(
    authenticatedPage.getByText(/Last known location -1\.2921, 36\.8219 · ±25m/),
  ).toBeVisible();
  const locationMap = authenticatedPage.getByRole("link", {
    name: "Open last-known location for Test Android on OpenStreetMap",
  });
  await expect(locationMap).toHaveAttribute(
    "href",
    "https://www.openstreetmap.org/?mlat=-1.2921&mlon=36.8219#map=16/-1.2921/36.8219",
  );
  await expect(locationMap).toHaveAttribute("rel", "noopener noreferrer");
  await expect(
    authenticatedPage.getByText(/shares these coordinates/),
  ).toBeVisible();
  authenticatedPage.once("dialog", async (dialog) => {
    expect(dialog.message()).toContain("exact coordinates will be shared");
    await dialog.dismiss();
  });
  await locationMap.click();
  await expect(authenticatedPage).toHaveURL(/\/$/);
});

test('routes last-known location consent through the native Android companion', async ({
  authenticatedPage,
}) => {
  const pairingUrl =
    'https://jalora-ai.vercel.app/device-companion#pair_request_id=location-pair&pair_code=location-code-123456789';
  await authenticatedPage.route('**/api/devices/pair-requests**', async (route) => {
    const request = route.request();
    const body = {
      id: 'location-pair',
      name: 'Location phone',
      platform: 'android',
      scopes: ['location.report'],
      status: 'pending',
      expires_at: new Date(Date.now() + 600_000).toISOString(),
      approved_device_id: null,
      pairing_url: request.method() === 'POST' ? pairingUrl : undefined,
    };
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(body),
    });
  });
  await authenticatedPage.getByRole('button', { name: 'Devices & access' }).click();
  const pairingPanel = authenticatedPage.locator('.device-access-panel').last();
  await pairingPanel.locator('select').first().selectOption('android');
  await pairingPanel.getByLabel('Device name').fill('Location phone');
  await pairingPanel.getByLabel(/report its last-known location/i).check();
  await pairingPanel.getByLabel(
    'I authorize this device to use the selected permissions.',
  ).check();
  await pairingPanel.getByRole('button', {
    name: 'Create Android companion pairing request',
  }).click();

  await expect(
    pairingPanel.getByRole('link', {
      name: 'Open pairing request in Jalora Android Companion',
    }),
  ).toBeVisible();
  await expect(pairingPanel).toContainText(
    'The Android companion asks for approximate location permission',
  );
  await expect(pairingPanel.getByRole('link', { name: 'Open pairing link' }))
    .toHaveCount(0);
});

test('prevents browser approval of Android location permission', async ({
  page,
}) => {
  await page.route(
    '**/api/devices/pair-requests/location-only/target',
    async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: 'location-only',
          name: 'Location phone',
          platform: 'android',
          scopes: ['location.report'],
          status: 'pending',
          expires_at: new Date(Date.now() + 600_000).toISOString(),
          requested_by: 'owner@example.test',
        }),
      });
    },
  );

  await page.goto(
    '/device-companion#pair_request_id=location-only&pair_code=location-code-123456789',
  );
  await expect(page.getByText(/This browser cannot approve Android/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve pairing' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Reject' })).toBeEnabled();
});

test('offers an Android app link and local QR for short-lived pairing', async ({
  authenticatedPage,
}) => {
  const pairingUrl =
    'https://jalora-ai.vercel.app/device-companion#pair_request_id=pairing-e2e&pair_code=e2e-one-time-code-1234567890';
  await authenticatedPage.route('**/api/devices/pair-requests**', async (route) => {
    const request = route.request();
    const body = {
      id: 'pairing-e2e',
      name: 'My Android phone',
      platform: 'android',
      scopes: ['remote.browser.open_url', 'remote.screen.control'],
      status: 'pending',
      expires_at: new Date(Date.now() + 600_000).toISOString(),
      approved_device_id: null,
      pairing_url: request.method() === 'POST' ? pairingUrl : undefined,
    };
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(body),
    });
  });
  await authenticatedPage.getByRole('button', { name: 'Devices & access' }).click();
  const pairingPanel = authenticatedPage.locator('.device-access-panel').last();
  await pairingPanel.locator('select').first().selectOption('android');
  await pairingPanel.getByLabel('Device name').fill('My Android phone');
  await pairingPanel.getByLabel(/inspect and control the phone/i).check();
  await pairingPanel.getByLabel(
    'I authorize this device to use the selected permissions.',
  ).check();
  await pairingPanel.getByRole('button', {
    name: 'Create Android companion pairing request',
  }).click();

  const openLink = pairingPanel.getByRole('link', {
    name: 'Open pairing request in Jalora Android Companion',
  });
  await expect(openLink).toHaveAttribute(
    'href',
    /^intent:\/\/pair\?pairing_url=.*#Intent;scheme=jalora-companion;package=com\.jalora\.companion;/,
  );
  await expect(
    pairingPanel.locator('.android-pairing svg'),
  ).toBeVisible();
  await expect(
    pairingPanel.locator('.android-pairing svg title'),
  ).toHaveText('One-time Jalora Android pairing QR code');
  await expect(pairingPanel.getByLabel('Pairing link')).toHaveValue(
    /#pair_request_id=.*pair_code=/,
  );
  const href = await openLink.getAttribute('href');
  const deepLink = new URL(href || '');
  expect(deepLink.searchParams.get('pairing_url')).toBe(pairingUrl);
  expect(deepLink.hash).toContain(
    `S.browser_fallback_url=${encodeURIComponent(pairingUrl)}`,
  );
  expect(deepLink.href).not.toContain('device_token');
  await expect(pairingPanel).toContainText(
    'the device token is issued to the app only after you review',
  );
  await expect(pairingPanel).toContainText(
    'This project has no Play Store installer',
  );
});
