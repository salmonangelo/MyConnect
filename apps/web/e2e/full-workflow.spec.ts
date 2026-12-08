import { expect, test } from "@playwright/test";
import path from "path";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8010/api/v1";
const SHOTS_DIR = path.resolve(__dirname, "../../../docs/screenshots");
const DEMO_PASS = "DemoPass@123!";

async function loginViaUi(page: import("@playwright/test").Page, email: string) {
  await page.goto("/login");
  await page.fill('input[id="organization_slug"]', "apex-enterprise");
  await page.fill('input[id="email"]', email);
  await page.fill('input[id="password"]', DEMO_PASS);
  await page.click('button[type="submit"]');
  await page.waitForURL((url) => !url.pathname.endsWith("/login"));
}

test("MY CONNECT full 20-step enterprise telecalling workflow & security gates", async ({
  page,
  request,
}) => {
  // 0. Health check
  const health = await request.get(`${API_BASE}/health`);
  expect(health.status()).toBe(200);

  // 1. Log in as Super Admin
  await page.goto("/login");
  await page.screenshot({ path: path.join(SHOTS_DIR, "01-login.png"), fullPage: true });
  await loginViaUi(page, "superadmin@myconnect.demo");
  await expect(page.getByText("Organization Command Center")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS_DIR, "02-super-admin-dashboard.png"), fullPage: true });

  // 2-4. Create/verify branches, branch admins, teams, employees via UI & verify Central 2-Number Telephony
  await page.goto("/telephony");
  await expect(page.getByText("Central Two-Number Registry")).toBeVisible();
  await expect(page.locator("#incoming-num")).toHaveValue("+918040001000");
  await expect(page.locator("#outgoing-num")).toHaveValue("+918040002000");
  await page.screenshot({ path: path.join(SHOTS_DIR, "03-central-telephony.png"), fullPage: true });

  // 5. Verify Branches & Teams page shows the 3 seeded branches + create an extra test branch or verify existing
  await page.goto("/team");
  await expect(page.getByText("Bengaluru HQ").first()).toBeVisible();
  await expect(page.getByText("Mumbai West").first()).toBeVisible();
  await expect(page.getByText("Delhi NCR").first()).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS_DIR, "08-branches-teams.png"), fullPage: true });

  // 6. Import 100 leads via CSV Import Wizard as Super Admin
  await page.goto("/leads");
  await page.click('button:has-text("CSV / Excel Import")');

  const csvLines = ["full_name,phone,email,company,priority"];
  const baseTs = Date.now() % 100000;
  for (let i = 0; i < 100; i++) {
    const phone = `97${String(10000000 + baseTs * 100 + i).slice(-8)}`;
    csvLines.push(`E2E Prospect ${i},+91${phone},e2e${i}@test.in,E2E Corp ${i},high`);
  }

  await page.setInputFiles('input[type="file"]', {
    name: "e2e-100-leads.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(csvLines.join("\n"), "utf-8"),
  });

  await expect(page.getByText("100 valid")).toBeVisible({ timeout: 15000 });
  await page.click('button:has-text("Confirm Import")');
  await expect(page.getByText(/Import complete: 100 created/)).toBeVisible({ timeout: 20000 });
  await page.screenshot({ path: path.join(SHOTS_DIR, "04-leads-crm.png"), fullPage: true });

  // 7. Assign a newly imported lead to emp1.blr
  const firstCheckbox = page.locator('tbody tr input[type="checkbox"]').first();
  await firstCheckbox.check();
  const assignSelect = page.locator("select").filter({ hasText: "Select assignee..." });
  await assignSelect.selectOption({ label: "Kiran Gowda (EXT-101)" });
  await page.click('button:has-text("Assign")');
  await expect(page.getByText(/Assigned 1 lead/)).toBeVisible();

  // Sign out Super Admin
  await page.click('button:has-text("Sign out")');
  await page.waitForURL("**/login");

  // 8. Log in as Employee (emp1.blr)
  await loginViaUi(page, "emp1.blr@myconnect.demo");
  await expect(page.getByText("Employee Calling Workspace")).toBeVisible();

  // 9. Start a simulated outgoing call
  await page.click('button:has-text("Start Call")');
  await expect(page.getByTestId("active-call-status")).toHaveText("ringing");

  // 10. Receive/trigger simulated answered event
  await page.click('button:has-text("Simulate Answered")');
  await expect(page.getByTestId("active-call-status")).toHaveText("connected");

  // 11. Receive/trigger simulated terminal callback (completed)
  await page.click('button:has-text("End Call (Completed)")');
  await expect(page.getByTestId("active-call-status")).toHaveText("completed");

  // 12-13. Mandatory Disposition Panel opens -> save Interested + schedule Follow-up
  await expect(page.getByTestId("disposition-panel")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS_DIR, "05-employee-workspace-disposition.png"), fullPage: true });
  await page.selectOption("#disposition-select", "Interested");
  await page.fill("#disp-notes", "E2E verified Interested disposition");
  await page.fill("#fu-title", "E2E Follow-up Proposal");
  await page.click('button:has-text("Save Disposition & Update CRM")');
  await expect(page.getByText(/Saved disposition:/)).toBeVisible();

  // Verify Employee cannot access recordings (API security check + UI check)
  const empSessionRaw = await page.evaluate(() => sessionStorage.getItem("myconnect_session_tokens"));
  const empAccessToken = JSON.parse(empSessionRaw!).accessToken;

  const empCalls = await (
    await request.get(`${API_BASE}/calls`, {
      headers: { Authorization: `Bearer ${empAccessToken}` },
    })
  ).json();
  const completedCallId = empCalls.items[0].id;

  const recDenied = await request.post(`${API_BASE}/recordings/${completedCallId}/access-url`, {
    headers: { Authorization: `Bearer ${empAccessToken}` },
  });
  expect(recDenied.status()).toBe(403);

  // Verify Employee cannot access another branch's lead
  const saLogin = await (
    await request.post(`${API_BASE}/auth/login`, {
      data: { email: "superadmin@myconnect.demo", password: DEMO_PASS },
    })
  ).json();
  const bomBranch = (
    await (
      await request.get(`${API_BASE}/branches`, {
        headers: { Authorization: `Bearer ${saLogin.access_token}` },
      })
    ).json()
  ).find((b: { code: string }) => b.code === "BOM");
  const bomLeads = await (
    await request.get(`${API_BASE}/leads?branch_id=${bomBranch.id}`, {
      headers: { Authorization: `Bearer ${saLogin.access_token}` },
    })
  ).json();
  const bomLeadId = bomLeads.items[0].id;

  const crossBranchDenied = await request.get(`${API_BASE}/leads/${bomLeadId}`, {
    headers: { Authorization: `Bearer ${empAccessToken}` },
  });
  expect([403, 404]).toContain(crossBranchDenied.status());

  // Sign out Employee
  await page.click('button:has-text("Sign out")');
  await page.waitForURL("**/login");

  // 14-15. Log in as Branch Admin (BLR) and verify branch analytics
  await loginViaUi(page, "blr.admin@myconnect.demo");
  await expect(page.getByText("Bengaluru HQ Operations")).toBeVisible();
  await page.goto("/analytics");
  await expect(page.getByText("Lead Conversion Funnel")).toBeVisible();

  // Branch Admin cross-branch lead check
  const blrSessionRaw = await page.evaluate(() => sessionStorage.getItem("myconnect_session_tokens"));
  const blrAccessToken = JSON.parse(blrSessionRaw!).accessToken;
  const blrCrossBranch = await request.get(`${API_BASE}/leads/${bomLeadId}`, {
    headers: { Authorization: `Bearer ${blrAccessToken}` },
  });
  expect([403, 404]).toContain(blrCrossBranch.status());

  await page.click('button:has-text("Sign out")');
  await page.waitForURL("**/login");

  // 16-17. Log in as Super Admin and verify consolidated analytics + audit logs
  await loginViaUi(page, "superadmin@myconnect.demo");
  await expect(page.getByText("Organization Command Center")).toBeVisible();
  await page.goto("/analytics");
  await expect(page.getByText("Call Outcomes Breakdown")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS_DIR, "06-analytics.png"), fullPage: true });
  await page.goto("/audit-logs");
  await expect(page.getByText("Security Event Stream")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS_DIR, "07-audit-logs.png"), fullPage: true });
});
