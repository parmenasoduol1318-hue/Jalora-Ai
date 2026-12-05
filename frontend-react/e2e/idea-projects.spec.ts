import { test, expect } from './fixtures/test-fixtures';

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
