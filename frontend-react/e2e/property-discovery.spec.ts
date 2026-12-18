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

test('Real Estate entry requires one role and shows only its relevant dashboard', async ({ page, request }) => {
  test.setTimeout(90_000);
  await openAuthenticatedApp(page, request);
  const authenticatedPage = page;
  await authenticatedPage.getByRole('button', { name: 'Real Estate', exact: true }).click();
  const roleChooser = authenticatedPage.getByRole('region', {
    name: 'Choose Real Estate role',
  });
  await expect(roleChooser).toBeVisible({ timeout: 30_000 });
  await expect(authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  })).toHaveCount(0);

  await roleChooser.getByRole('button', { name: 'Enter as Consumer / property seeker' }).click();
  let workspaceNavigation = authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  });
  await expect(workspaceNavigation.getByRole('button', { name: 'Discover Properties' })).toBeVisible();
  await expect(workspaceNavigation.getByRole('button', { name: 'My Listings' })).toHaveCount(0);

  await workspaceNavigation.getByRole('button', { name: 'Saved Properties' }).click();
  await authenticatedPage.getByRole('button', { name: 'Back to previous page' }).click();
  await expect(workspaceNavigation.getByRole('button', { name: 'Discover Properties' }))
    .toHaveAttribute('aria-current', 'page');

  await authenticatedPage.getByRole('button', { name: 'Change role' }).click();
  await roleChooser.getByRole('button', { name: 'Enter as Property owner' }).click();
  workspaceNavigation = authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  });
  await expect(workspaceNavigation.getByRole('button', { name: 'My Listings' })).toBeVisible();
  await expect(workspaceNavigation.getByRole('button', { name: 'Property Management' })).toBeVisible();
  await expect(workspaceNavigation.getByRole('button', { name: 'Discover Properties' })).toHaveCount(0);

  await authenticatedPage.getByRole('button', { name: 'Change role' }).click();
  await roleChooser.getByRole('button', { name: 'Enter as Landlord' }).click();
  workspaceNavigation = authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  });
  await expect(workspaceNavigation.getByRole('button', { name: 'Property Management' })).toBeVisible();

  await authenticatedPage.getByRole('button', { name: 'Change role' }).click();
  await roleChooser.getByRole('button', { name: 'Enter as Real estate agent' }).click();
  workspaceNavigation = authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  });
  await expect(workspaceNavigation.getByRole('button', { name: 'Leads & CRM' })).toBeVisible();
  await expect(workspaceNavigation.getByRole('button', { name: 'Property Management' })).toHaveCount(0);
  await expect(workspaceNavigation.getByRole('button', { name: 'Discover Properties' })).toHaveCount(0);
});

test('online property search displays opened, location-relevant source pages', async ({ page, request }) => {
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
        opened_count: 1,
        source: 'public_web_search',
        disclaimer: 'Limited public search results; verify details at the source.',
        results: [{
          title: 'Bright two-bedroom apartment',
          url: 'https://homes.example/listing/42',
          domain: 'homes.example',
          description: 'Two bedrooms, balcony and parking near Nairobi.',
          opened: true,
          page_title: 'Bright two-bedroom apartment in Nairobi',
          page_excerpt: 'Two bedrooms, balcony and parking near Nairobi, Kenya.',
        }],
      }),
    });
  });

  await authenticatedPage.getByRole('button', { name: 'Real Estate', exact: true }).click();
  await authenticatedPage.getByRole('region', {
    name: 'Choose Real Estate role',
  }).getByRole('button', {
    name: 'Enter as Consumer / property seeker',
  }).click();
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
    name: 'Bright two-bedroom apartment in Nairobi',
  })).toBeVisible();
  await expect(results).toContainText('1 opened and read');
  await expect(results).toContainText('Website opened; listing content extracted');
  await expect(results).toContainText('Two bedrooms, balcony and parking near Nairobi, Kenya.');
  await expect(results.getByRole('link', {
    name: 'Visit source website: homes.example',
  })).toHaveAttribute('href', 'https://homes.example/listing/42');
  await expect(results).toContainText('Limited public search results');
  expect(submittedQuery).toBe('two bedroom apartment near Nairobi');
});
