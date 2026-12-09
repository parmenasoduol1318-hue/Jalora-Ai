import { test, expect } from '@playwright/test';

async function openAuthenticatedApp(page: import('@playwright/test').Page, request: import('@playwright/test').APIRequestContext) {
  const registration = await request.post('/api/auth/register', {
    data: {
      email: `property-discovery-${Date.now()}@test.com`,
      password: 'TestPass123!',
      name: 'Property Discovery E2E',
    },
  });
  expect(registration.status()).toBe(201);
  const { access_token: token } = await registration.json() as { access_token: string };
  await page.addInitScript((accessToken: string) => {
    localStorage.setItem('jalora_token', accessToken);
  }, token);
  await page.goto('/');
  await page.locator('#composer').waitFor({ state: 'visible', timeout: 30_000 });
}

test('consumer can add and switch to owner and landlord workspaces', async ({ page, request }) => {
  test.setTimeout(90_000);
  await openAuthenticatedApp(page, request);
  const authenticatedPage = page;
  await authenticatedPage.getByRole('button', { name: 'Real Estate', exact: true }).click();
  const workspaceSelect = authenticatedPage.locator(
    'select[aria-label="Real Estate workspace"]',
  );
  await expect(workspaceSelect).toBeVisible({ timeout: 30_000 });
  await expect(workspaceSelect.locator('option[value="owner"]'))
    .toHaveText('Add workspace: Property owner');
  await workspaceSelect.selectOption('owner');
  await expect(workspaceSelect).toHaveValue('owner');
  await expect(authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  }).getByRole('button', { name: 'My Listings' })).toBeVisible();
  await expect(authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  }).getByRole('button', { name: 'Property Management' })).toBeVisible();

  await workspaceSelect.selectOption('landlord');
  await expect(workspaceSelect).toHaveValue('landlord');
  await expect(authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  }).getByRole('button', { name: 'Property Management' })).toBeVisible();
});

test('online property search displays public source descriptions and links', async ({ page, request }) => {
  await openAuthenticatedApp(page, request);
  const authenticatedPage = page;
  let submittedQuery = '';
  await authenticatedPage.route('**/api/real-estate/discover/web-search**', async (route) => {
    expect(route.request().method()).toBe('GET');
    submittedQuery = route.request().url().includes('?')
      ? new URL(route.request().url()).searchParams.get('query') || ''
      : '';
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        success: true,
        query: submittedQuery,
        total: 1,
        source: 'public_web_search',
        disclaimer: 'Limited public search results; verify details at the source.',
        results: [{
          title: 'Bright two-bedroom apartment',
          url: 'https://homes.example/listing/42',
          domain: 'homes.example',
          description: 'Two bedrooms, balcony and parking near Nairobi.',
        }],
      }),
    });
  });

  await authenticatedPage.getByRole('button', { name: 'Real Estate', exact: true }).click();
  await authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  }).getByRole('button', { name: 'Discover Properties', exact: true }).click();
  await authenticatedPage.getByLabel('Search properties across the public web').check();
  await authenticatedPage.getByLabel('Natural language property search')
    .fill('two bedroom apartment near Nairobi');
  await authenticatedPage.locator('form').filter({
    has: authenticatedPage.getByLabel('Natural language property search'),
  }).getByRole('button', { name: 'Search online' }).click();

  const results = authenticatedPage.getByRole('region', {
    name: 'Public web property search results',
  });
  await expect(results.getByRole('heading', {
    name: 'Bright two-bedroom apartment',
  })).toBeVisible();
  await expect(results).toContainText('Two bedrooms, balcony and parking near Nairobi.');
  await expect(results.getByRole('link', {
    name: 'View property on homes.example',
  })).toHaveAttribute('href', 'https://homes.example/listing/42');
  await expect(results).toContainText('Limited public search results');
  expect(submittedQuery).toBe('two bedroom apartment near Nairobi');
});
