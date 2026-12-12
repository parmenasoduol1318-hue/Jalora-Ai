import { readFile } from 'node:fs/promises';
import { test, expect } from './fixtures/test-fixtures';

function minimalPdf(marker: string): Buffer {
  const textStream = `BT /F1 12 Tf 72 720 Td (${marker}) Tj ET\n`;
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    `<< /Length ${Buffer.byteLength(textStream, 'ascii')} >>\nstream\n${textStream}endstream`,
  ];
  let content = `%PDF-1.4\n% ${marker}\n`;
  const offsets = objects.map((object, index) => {
    const offset = Buffer.byteLength(content, 'ascii');
    content += `${index + 1} 0 obj\n${object}\nendobj\n`;
    return offset;
  });
  const xrefOffset = Buffer.byteLength(content, 'ascii');
  content += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets) {
    content += `${offset.toString().padStart(10, '0')} 00000 n \n`;
  }
  content += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\n`;
  content += `startxref\n${xrefOffset}\n%%EOF\n`;
  return Buffer.from(content, 'ascii');
}

test('agency staff records a property lead, viewing, offer, and follow-up', async ({
  authenticatedPage,
  browser,
  request,
}) => {
  test.setTimeout(90_000);
  const ownerToken = await authenticatedPage.evaluate(
    () => localStorage.getItem('jalora_token'),
  );
  if (!ownerToken) throw new Error('Authenticated agency owner token is missing.');
  const ownerHeaders = { Authorization: `Bearer ${ownerToken}` };

  const organizationResponse = await request.post('/api/organizations', {
    headers: ownerHeaders,
    data: {
      name: 'E2E Property Agency',
      slug: `e2e-property-agency-${Date.now()}`,
      country: 'KE',
    },
  });
  expect(organizationResponse.status()).toBe(201);
  const organization = (await organizationResponse.json()).organization;

  const agentEmail = `agency-agent-${Date.now()}@test.com`;
  const registration = await request.post('/api/auth/register', {
    data: { email: agentEmail, password: 'TestPass123!', name: 'Agency Agent' },
  });
  expect(registration.status()).toBe(201);
  const agentToken = (await registration.json()).access_token as string;
  const invitationResponse = await request.post(
    `/api/organizations/${organization.id}/invitations`,
    {
      headers: ownerHeaders,
      data: { email: agentEmail, role: 'member' },
    },
  );
  expect(invitationResponse.status()).toBe(201);
  const invitation = (await invitationResponse.json()).invitation;
  const accepted = await request.post('/api/organizations/invitations/accept', {
    headers: { Authorization: `Bearer ${agentToken}` },
    data: { token: invitation.token },
  });
  expect(accepted.status()).toBe(200);
  const memberResponse = await request.get(
    `/api/organizations/${organization.id}/members`,
    { headers: ownerHeaders },
  );
  expect(memberResponse.status()).toBe(200);
  const agentUserId = (await memberResponse.json()).members.find(
    (member: { email: string }) => member.email === agentEmail,
  ).user_id as string;
  const agentWorkspace = await request.put(
    '/api/real-estate/account/workspaces',
    {
      headers: { Authorization: `Bearer ${agentToken}` },
      data: {
        roles: ['agent'],
        preferred_role: 'agent',
        onboarding_complete: true,
      },
    },
  );
  expect(agentWorkspace.status()).toBe(200);

  const listingResponse = await request.post('/api/real-estate/listings', {
    headers: ownerHeaders,
    data: {
      title: 'E2E Agency Draft Property',
      city: 'Nairobi',
      listing_type: 'sale',
      price: 8500000,
    },
  });
  expect(listingResponse.status()).toBe(201);
  const listingId = (await listingResponse.json()).listing.id as string;

  await authenticatedPage.goto('about:blank');
  await authenticatedPage.addInitScript(
    (token: string) => {
      localStorage.setItem('jalora_token', token);
      localStorage.setItem('jalora_real_estate_section', 'agents');
    },
    agentToken,
  );
  await authenticatedPage.route('**/api/real-estate/market-intelligence', (route) =>
    route.fulfill({
      status: 503,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'Market data temporarily unavailable.' }),
    }),
  );
  await authenticatedPage.goto('/');
  await expect(authenticatedPage.locator('#composer')).toBeVisible();
  await authenticatedPage.locator('.sidebar .nav-item', {
    hasText: /real estate/i,
  }).click();
  const agentSection = authenticatedPage.locator(
    'section[aria-label="Agents and agencies"]',
  );
  const profileForm = agentSection.locator('form');
  await profileForm.getByPlaceholder(
    'License or registration number (if applicable)',
  ).fill('KE-REA-E2E-001');
  await profileForm.getByPlaceholder('Professional bio').fill(
    'Local agency profile used for an end-to-end workflow.',
  );
  await profileForm.getByPlaceholder(
    'Specializations (comma separated)',
  ).fill('residential, sales');
  const profileSaveResponse = authenticatedPage.waitForResponse((response) =>
    response.url().endsWith('/api/real-estate/agents/me/profile')
    && response.request().method() === 'PUT',
  );
  await profileForm.getByRole('button', { name: 'Save agent profile' }).click();
  const savedProfileResponse = await profileSaveResponse;
  expect(savedProfileResponse.status()).toBe(200);
  expect((await savedProfileResponse.json()).profile.license_number).toBe(
    'KE-REA-E2E-001',
  );
  await expect(agentSection).toContainText('KE-REA-E2E-001');
  const savedProfile = await request.get(
    '/api/real-estate/agents/me/profile',
    { headers: { Authorization: `Bearer ${agentToken}` } },
  );
  expect(savedProfile.status()).toBe(200);
  expect((await savedProfile.json()).profile.specializations).toEqual([
    'residential',
    'sales',
  ]);

  await expect(authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  })).toBeVisible();
  await authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  }).getByRole('button', { name: 'Leads & CRM' }).click();

  const leadName = 'E2E Agency Enquiry';
  const crm = authenticatedPage.locator('section[aria-label="Leads and CRM"]');
  await crm.locator('input[placeholder="Lead name"]').fill(leadName);
  await crm.locator('input[placeholder="Email"]').fill('prospect@example.test');
  await crm.locator('select').first().selectOption(listingId);
  await crm.getByRole('button', { name: 'Add Lead' }).click();
  await expect(crm.getByText(leadName, { exact: true })).toBeVisible();
  await crm.getByLabel(`Stage for ${leadName}`).selectOption('qualified');
  const stageUpdateResponse = authenticatedPage.waitForResponse((response) =>
    response.url().includes('/api/real-estate/leads/')
    && response.request().method() === 'PATCH',
  );
  await crm.getByRole('button', { name: 'Save stage' }).click();
  const savedStageResponse = await stageUpdateResponse;
  expect(savedStageResponse.status()).toBe(200);
  expect((await savedStageResponse.json()).lead.stage).toBe('qualified');
  await expect(crm.getByLabel(`Stage for ${leadName}`)).toHaveValue('qualified');
  const updatedLead = await request.get('/api/real-estate/leads', {
    headers: { Authorization: `Bearer ${agentToken}` },
  });
  expect(updatedLead.status()).toBe(200);
  expect(
    (await updatedLead.json()).leads.find((lead: { name: string }) => lead.name === leadName)
      .stage,
  ).toBe('qualified');

  const nextFollowUp = new Date(Date.now() + 3 * 24 * 60 * 60 * 1000);
  const localFollowUpTime = new Date(
    nextFollowUp.getTime() - nextFollowUp.getTimezoneOffset() * 60_000,
  ).toISOString().slice(0, 16);
  await crm.getByLabel(`Next follow-up time for ${leadName}`).fill(localFollowUpTime);
  await crm.getByRole('button', { name: 'Schedule follow-up' }).click();
  await expect(crm).toContainText('Follow-up:');

  const followUp = 'Confirmed the buyer is ready to review the property.';
  await crm.getByLabel(`Follow-up type for ${leadName}`).selectOption('call');
  await crm.getByLabel(`Follow-up note for ${leadName}`).fill(followUp);
  await crm.getByRole('button', { name: 'Log follow-up' }).click();
  await expect(crm.getByText(followUp, { exact: true })).toBeVisible();
  await authenticatedPage.getByRole('button', { name: 'Overview', exact: true }).click();
  const agentOverview = authenticatedPage.getByRole('region', {
    name: 'Real Estate overview',
  });
  await expect(agentOverview).toContainText('Your agent workspace');
  await expect(agentOverview).toContainText('Leads');
  await expect(agentOverview).toContainText('Viewings');
  await expect(
    agentOverview.getByRole('button', { name: 'Open Leads & CRM: Leads' }),
  ).toBeVisible();
  await authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  }).getByRole('button', { name: 'Leads & CRM' }).click();

  await authenticatedPage.getByRole('button', {
    name: 'Viewings & Appointments',
  }).click();
  const viewings = authenticatedPage.locator(
    'section[aria-label="Viewings and appointments"]',
  );
  const viewingTime = new Date(Date.now() + 2 * 24 * 60 * 60 * 1000);
  const localViewingTime = new Date(
    viewingTime.getTime() - viewingTime.getTimezoneOffset() * 60_000,
  ).toISOString().slice(0, 16);
  await viewings.locator('select').nth(0).selectOption(listingId);
  await viewings.locator('select').nth(1).selectOption({
    label: leadName,
  });
  await viewings.locator('input[type="datetime-local"]').fill(localViewingTime);
  await viewings.getByRole('button', { name: 'Schedule' }).click();
  await expect(viewings.getByText(/E2E Agency Draft Property · requested/)).toBeVisible();

  await authenticatedPage.getByRole('button', { name: 'Transactions' }).click();
  const transactions = authenticatedPage.locator(
    'section[aria-label="Transactions"]',
  );
  await transactions.locator('form').first().locator('select').first().selectOption(listingId);
  await transactions.getByLabel('Offer enquiry').selectOption({ label: leadName });
  await transactions.locator('input[placeholder="Buyer name"]').fill(leadName);
  await transactions.locator('input[placeholder="Offer amount (KES)"]').fill('8200000');
  await transactions.getByRole('button', { name: 'Record Offer' }).click();
  await expect(transactions.getByText('Enquiry: E2E Agency Enquiry')).toBeVisible();

  const ownerPage = await browser.newPage();
  await ownerPage.addInitScript(
    (token: string) => localStorage.setItem('jalora_token', token),
    ownerToken,
  );
  await ownerPage.goto('/');
  await ownerPage.locator('.sidebar .nav-item', {
    hasText: /real estate/i,
  }).click();
  await ownerPage.getByRole('button', { name: 'Agencies & Teams' }).click();
  const agencyTeam = ownerPage.locator('section[aria-label="Agency team"]');
  await expect(agencyTeam).toContainText(agentUserId);
  await ownerPage.getByRole('button', { name: 'Agents', exact: true }).click();
  const ownerAgentSection = ownerPage.locator(
    'section[aria-label="Agents and agencies"]',
  );
  await expect(ownerAgentSection).toContainText('Agency inventory');
  await expect(ownerAgentSection).toContainText('Agent profiles');
  await ownerPage.close();
});

test('multi-role onboarding switches workspace capabilities', async ({
  authenticatedPage,
  request,
}) => {
  const token = await authenticatedPage.evaluate(
    () => localStorage.getItem('jalora_token'),
  );
  if (!token) throw new Error('Authenticated workspace token is missing.');
  const headers = { Authorization: `Bearer ${token}` };

  await authenticatedPage.goto('about:blank');
  await authenticatedPage.addInitScript(
    (authToken: string) => localStorage.setItem('jalora_token', authToken),
    token,
  );
  await authenticatedPage.goto('/');
  await authenticatedPage.locator('.sidebar .nav-item', {
    hasText: /real estate/i,
  }).click();

  const onboarding = authenticatedPage.locator(
    'section[aria-label="Real Estate onboarding"]',
  );
  await expect(onboarding).toBeVisible();
  await onboarding.getByLabel('Explore properties').uncheck();
  await onboarding.getByLabel('View a rental lease').check();
  await onboarding.getByLabel('Manage properties I own').check();
  await onboarding.getByRole('button', { name: 'Save choices' }).click();
  const workspace = authenticatedPage.getByRole('combobox', {
    name: 'Real Estate workspace',
  });
  await expect(workspace).toHaveValue('tenant');

  const saved = await request.get('/api/real-estate/account/workspaces', {
    headers,
  });
  expect(saved.status()).toBe(200);
  expect((await saved.json()).roles).toEqual(['tenant', 'owner']);

  await workspace.selectOption('tenant');
  const tenantNav = authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  });
  await expect(tenantNav.getByRole('button', { name: 'Tenant Portal' })).toBeVisible();
  await expect(
    tenantNav.getByRole('button', { name: 'Property Management' }),
  ).toHaveCount(0);
  await tenantNav.getByRole('button', { name: 'Overview' }).click();
  const overview = authenticatedPage.getByRole('region', {
    name: 'Real Estate overview',
  });
  await expect(overview).toContainText('Your tenant workspace');
  await expect(overview).toContainText('Linked leases');
  await expect(
    overview.getByRole('button', { name: 'Open Tenant Portal: Linked leases' }),
  ).toBeVisible();

  await workspace.selectOption('owner');
  await expect(
    tenantNav.getByRole('button', { name: 'Property Management' }),
  ).toBeVisible();
  await expect(overview).toContainText('Your property owner workspace');
  await expect(overview).toContainText('Active leases');
  await expect(
    overview.getByRole('button', { name: 'Open Property Management: Active leases' }),
  ).toBeVisible();
});

test('Real Estate has clear persona spaces and explains marketplace listing sources', async ({
  authenticatedPage,
}) => {
  const token = await authenticatedPage.evaluate(
    () => localStorage.getItem('jalora_token'),
  );
  if (!token) throw new Error('Authenticated workspace token is missing.');

  await authenticatedPage.goto('about:blank');
  await authenticatedPage.addInitScript(
    (authToken: string) => localStorage.setItem('jalora_token', authToken),
    token,
  );
  await authenticatedPage.goto('/');
  await authenticatedPage.locator('.sidebar .nav-item', {
    hasText: /real estate/i,
  }).click();

  const spaces = authenticatedPage.getByRole('region', {
    name: 'Real Estate role workspaces',
  });
  await expect(spaces.getByRole('heading', {
    name: 'Consumers & property seekers',
  })).toBeVisible();
  await expect(spaces.getByRole('heading', {
    name: 'Tenants & renters',
  })).toBeVisible();
  await expect(spaces.getByRole('heading', {
    name: 'Property owners & landlords',
  })).toBeVisible();
  await expect(spaces.getByRole('heading', {
    name: 'Property managers',
  })).toBeVisible();
  await expect(spaces.getByRole('heading', {
    name: 'Agents & agencies',
  })).toBeVisible();
  await expect(spaces.getByRole('heading', {
    name: 'Property developers',
  })).toBeVisible();

  await spaces.getByRole('button', { name: 'Manage my properties' }).click();
  const workspace = authenticatedPage.getByRole('combobox', {
    name: 'Real Estate workspace',
  });
  await expect(workspace).toHaveValue('owner');
  const overview = authenticatedPage.getByRole('region', {
    name: 'Real Estate overview',
  });
  await expect(overview).toContainText('Your property owner workspace');
  await expect(overview.getByRole('button', {
    name: 'Open Property Management: Active leases',
  })).toBeVisible();

  await spaces.getByRole('button', { name: 'Explore properties' }).click();
  await expect(workspace).toHaveValue('consumer');
  await authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  }).getByRole('button', { name: 'Discover Properties', exact: true }).click();
  const discovery = authenticatedPage.getByRole('region', {
    name: 'Discover properties',
  });
  await expect(discovery.locator('aside[aria-label="Property listing sources"]'))
    .toContainText('Listings are not independently verified');

  await spaces.getByRole('button', { name: 'Open developer workspace' }).click();
  await expect(workspace).toHaveValue('developer');
  await expect(authenticatedPage.getByRole('region', {
    name: 'Property developments',
  })).toContainText('Development and unit inventory');
  const developmentSection = authenticatedPage.getByRole('region', {
    name: 'Property developments',
  });
  await developmentSection.getByPlaceholder('Development name').fill('E2E Developer Project');
  await developmentSection.getByPlaceholder('City').fill('Nairobi');
  await developmentSection.getByRole('button', { name: 'Create development' }).click();
  await expect(developmentSection).toContainText('E2E Developer Project');
  await developmentSection.getByLabel('Development for unit').selectOption({
    label: 'E2E Developer Project',
  });
  await developmentSection.getByLabel('Unit reference').fill('A-101');
  await developmentSection.getByLabel('Unit bedrooms').fill('3');
  await developmentSection.getByLabel('Unit price').fill('18000000');
  await developmentSection.getByRole('button', { name: 'Add unit' }).click();
  await expect(developmentSection.getByLabel('Development units')).toContainText('A-101');

  await spaces.getByRole('button', { name: 'Open investor workspace' }).click();
  await expect(workspace).toHaveValue('investor');
  const investorNav = authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  });
  await expect(investorNav.getByRole('button', {
    name: 'Market Intelligence',
  })).toBeVisible();
  await expect(investorNav.getByRole('button', {
    name: 'Property Management',
  })).toHaveCount(0);
  await expect(investorNav.getByRole('button', {
    name: 'Leads & CRM',
  })).toHaveCount(0);
  await investorNav.getByRole('button', { name: 'Overview' }).click();
  await expect(authenticatedPage.getByRole('region', {
    name: 'Real Estate overview',
  })).toContainText('Saved opportunities');
});

test('listing owners can post and preview property tour videos', async ({
  authenticatedPage,
  request,
}) => {
  const token = await authenticatedPage.evaluate(
    () => localStorage.getItem('jalora_token'),
  );
  if (!token) throw new Error('Authenticated property owner token is missing.');
  const headers = { Authorization: `Bearer ${token}` };
  const workspaceResponse = await request.put(
    '/api/real-estate/account/workspaces',
    {
      headers,
      data: {
        roles: ['owner'],
        preferred_role: 'owner',
        onboarding_complete: true,
      },
    },
  );
  expect(workspaceResponse.status()).toBe(200);
  const listingResponse = await request.post('/api/real-estate/listings', {
    headers,
    data: {
      title: 'E2E Video Property',
      city: 'Nairobi',
      listing_type: 'rent',
      price: 50000,
    },
  });
  expect(listingResponse.status()).toBe(201);
  const listingId = (await listingResponse.json()).listing.id as string;
  await authenticatedPage.goto('about:blank');
  const videoBase64 = await authenticatedPage.evaluate(async () => {
    const canvas = document.createElement('canvas');
    canvas.width = 320;
    canvas.height = 180;
    const context = canvas.getContext('2d');
    if (!context || typeof MediaRecorder === 'undefined') {
      throw new Error('This browser cannot generate a video test fixture.');
    }
    const stream = canvas.captureStream(8);
    const recorder = new MediaRecorder(stream, { mimeType: 'video/webm;codecs=vp8' });
    const chunks: BlobPart[] = [];
    const stopped = new Promise<Blob>((resolve, reject) => {
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data);
      };
      recorder.onstop = () => resolve(new Blob(chunks, { type: 'video/webm' }));
      recorder.onerror = () => reject(new Error('Browser video fixture recording failed.'));
    });
    recorder.start();
    const frame = window.setInterval(() => {
      context.fillStyle = '#1d4ed8';
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.fillStyle = '#ffffff';
      context.fillText('Property tour', 24, 48);
    }, 100);
    await new Promise((resolve) => window.setTimeout(resolve, 900));
    window.clearInterval(frame);
    recorder.stop();
    const blob = await stopped;
    stream.getTracks().forEach((track) => track.stop());
    const bytes = new Uint8Array(await blob.arrayBuffer());
    let binary = '';
    bytes.forEach((byte) => { binary += String.fromCharCode(byte); });
    return btoa(binary);
  });
  const video = Buffer.from(videoBase64, 'base64');
  const uploadResponse = await request.post(
    `/api/real-estate/listings/${listingId}/media`,
    {
      headers,
      multipart: {
        file: {
          name: 'property-tour.webm',
          mimeType: 'video/webm',
          buffer: video,
        },
      },
    },
  );
  expect(uploadResponse.status()).toBe(201);

  await authenticatedPage.goto('/');
  await authenticatedPage.evaluate(() =>
    localStorage.setItem('jalora_real_estate_section', 'my-listings'),
  );
  await authenticatedPage.locator('.sidebar .nav-item', {
    hasText: /real estate/i,
  }).click();
  const workspace = authenticatedPage.getByRole('navigation', {
    name: 'Real Estate workspace',
  });
  await workspace.getByRole('button', { name: 'My Listings' }).click();
  const listings = authenticatedPage.getByRole('region', { name: 'My listings' });
  await expect(listings).toContainText('E2E Video Property');
  const propertyVideo = listings.getByLabel('E2E Video Property property video');
  await expect(propertyVideo).toBeVisible();
  await expect.poll(() =>
    propertyVideo.evaluate((element) => (element as HTMLVideoElement).readyState),
  ).toBeGreaterThan(0);
});

test('seller and buyer review a sale agreement draft in their own workspaces', async ({
  authenticatedPage,
  browser,
  request,
}) => {
  test.setTimeout(90_000);
  const sellerToken = await authenticatedPage.evaluate(
    () => localStorage.getItem('jalora_token'),
  );
  if (!sellerToken) throw new Error('Authenticated seller token is missing.');
  const sellerHeaders = { Authorization: `Bearer ${sellerToken}` };
  const stamp = Date.now();
  const organizationResponse = await request.post('/api/organizations', {
    headers: sellerHeaders,
    data: {
      name: `E2E Sale Agency ${stamp}`,
      slug: `e2e-sale-agency-${stamp}`,
      country: 'KE',
    },
  });
  expect(organizationResponse.status()).toBe(201);
  const organizationId = (await organizationResponse.json()).organization.id as string;
  const buyerEmail = `sale-buyer-${stamp}@test.com`;
  const registration = await request.post('/api/auth/register', {
    data: {
      email: buyerEmail,
      password: 'TestPass123!',
      name: 'E2E Sale Buyer',
    },
  });
  expect(registration.status()).toBe(201);
  const buyerToken = (await registration.json()).access_token as string;
  const invitationResponse = await request.post(
    `/api/organizations/${organizationId}/invitations`,
    {
      headers: sellerHeaders,
      data: { email: buyerEmail, role: 'member' },
    },
  );
  expect(invitationResponse.status()).toBe(201);
  const invitation = (await invitationResponse.json()).invitation;
  const acceptedInvitation = await request.post(
    '/api/organizations/invitations/accept',
    {
      headers: { Authorization: `Bearer ${buyerToken}` },
      data: { token: invitation.token },
    },
  );
  expect(acceptedInvitation.status()).toBe(200);

  const listingTitle = `E2E Bilateral Sale ${stamp}`;
  const listingResponse = await request.post('/api/real-estate/listings', {
    headers: sellerHeaders,
    data: {
      title: listingTitle,
      listing_type: 'sale',
      price: 8750000,
      currency: 'KES',
    },
  });
  expect(listingResponse.status()).toBe(201);
  const listingId = (await listingResponse.json()).listing.id as string;
  const buyerHeaders = {
    Authorization: `Bearer ${buyerToken}`,
    'X-Organization-ID': organizationId,
  };
  const leadResponse = await request.post('/api/real-estate/leads', {
    headers: buyerHeaders,
    data: {
      listing_id: listingId,
      name: 'E2E Sale Buyer',
      email: buyerEmail,
    },
  });
  expect(leadResponse.status()).toBe(201);
  const leadId = (await leadResponse.json()).lead.id as string;
  const offerResponse = await request.post('/api/real-estate/offers', {
    headers: sellerHeaders,
    data: {
      listing_id: listingId,
      lead_id: leadId,
      buyer_name: 'E2E Sale Buyer',
      amount: 8750000,
      currency: 'KES',
      terms: 'Subject to independent title review.',
    },
  });
  expect(offerResponse.status()).toBe(201);
  const offerId = (await offerResponse.json()).offer.id as string;
  const acceptedOffer = await request.patch(`/api/real-estate/offers/${offerId}`, {
    headers: sellerHeaders,
    data: { status: 'accepted' },
  });
  expect(acceptedOffer.status()).toBe(200);
  const dealResponse = await request.post('/api/real-estate/deals', {
    headers: sellerHeaders,
    data: { listing_id: listingId, offer_id: offerId },
  });
  expect(dealResponse.status()).toBe(201);
  const dealId = (await dealResponse.json()).deal.id as string;

  await authenticatedPage.evaluate(() => {
    localStorage.setItem('jalora_real_estate_section', 'transactions');
  });
  await authenticatedPage.locator('.sidebar .nav-item', {
    hasText: /real estate/i,
  }).click();
  const sellerTransactions = authenticatedPage.locator(
    'section[aria-label="Transactions"]',
  );
  await expect(sellerTransactions).toBeVisible();
  await expect(sellerTransactions.getByText(listingTitle, { exact: true }).last()).toBeVisible();
  await sellerTransactions.getByLabel(`Sale agreement title ${dealId}`).fill(
    'Sale Agreement Working Draft',
  );
  await sellerTransactions.getByLabel(
    `Additional sale agreement terms ${dealId}`,
  ).fill('Completion subject to independent review.');
  const draftResponse = authenticatedPage.waitForResponse((response) =>
    response.url().endsWith(`/api/real-estate/deals/${dealId}/documents`)
      && response.request().method() === 'POST',
  );
  await sellerTransactions.getByRole('button', {
    name: 'Create sale agreement draft',
  }).click();
  const draftResult = await draftResponse;
  expect(draftResult.status()).toBe(201);
  const documentId = (await draftResult.json()).document.id as string;
  const sellerSubmitResponse = authenticatedPage.waitForResponse((response) =>
    response.url().endsWith(`/api/real-estate/deals/${dealId}/documents/${documentId}/submit`),
  );
  await sellerTransactions.getByRole('button', {
    name: 'Submit draft for review',
  }).click();
  expect((await sellerSubmitResponse).status()).toBe(200);

  const buyerContext = await browser.newContext();
  try {
    const buyerPage = await buyerContext.newPage();
    await buyerPage.addInitScript(
      (token: string) => localStorage.setItem('jalora_token', token),
      buyerToken,
    );
    await buyerPage.goto(new URL('/', authenticatedPage.url()).toString());
    await buyerPage.getByRole('button', { name: 'Real Estate', exact: true }).click();
    await expect(
      buyerPage.getByRole('navigation', { name: 'Real Estate workspace' }),
    ).toBeVisible();
    await buyerPage.getByRole('button', { name: 'Transactions' }).click();
    const buyerTransactions = buyerPage.locator(
      'section[aria-label="Transactions"]',
    );
    await expect(buyerTransactions.getByText(listingTitle, { exact: true }).last()).toBeVisible();
    await buyerTransactions.getByRole('button', {
      name: 'Load sale documents',
    }).click();
    const buyerDocument = buyerTransactions.locator(
      'article[aria-label="Sale document Sale Agreement Working Draft"]',
    );
    await expect(buyerDocument).toContainText('submitted');
    await buyerDocument.getByLabel(`Review note ${documentId}`).fill(
      'Buyer reviewed all draft terms.',
    );
    const buyerReviewResponse = buyerPage.waitForResponse((response) =>
      response.url().endsWith(
        `/api/real-estate/deals/${dealId}/documents/${documentId}/review`,
      ),
    );
    await buyerDocument.getByRole('button', { name: 'Approve as buyer' }).click();
    expect((await buyerReviewResponse).status()).toBe(200);

    await sellerTransactions.getByRole('button', {
      name: 'Load sale documents',
    }).click();
    const sellerDocument = sellerTransactions.locator(
      'article[aria-label="Sale document Sale Agreement Working Draft"]',
    );
    await expect(sellerDocument).toContainText('counterparty_approved');
    await sellerDocument.getByLabel(`Review note ${documentId}`).fill(
      'Seller approves the reviewed draft.',
    );
    const sellerReviewResponse = authenticatedPage.waitForResponse((response) =>
      response.url().endsWith(
        `/api/real-estate/deals/${dealId}/documents/${documentId}/review`,
      ),
    );
    await sellerDocument.getByRole('button', {
      name: 'Finalize seller approval',
    }).click();
    expect((await sellerReviewResponse).status()).toBe(200);
    await expect(sellerDocument).toContainText('approved');
    await expect(sellerTransactions.getByRole('button', {
      name: 'Move deal to closing',
    })).toBeVisible();
    await expect(sellerDocument).toContainText('NOT LEGAL ADVICE');

    const closingResponse = authenticatedPage.waitForResponse((response) =>
      response.url().endsWith(`/api/real-estate/deals/${dealId}`)
        && response.request().method() === 'PATCH',
    );
    await sellerTransactions.getByRole('button', {
      name: 'Move deal to closing',
    }).click();
    expect((await closingResponse).status()).toBe(200);
    await sellerTransactions.getByLabel(
      `Executed sale agreement PDF ${dealId}`,
    ).setInputFiles({
      name: 'executed-sale-agreement.pdf',
      mimeType: 'application/pdf',
      buffer: minimalPdf('E2E executed copy'),
    });
    const executedCopyResponse = authenticatedPage.waitForResponse((response) =>
      response.url().endsWith(
        `/api/real-estate/deals/${dealId}/documents/${documentId}/executed-copy/upload`,
      )
        && response.request().method() === 'POST',
    );
    await sellerTransactions.getByRole('button', {
      name: 'Upload and attach executed copy',
    }).click();
    const executedCopy = await executedCopyResponse;
    expect(executedCopy.status()).toBe(200);
    expect((await executedCopy.json()).document.executed_copy_document_id).toBeTruthy();
    await expect(sellerDocument.getByRole('button', {
      name: 'Download executed copy',
    })).toBeVisible();

    await buyerTransactions.getByRole('button', {
      name: 'Load sale documents',
    }).click();
    const buyerDownload = buyerPage.waitForEvent('download');
    await buyerDocument.getByRole('button', {
      name: 'Download executed copy',
    }).click();
    const downloadedCopy = await buyerDownload;
    expect(downloadedCopy.suggestedFilename()).toBe('executed-sale-agreement.pdf');
    const downloadedPath = await downloadedCopy.path();
    if (!downloadedPath) throw new Error('Buyer executed-copy download did not persist.');
    expect(await readFile(downloadedPath, 'utf8')).toContain('E2E executed copy');

    const completedResponse = authenticatedPage.waitForResponse((response) =>
      response.url().endsWith(`/api/real-estate/deals/${dealId}`)
        && response.request().method() === 'PATCH'
        && response.request().postDataJSON().status === 'closed',
    );
    await sellerDocument.getByRole('button', {
      name: 'Mark deal complete (manual record)',
    }).click();
    expect((await completedResponse).status()).toBe(200);
    await expect(sellerTransactions).toContainText('closed');
    await expect(sellerTransactions).toContainText(
      'Parties recorded completion; settlement is not verified.',
    );
  } finally {
    await buyerContext.close();
  }
});

test('public seeker submits an enquiry and requests a viewing from a published listing', async ({
  authenticatedPage,
  browser,
  request,
}) => {
  test.setTimeout(150_000);
  const ownerToken = await authenticatedPage.evaluate(
    () => localStorage.getItem('jalora_token'),
  );
  if (!ownerToken) throw new Error('Authenticated property owner token is missing.');
  const ownerHeaders = { Authorization: `Bearer ${ownerToken}` };
  const stamp = Date.now();

  const organizationResponse = await request.post('/api/organizations', {
    headers: ownerHeaders,
    data: {
      name: 'E2E Public Property Agency',
      slug: `e2e-public-property-agency-${stamp}`,
      country: 'KE',
    },
  });
  expect(organizationResponse.status()).toBe(201);
  const organization = (await organizationResponse.json()).organization;

  const listingResponse = await request.post('/api/real-estate/listings', {
    headers: ownerHeaders,
    data: {
      title: `E2E Public Seeker Property ${stamp}`,
      organization_id: organization.id,
      city: 'Nairobi',
      listing_type: 'rent',
      price: 50000,
      jalora_transaction_authorized: true,
    },
  });
  expect(listingResponse.status()).toBe(201);
  const listingId = (await listingResponse.json()).listing.id as string;
  for (const [status, note] of [
    ['pending_review', 'Submitting the public seeker acceptance listing.'],
    ['approved', 'Reviewed for the controlled public seeker acceptance test.'],
    ['active', 'Publishing the controlled public seeker acceptance listing.'],
  ] as const) {
    const transition = await request.post(
      `/api/real-estate/listings/${listingId}/transition`,
      { headers: ownerHeaders, data: { status, note } },
    );
    expect(transition.status()).toBe(200);
  }

  const externalTitle = `E2E Owner Platform Property ${stamp}`;
  const approvedPlatformUrl = 'https://owner-approved.example/listings/e2e-property';
  const externalListingResponse = await request.post('/api/real-estate/listings', {
    headers: ownerHeaders,
    data: {
      title: externalTitle,
      organization_id: organization.id,
      city: 'Nairobi',
      listing_type: 'rent',
      price: 60000,
      source_url: approvedPlatformUrl,
      jalora_transaction_authorized: false,
    },
  });
  expect(externalListingResponse.status()).toBe(201);
  const externalListingId = (await externalListingResponse.json()).listing.id as string;
  for (const [status, note] of [
    ['pending_review', 'Submitting the external-route acceptance listing.'],
    ['approved', 'Reviewed the external-route acceptance listing.'],
    ['active', 'Publishing the external-route acceptance listing.'],
  ] as const) {
    const transition = await request.post(
      `/api/real-estate/listings/${externalListingId}/transition`,
      { headers: ownerHeaders, data: { status, note } },
    );
    expect(transition.status()).toBe(200);
  }

  await authenticatedPage.getByRole('button', { name: 'Real Estate', exact: true }).click();
  await authenticatedPage.getByRole('button', { name: 'My Listings', exact: true }).click();
  const ownedListing = authenticatedPage
    .locator('section[aria-label="My listings"] .re-property-card')
    .filter({ hasText: `E2E Public Seeker Property ${stamp}` });
  await expect(ownedListing).toBeVisible();
  const photoDataUrl = await authenticatedPage.evaluate(() => {
    const canvas = document.createElement('canvas');
    canvas.width = 64;
    canvas.height = 64;
    const context = canvas.getContext('2d');
    if (!context) throw new Error('Could not generate the property photo fixture.');
    context.fillStyle = '#14785a';
    context.fillRect(0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/png');
  });
  const photoPayload = photoDataUrl.split(',')[1];
  if (!photoPayload) throw new Error('Generated property photo data is empty.');
  const photoUpload = authenticatedPage.waitForResponse((response) =>
    response.url().endsWith(`/api/real-estate/listings/${listingId}/media`)
    && response.request().method() === 'POST',
  );
  await ownedListing.locator('input[type="file"]').setInputFiles({
    name: 'e2e-property-photo.png',
    mimeType: 'image/png',
    buffer: Buffer.from(photoPayload, 'base64'),
  });
  expect((await photoUpload).status()).toBe(201);
  const ownerPhoto = ownedListing.getByRole('img', {
    name: `E2E Public Seeker Property ${stamp} property photograph`,
  });
  await expect(ownerPhoto).toBeVisible();
  await expect(ownerPhoto).toHaveJSProperty('naturalWidth', 64);

  const seekerEmail = `e2e-public-seeker-${stamp}@test.com`;
  const registration = await request.post('/api/auth/register', {
    data: {
      email: seekerEmail,
      password: 'TestPass123!',
      name: 'E2E Public Seeker',
    },
  });
  expect(registration.status()).toBe(201);
  const seekerToken = (await registration.json()).access_token as string;
  const seekerHeaders = { Authorization: `Bearer ${seekerToken}` };
  const seekerListings = await request.get('/api/real-estate/listings', {
    headers: seekerHeaders,
    params: { q: `E2E Public Seeker Property ${stamp}` },
  });
  expect(seekerListings.status()).toBe(200);
  expect((await seekerListings.json()).listings.some(
    (listing: { id: string }) => listing.id === listingId,
  )).toBe(true);
  const externalListings = await request.get('/api/real-estate/listings', {
    headers: seekerHeaders,
    params: { q: externalTitle },
  });
  expect(externalListings.status()).toBe(200);
  expect((await externalListings.json()).listings.some(
    (listing: { id: string }) => listing.id === externalListingId,
  )).toBe(true);

  await authenticatedPage.goto('about:blank');
  await authenticatedPage.addInitScript(
    (token: string) => {
      localStorage.setItem('jalora_token', token);
      localStorage.setItem('jalora_real_estate_section', 'discover');
    },
    seekerToken,
  );
  await authenticatedPage.goto('/');
  await expect(authenticatedPage.locator('#composer')).toBeVisible();
  await authenticatedPage.locator('.sidebar .nav-item', {
    hasText: /real estate/i,
  }).click();

  const discover = authenticatedPage.locator(
    'section[aria-label="Discover properties"]',
  );
  await expect(discover).toBeVisible();
  await discover.getByLabel('Search property name or description').fill(
    `E2E Public Seeker Property ${stamp}`,
  );
  await discover.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(discover.getByText('Loading listings...')).toBeHidden({
    timeout: 30_000,
  });
  const property = discover.locator('.re-property-card').filter({
    hasText: `E2E Public Seeker Property ${stamp}`,
  });
  await expect(property).toBeVisible();
  const publicPhoto = property.getByRole('img', {
    name: `E2E Public Seeker Property ${stamp} property photograph`,
  });
  await expect(publicPhoto).toBeVisible();
  await expect(publicPhoto).toHaveJSProperty('naturalWidth', 64);
  await property.getByRole('button', { name: 'View details' }).click();

  const details = authenticatedPage.getByRole('dialog', {
    name: `E2E Public Seeker Property ${stamp}`,
  });
  await details.getByLabel('Your name').fill('E2E Browser Seeker');
  await details.getByLabel('Email').fill(seekerEmail);
  await details.getByRole('button', { name: 'Submit enquiry' }).click();
  await expect(details.getByRole('status')).toContainText('Enquiry recorded');

  const viewingAt = new Date(Date.now() + 2 * 24 * 60 * 60 * 1000);
  const localViewingAt = new Date(
    viewingAt.getTime() - viewingAt.getTimezoneOffset() * 60_000,
  ).toISOString().slice(0, 16);
  await details.getByLabel('Requested viewing time').fill(localViewingAt);
  await details.getByRole('button', { name: 'Request viewing' }).click();
  await expect(authenticatedPage.getByText(
    'Viewing request recorded; owner notification is not confirmed.',
  )).toBeVisible();

  await details.getByRole('button', { name: 'Close property details' }).click();
  await discover.getByLabel('Search property name or description').fill(externalTitle);
  await discover.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(discover.getByText('Loading listings...')).toBeHidden({
    timeout: 30_000,
  });
  const externalProperty = discover.locator('.re-property-card').filter({
    hasText: externalTitle,
  });
  await expect(externalProperty).toBeVisible();
  await externalProperty.getByRole('button', { name: 'View details' }).click();
  const externalDetails = authenticatedPage.getByRole('dialog', { name: externalTitle });
  await expect(externalDetails.getByRole('link', {
    name: 'Open owner-approved platform',
  })).toHaveAttribute('href', approvedPlatformUrl);
  await expect(externalDetails.getByRole('heading', {
    name: 'Continue with the owner-approved platform',
  })).toBeVisible();
  await expect(externalDetails.getByRole('heading', {
    name: 'Enquire through Jalora',
  })).toHaveCount(0);

  const ownerLeads = await request.get('/api/real-estate/leads', {
    headers: ownerHeaders,
  });
  expect(ownerLeads.status()).toBe(200);
  const enquiry = (await ownerLeads.json()).leads.find(
    (lead: { listing_id: string; email: string }) =>
      lead.listing_id === listingId && lead.email === seekerEmail,
  );
  expect(enquiry).toBeTruthy();

  const ownerViewings = await request.get('/api/real-estate/viewings', {
    headers: ownerHeaders,
  });
  expect(ownerViewings.status()).toBe(200);
  expect(
    (await ownerViewings.json()).viewings.some(
      (viewing: { listing_id: string; status: string }) =>
        viewing.listing_id === listingId && viewing.status === 'requested',
    ),
  ).toBe(true);

  const ownerContext = await browser.newContext();
  try {
    const ownerPage = await ownerContext.newPage();
    await ownerPage.addInitScript(
      (token: string) => localStorage.setItem('jalora_token', token),
      ownerToken,
    );
    await ownerPage.goto(new URL('/', authenticatedPage.url()).toString());
    await ownerPage.getByRole('button', { name: 'Real Estate', exact: true }).click();
    const management = ownerPage.locator(
      'section[aria-label="Property management"]',
    );
    await ownerPage.getByRole('button', { name: 'Property Management' }).click();
    await expect(management).toBeVisible();
    const leaseForm = management.locator('form').filter({ hasText: 'Record lease' });
    await leaseForm.getByLabel('Lease enquiry (optional)').selectOption(enquiry.id);
    await expect(leaseForm.getByPlaceholder('Tenant name')).toHaveValue(
      'E2E Browser Seeker',
    );
    await leaseForm.getByLabel('Lease start').fill('2026-12-01T10:00');
    await leaseForm.getByLabel('Lease end').fill('2027-11-30T10:00');
    await leaseForm.getByLabel('Monthly rent').fill('50000');
    const leaseResponse = ownerPage.waitForResponse((response) =>
      response.url().endsWith('/api/real-estate/leases')
      && response.request().method() === 'POST',
    );
    await leaseForm.getByRole('button', { name: 'Create lease record' }).click();
    const leaseResult = await leaseResponse;
    expect(leaseResult.status()).toBe(201);
    const leaseId = (await leaseResult.json()).lease.id as string;
    const scheduleResponse = await request.post(
      '/api/real-estate/rent-schedules',
      {
        headers: ownerHeaders,
        data: {
          lease_id: leaseId,
          period_start: '2026-12-01T00:00:00Z',
          period_end: '2027-01-01T00:00:00Z',
          due_date: '2026-12-05T00:00:00Z',
          amount_due: 50000,
          currency: 'KES',
        },
      },
    );
    expect(scheduleResponse.status()).toBe(201);
    await expect(
      management.locator('strong').filter({ hasText: 'E2E Browser Seeker' }),
    ).toBeVisible();

    const invitationResponse = ownerPage.waitForResponse((response) =>
      response.url().endsWith(`/api/real-estate/leases/${leaseId}/tenant-invitation`)
      && response.request().method() === 'POST',
    );
    await management.getByRole('button', {
      name: 'Create tenant portal invitation',
    }).click();
    expect((await invitationResponse).status()).toBe(200);
    const invitationInput = management.getByLabel(
      'Tenant invitation token for E2E Browser Seeker',
    );
    await expect(invitationInput).toHaveValue(/.{30,}/);
    const invitationToken = await invitationInput.inputValue();

    await authenticatedPage.getByRole('button', {
      name: 'Close property details',
    }).click();
    await authenticatedPage.getByRole('button', {
      name: 'Tenant Portal',
      exact: true,
    }).click();
    const tenantPortal = authenticatedPage.locator(
      'section[aria-label="Tenant portal"]',
    );
    await expect(tenantPortal).toBeVisible();
    await tenantPortal.getByLabel('Tenant invitation code').fill(invitationToken);
    const claimResponse = authenticatedPage.waitForResponse((response) =>
      response.url().includes('/api/real-estate/tenant/claim'),
    );
    await tenantPortal.getByRole('button', { name: 'Link lease' }).click();
    expect((await claimResponse).status()).toBe(200);
    const linkedLease = tenantPortal.getByRole('article').filter({
      hasText: `E2E Public Seeker Property ${stamp}`,
    });
    await expect(linkedLease).toBeVisible();
    await expect(linkedLease).toContainText('balance KES 50,000');
  } finally {
    await ownerContext.close();
  }
});

test('property manager downloads a filtered rent-arrears report from Property Management', async ({
  authenticatedPage,
  request,
}) => {
  test.setTimeout(90_000);
  const ownerToken = await authenticatedPage.evaluate(
    () => localStorage.getItem('jalora_token'),
  );
  if (!ownerToken) throw new Error('Authenticated property owner token is missing.');
  const ownerHeaders = { Authorization: `Bearer ${ownerToken}` };
  const stamp = Date.now();
  const listingResponse = await request.post('/api/real-estate/listings', {
    headers: ownerHeaders,
    data: {
      title: `E2E Arrears Property ${stamp}`,
      listing_type: 'rent',
      city: 'Nairobi',
    },
  });
  expect(listingResponse.status()).toBe(201);
  const listingId = (await listingResponse.json()).listing.id as string;
  const leaseResponse = await request.post('/api/real-estate/leases', {
    headers: ownerHeaders,
    data: {
      property_id: listingId,
      tenant_name: 'E2E Arrears Tenant',
      start_date: '2026-11-01T00:00:00Z',
      end_date: '2027-10-31T00:00:00Z',
      rent_amount: 50000,
      currency: 'KES',
    },
  });
  expect(leaseResponse.status()).toBe(201);
  const leaseId = (await leaseResponse.json()).lease.id as string;
  const scheduleResponse = await request.post('/api/real-estate/rent-schedules', {
    headers: ownerHeaders,
    data: {
      lease_id: leaseId,
      period_start: '2026-12-01T00:00:00Z',
      period_end: '2027-01-01T00:00:00Z',
      due_date: '2026-12-05T00:00:00Z',
      amount_due: 50000,
      currency: 'KES',
    },
  });
  expect(scheduleResponse.status()).toBe(201);
  const scheduleId = (await scheduleResponse.json()).schedule.id as string;
  const paymentResponse = await request.post('/api/real-estate/rent-payments', {
    headers: ownerHeaders,
    data: {
      schedule_id: scheduleId,
      amount: 20000,
      currency: 'KES',
      payment_kind: 'manual_recorded',
      paid_at: '2026-12-09T10:00:00Z',
    },
  });
  expect(paymentResponse.status()).toBe(201);

  await authenticatedPage.evaluate(() => {
    localStorage.setItem('jalora_real_estate_section', 'property-management');
  });
  await authenticatedPage.locator('.sidebar .nav-item', {
    hasText: /real estate/i,
  }).click();
  const management = authenticatedPage.locator(
    'section[aria-label="Property management"]',
  );
  await expect(management).toBeVisible();
  await management.getByLabel('Arrears report as-of date').fill('2027-01-10');
  await management.getByLabel('Arrears report currency').fill('kes');

  const reportResponse = authenticatedPage.waitForResponse((response) =>
    response.url().includes('/api/real-estate/reports/rent-arrears.csv'),
  );
  const reportDownload = authenticatedPage.waitForEvent('download');
  await management.getByRole('button', { name: 'Download arrears CSV' }).click();
  const [report, download] = await Promise.all([reportResponse, reportDownload]);
  expect(report.status()).toBe(200);
  expect(report.headers()['content-disposition']).toContain(
    'rent-arrears-report.csv',
  );
  expect(report.headers()['x-report-as-of']).toBe('2027-01-10');
  const downloadPath = await download.path();
  if (!downloadPath) throw new Error('Rent-arrears CSV did not persist as a download.');
  const reportText = await readFile(downloadPath, 'utf8');
  expect(reportText).toContain(`E2E Arrears Property ${stamp}`);
  expect(reportText).toContain('30000.00');
});

test('property manager records expenses and downloads portfolio and maintenance reports', async ({
  authenticatedPage,
  request,
}) => {
  test.setTimeout(90_000);
  const ownerToken = await authenticatedPage.evaluate(
    () => localStorage.getItem('jalora_token'),
  );
  if (!ownerToken) throw new Error('Authenticated property owner token is missing.');
  const ownerHeaders = { Authorization: `Bearer ${ownerToken}` };
  const stamp = Date.now();
  const propertyTitle = `E2E Financial Property ${stamp}`;
  const listingResponse = await request.post('/api/real-estate/listings', {
    headers: ownerHeaders,
    data: {
      title: propertyTitle,
      listing_type: 'rent',
      city: 'Nairobi',
      currency: 'KES',
      price: 1000,
    },
  });
  expect(listingResponse.status()).toBe(201);
  const listingId = (await listingResponse.json()).listing.id as string;
  const leaseResponse = await request.post('/api/real-estate/leases', {
    headers: ownerHeaders,
    data: {
      property_id: listingId,
      tenant_name: 'E2E Financial Tenant',
      start_date: '2026-01-01T00:00:00Z',
      end_date: '2027-01-01T00:00:00Z',
      rent_amount: 1000,
      currency: 'KES',
    },
  });
  expect(leaseResponse.status()).toBe(201);
  const leaseId = (await leaseResponse.json()).lease.id as string;
  const scheduleResponse = await request.post('/api/real-estate/rent-schedules', {
    headers: ownerHeaders,
    data: {
      lease_id: leaseId,
      period_start: '2026-12-01T00:00:00Z',
      period_end: '2027-01-01T00:00:00Z',
      due_date: '2026-12-05T00:00:00Z',
      amount_due: 1000,
      currency: 'KES',
    },
  });
  expect(scheduleResponse.status()).toBe(201);
  const scheduleId = (await scheduleResponse.json()).schedule.id as string;
  const paymentResponse = await request.post('/api/real-estate/rent-payments', {
    headers: ownerHeaders,
    data: {
      schedule_id: scheduleId,
      amount: 400,
      currency: 'KES',
      payment_kind: 'manual_recorded',
      paid_at: new Date().toISOString(),
    },
  });
  expect(paymentResponse.status()).toBe(201);

  const maintenanceResponse = await request.post('/api/real-estate/maintenance', {
    headers: ownerHeaders,
    data: {
      property_id: listingId,
      title: 'E2E Kitchen repair',
      description: 'Replace leaking tap.',
      category: 'plumbing',
    },
  });
  expect(maintenanceResponse.status()).toBe(201);
  const maintenanceId = (await maintenanceResponse.json()).maintenance.id as string;
  const maintenanceUpdate = await request.patch(
    `/api/real-estate/maintenance/${maintenanceId}`,
    {
      headers: ownerHeaders,
      data: {
        status: 'completed',
        cost: 55.33,
        completion_note: 'Completed by owner-entered report fixture.',
      },
    },
  );
  expect(maintenanceUpdate.status()).toBe(200);

  await authenticatedPage.evaluate(() => {
    localStorage.setItem('jalora_real_estate_section', 'property-management');
  });
  await authenticatedPage.locator('.sidebar .nav-item', {
    hasText: /real estate/i,
  }).click();
  const management = authenticatedPage.locator(
    'section[aria-label="Property management"]',
  );
  await expect(management).toBeVisible();
  await management.getByLabel('Expense property').selectOption(listingId);
  await management.getByLabel('Expense category').selectOption('utility');
  await management.getByLabel('Expense amount').fill('125.55');
  await management.getByLabel('Expense reference').fill(`invoice-${stamp}`);
  const expenseResponse = authenticatedPage.waitForResponse((response) =>
    response.url().endsWith('/api/real-estate/expenses')
      && response.request().method() === 'POST',
  );
  await management.getByRole('button', { name: 'Record expense' }).click();
  expect((await expenseResponse).status()).toBe(201);
  await expect(management.getByLabel('Landlord financial summary')).toContainText(
    'KES · Income 400.00 · Expenses 125.55 · Net 274.45',
  );

  const expenseReportResponse = authenticatedPage.waitForResponse((response) =>
    response.url().includes('/api/real-estate/reports/expenses.csv'),
  );
  const expenseDownload = authenticatedPage.waitForEvent('download');
  await management.getByRole('button', { name: 'Download expense CSV' }).click();
  const [expenseReport, expenseFile] = await Promise.all([
    expenseReportResponse,
    expenseDownload,
  ]);
  expect(expenseReport.status()).toBe(200);
  const expensePath = await expenseFile.path();
  if (!expensePath) throw new Error('Expense CSV did not persist as a download.');
  const expenseText = await readFile(expensePath, 'utf8');
  expect(expenseText).toContain(`invoice-${stamp}`);
  expect(expenseText).toContain('125.55');

  const portfolioResponse = authenticatedPage.waitForResponse((response) =>
    response.url().includes('/api/real-estate/reports/portfolio.csv'),
  );
  const portfolioDownload = authenticatedPage.waitForEvent('download');
  await management.getByRole('button', { name: 'Download portfolio CSV' }).click();
  const [portfolio, portfolioFile] = await Promise.all([
    portfolioResponse,
    portfolioDownload,
  ]);
  expect(portfolio.status()).toBe(200);
  const portfolioPath = await portfolioFile.path();
  if (!portfolioPath) throw new Error('Portfolio CSV did not persist as a download.');
  const portfolioText = await readFile(portfolioPath, 'utf8');
  expect(portfolioText).toContain(propertyTitle);
  expect(portfolioText).toContain('274.45');

  const maintenanceReportResponse = authenticatedPage.waitForResponse((response) =>
    response.url().includes('/api/real-estate/reports/maintenance.csv'),
  );
  const maintenanceDownload = authenticatedPage.waitForEvent('download');
  await management.getByRole('button', { name: 'Download maintenance CSV' }).click();
  const [maintenanceReport, maintenanceFile] = await Promise.all([
    maintenanceReportResponse,
    maintenanceDownload,
  ]);
  expect(maintenanceReport.status()).toBe(200);
  expect(maintenanceReport.headers()['x-report-notice']).toContain(
    'owner-entered and not independently verified',
  );
  const maintenancePath = await maintenanceFile.path();
  if (!maintenancePath) throw new Error('Maintenance CSV did not persist as a download.');
  const maintenanceText = await readFile(maintenancePath, 'utf8');
  expect(maintenanceText).toContain('55.33');
  expect(maintenanceText).toContain('owner-entered; not independently verified');
});

test('landlord invites a tenant who links and views their own lease and rent balance', async ({
  authenticatedPage,
  browser,
  request,
}) => {
  test.setTimeout(90_000);
  const ownerToken = await authenticatedPage.evaluate(
    () => localStorage.getItem('jalora_token'),
  );
  if (!ownerToken) throw new Error('Authenticated landlord token is missing.');
  const ownerHeaders = { Authorization: `Bearer ${ownerToken}` };
  const stamp = Date.now();
  const listingResponse = await request.post('/api/real-estate/listings', {
    headers: ownerHeaders,
    data: {
      title: `E2E Tenant Portal Property ${stamp}`,
      listing_type: 'rent',
      city: 'Nairobi',
    },
  });
  expect(listingResponse.status()).toBe(201);
  const listingId = (await listingResponse.json()).listing.id as string;
  const leaseResponse = await request.post('/api/real-estate/leases', {
    headers: ownerHeaders,
    data: {
      property_id: listingId,
      tenant_name: 'E2E Portal Tenant',
      tenant_email: `portal-tenant-${stamp}@test.com`,
      start_date: '2026-11-01T00:00:00Z',
      end_date: '2027-10-31T00:00:00Z',
      rent_amount: 45000,
      currency: 'KES',
    },
  });
  expect(leaseResponse.status()).toBe(201);
  const leaseId = (await leaseResponse.json()).lease.id as string;
  const scheduleResponse = await request.post('/api/real-estate/rent-schedules', {
    headers: ownerHeaders,
    data: {
      lease_id: leaseId,
      period_start: '2026-12-01T00:00:00Z',
      period_end: '2027-01-01T00:00:00Z',
      due_date: '2026-12-05T00:00:00Z',
      amount_due: 45000,
      currency: 'KES',
      notes: 'Owner-only note must not appear in tenant portal.',
    },
  });
  expect(scheduleResponse.status()).toBe(201);
  const scheduleId = (await scheduleResponse.json()).schedule.id as string;
  const paymentResponse = await request.post('/api/real-estate/rent-payments', {
    headers: ownerHeaders,
    data: {
      schedule_id: scheduleId,
      amount: 15000,
      currency: 'KES',
      payment_kind: 'manual_recorded',
      paid_at: '2026-12-02T10:00:00Z',
    },
  });
  expect(paymentResponse.status()).toBe(201);

  await authenticatedPage.evaluate(() => {
    localStorage.setItem('jalora_real_estate_section', 'property-management');
  });
  await authenticatedPage.locator('.sidebar .nav-item', {
    hasText: /real estate/i,
  }).click();
  const management = authenticatedPage.locator(
    'section[aria-label="Property management"]',
  );
  await expect(management).toBeVisible();
  await management.getByRole('button', {
    name: 'Create tenant portal invitation',
  }).click();
  const tenantInvite = management.getByLabel(
    'Tenant invitation token for E2E Portal Tenant',
  );
  await expect(tenantInvite).toHaveValue(/.{30,}/);
  const invitationToken = await tenantInvite.inputValue();

  const tenantEmail = `e2e-tenant-${stamp}@test.com`;
  const registration = await request.post('/api/auth/register', {
    data: {
      email: tenantEmail,
      password: 'TestPass123!',
      name: 'E2E Tenant',
    },
  });
  expect(registration.status()).toBe(201);
  const tenantToken = (await registration.json()).access_token as string;
  const tenantContext = await browser.newContext();
  try {
    const tenantPage = await tenantContext.newPage();
    await tenantPage.addInitScript(
      (accessToken: string) => localStorage.setItem('jalora_token', accessToken),
      tenantToken,
    );
    await tenantPage.goto(new URL('/', authenticatedPage.url()).toString());
    await tenantPage.getByRole('button', { name: 'Real Estate', exact: true }).click();
    await expect(
      tenantPage.getByRole('navigation', { name: 'Real Estate workspace' }),
    ).toBeVisible();
    await tenantPage.getByRole('button', {
      name: 'Tenant Portal',
      exact: true,
    }).click();
    const portal = tenantPage.locator('section[aria-label="Tenant portal"]');
    await expect(portal).toBeVisible();
    await portal.getByLabel('Tenant invitation code').fill(invitationToken);
    const claimResponse = tenantPage.waitForResponse((response) =>
      response.url().includes('/api/real-estate/tenant/claim'),
    );
    await portal.getByRole('button', { name: 'Link lease' }).click();
    expect((await claimResponse).status()).toBe(200);
    const leaseCard = portal.getByRole('article').filter({
      hasText: `E2E Tenant Portal Property ${stamp}`,
    });
    await expect(leaseCard).toBeVisible();
    await expect(leaseCard).toContainText('KES 45,000');
    await expect(leaseCard).toContainText('recorded paid KES 15,000');
    await expect(leaseCard).toContainText('balance KES 30,000');
    await expect(leaseCard).not.toContainText('Owner-only note');

    await portal.getByLabel('Maintenance lease').selectOption(leaseId);
    await portal.getByLabel('Maintenance issue title').fill('E2E tenant leak report');
    await portal.getByLabel('Maintenance issue description').fill(
      'Water is leaking under the kitchen sink.',
    );
    await portal.getByLabel('Maintenance issue category').selectOption('plumbing');
    await portal.getByLabel('Maintenance evidence files').setInputFiles({
      name: 'tenant-leak-evidence.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('Tenant evidence for the leaking sink.'),
    });
    const maintenanceResponse = tenantPage.waitForResponse((response) =>
      response.url().endsWith('/api/real-estate/maintenance')
      && response.request().method() === 'POST',
    );
    await portal.getByRole('button', { name: 'Submit maintenance request' }).click();
    expect((await maintenanceResponse).status()).toBe(201);
    const maintenanceRequest = await maintenanceResponse.then((response) => response.json());
    const evidence = maintenanceRequest.maintenance.attachments[0] as {
      id: string;
      filename: string;
    };
    expect(evidence.filename).toBe('tenant-leak-evidence.txt');
    await expect(portal.getByRole('article', {
      name: 'Maintenance request E2E tenant leak report',
    })).toBeVisible();

    const evidenceDownload = tenantPage.waitForEvent('download');
    await portal.getByRole('article', {
      name: 'Maintenance request E2E tenant leak report',
    }).getByRole('button', { name: 'Download tenant-leak-evidence.txt' }).click();
    const downloadedEvidence = await evidenceDownload;
    expect(downloadedEvidence.suggestedFilename()).toBe('tenant-leak-evidence.txt');

    const ownerMaintenance = await request.get('/api/real-estate/maintenance', {
      headers: ownerHeaders,
    });
    expect(ownerMaintenance.status()).toBe(200);
    expect((await ownerMaintenance.json()).maintenance).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          id: maintenanceRequest.maintenance.id,
          submitted_by_user_id: expect.any(String),
        }),
      ]),
    );
    const ownerEvidence = await request.get(
      `/api/real-estate/maintenance/${maintenanceRequest.maintenance.id}/evidence/${evidence.id}`,
      { headers: ownerHeaders },
    );
    expect(ownerEvidence.status()).toBe(200);
    expect(await ownerEvidence.text()).toBe('Tenant evidence for the leaking sink.');
  } finally {
    await tenantContext.close();
  }
});
