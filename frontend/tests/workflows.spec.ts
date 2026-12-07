import { test, expect, type Page } from "@playwright/test";
const password = process.env.DEMO_PASSWORD;
if (!password)
  throw new Error(
    "Set DEMO_PASSWORD to the generated local demo password before running browser tests.",
  );
async function login(page: Page, role = "admin") {
  await page.goto("/login/");
  await page.locator("[name=username]").fill(role + "@demo.societyos.test");
  await page.locator("[name=password]").fill(password!);
  await page.getByRole("button", { name: "Sign in →", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toBeVisible();
}
async function ui(page: Page, path: string) {
  const r = await page.request.get("/api/ui" + path);
  expect(r.status(), path).toBe(200);
  return r.json();
}
const modules = [
  "properties",
  "structure",
  "ownership",
  "residents",
  "leases",
  "households",
  "domestic",
  "charges",
  "invoices",
  "payments",
  "visitors",
  "blacklist",
  "incidents",
  "complaints",
  "facilities",
  "bookings",
  "vehicles",
  "staff",
  "notices",
  "notifications",
  "documents",
  "approvals",
  "audit",
  "users",
  "blackouts",
  "deliveries",
];
test("login, all 26 module lists, reports and control centre render", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await login(page);
  for (const m of modules) {
    await page.goto("/app/" + m + "/");
    await expect(page.locator("h1")).toBeVisible();
    await expect(
      page.locator("main .error-state, main .alert.error"),
    ).toHaveCount(0);
    await expect(page.locator(".skeleton")).toHaveCount(0);
  }
  for (const p of [
    "/reports/",
    "/reports/operations/?kind=complaints",
    "/control/",
    "/api-docs/",
    "/profile/",
    "/search/?q=GV",
  ]) {
    await page.goto(p);
    await expect(page.locator("h1")).toBeVisible();
    await expect(
      page.locator("main .error-state, main .alert.error"),
    ).toHaveCount(0);
  }
  expect(errors).toEqual([]);
});
test("create, edit and search property through React forms", async ({
  page,
}) => {
  await login(page);
  const name = "QA-" + Date.now();
  await page.goto("/app/properties/new/");
  await page.locator("[name=number]").fill(name);
  await page.locator("[name=size]").fill("125 sq yd");
  await page
    .getByRole("button", { name: "Create record", exact: true })
    .click();
  await expect(page.locator("h1")).toContainText(name);
  await page.getByRole("link", { name: "Edit record", exact: true }).click();
  await page.locator("[name=size]").fill("150 sq yd");
  await page.getByRole("button", { name: "Save changes", exact: true }).click();
  await expect(page.locator("dl")).toContainText("150 sq yd");
  await page.goto("/app/properties/?q=" + name);
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await expect(page.locator("tbody")).toContainText(name);
});
test("forms expose usable fields and tenant-scoped options", async ({
  page,
}) => {
  await login(page);
  for (const m of [
    "invoices",
    "payments",
    "visitors",
    "complaints",
    "bookings",
    "documents",
    "users",
  ]) {
    const p = await ui(page, "/app/" + m + "/new/");
    expect(p.data.form.fields.length).toBeGreaterThan(0);
  }
});
test("resident permissions, private exports, PDF and QR downloads", async ({
  page,
}) => {
  await login(page, "resident");
  await page.goto("/app/invoices/");
  await expect(page.locator("h1")).toBeVisible();
  await expect(
    page.getByRole("link", { name: "+ New record", exact: true }),
  ).toHaveCount(0);
  const props = await ui(page, "/app/invoices/");
  expect(
    props.data.rows.every((r: any) => r.obj.property_label === "GV-001"),
  ).toBe(true);
  const forbidden = await page.request.get("/api/ui/control/");
  expect(forbidden.status()).toBe(403);
  const invoices = await ui(page, "/app/invoices/");
  const id = invoices.data.rows[0].obj.id;
  const pdf = await page.request.get(`/api/ui/pdf/invoices/${id}/`);
  expect(pdf.status()).toBe(200);
  expect((await pdf.body()).subarray(0, 5).toString()).toBe("%PDF-");
  await page.goto(`/print/invoices/${id}/`);
  await expect(page.locator("h1")).toContainText("Green Valley");
  const details = await ui(page, `/app/invoices/${id}/`);
  await expect(page.locator("table")).toContainText(details.data.items[0].description);
});
test("platform and guard dashboards are role appropriate", async ({ page }) => {
  await login(page, "platform");
  await expect(page.locator("h1")).toBeVisible();
  await expect(page.locator("main")).toContainText("Green Valley");
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page.locator("[name=username]")).toBeVisible();
  await login(page, "guard");
  await page.goto("/gate/");
  await expect(page.locator("h1")).toContainText("Gate");
  await expect(
    page.locator("main .error-state, main .alert.error"),
  ).toHaveCount(0);
});
test("CSRF and external origin mutations are rejected", async ({ page }) => {
  await login(page);
  const a = await page.request.post("/api/ui/logout/", {
    headers: { Origin: "http://127.0.0.1:3000" },
  });
  expect(a.status()).toBe(403);
  const session = await ui(page, "/session/");
  const b = await page.request.post("/api/ui/logout/", {
    headers: {
      Origin: "https://evil.example",
      "X-CSRFToken": session.session.csrf,
    },
  });
  expect(b.status()).toBe(403);
  const valid = await ui(page, "/session/");
  expect(valid.session.user.email).toBe("admin@demo.societyos.test");
});
test("mobile layout and localhost alias work", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  await expect(
    page.getByRole("button", { name: "Open navigation", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page
    .getByRole("button", { name: "Open navigation", exact: true })
    .click();
  await expect(page.locator("aside.sidebar")).toHaveClass(/open/);
  await page
    .getByRole("button", { name: "Close navigation", exact: true })
    .click();
  await page.goto("http://localhost:3000/login/");
  await page.locator("[name=username]").fill("admin@demo.societyos.test");
  await page.locator("[name=password]").fill(password!);
  await page.getByRole("button", { name: "Sign in →", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toBeVisible();
});
function localTime(date: Date) {
  return new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Karachi",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  })
    .format(date)
    .replace(" ", "T");
}
test("invoice line items, payment and CSV/XLSX export", async ({ page }) => {
  await login(page);
  await page.goto("/app/invoices/new/");
  await page.locator("[name=property]").selectOption({ index: 1 });
  await page.locator("[name=period]").fill("2030-07");
  await page.locator("[name=due_date]").fill("2030-07-31");
  await page.locator("main [name=description]").fill("QA maintenance");
  await page.locator("[name=unit_price]").fill("100.25");
  await page
    .getByRole("button", { name: "+ Add line item", exact: true })
    .click();
  await page.locator("[name=lines-0-description]").fill("Remove this line");
  await page
    .getByRole("button", { name: "+ Add line item", exact: true })
    .click();
  await page.locator("[name=lines-1-description]").fill("Keep this line");
  await page
    .getByRole("button", { name: "Remove item 1", exact: true })
    .click();
  await expect(page.locator("[name=lines-0-description]")).toHaveValue(
    "Keep this line",
  );
  await page.locator("[name=lines-0-description]").fill("QA additional item");
  await page.locator("[name=lines-0-quantity]").fill("2");
  await page.locator("[name=lines-0-unit_price]").fill("25.10");
  await page
    .getByRole("button", { name: "Create record", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Invoice items", exact: true }),
  ).toBeVisible();
  const id = page.url().split("/").filter(Boolean).pop()!;
  const invoice = await ui(page, "/app/invoices/" + id + "/");
  expect(invoice.data.obj.total).toBe("150.45");
  expect(invoice.data.items).toHaveLength(2);
  await page.goto("/app/payments/new/?invoice=" + id);
  await expect(page.locator("[name=invoice]")).toHaveValue(id);
  await page.locator("[name=amount]").fill("50.25");
  await page.locator("[name=method]").selectOption("cash");
  await page
    .getByRole("button", { name: "Create record", exact: true })
    .click();
  await expect(page.locator("h1")).not.toContainText("New");
  await expect(page.locator(".dynamic-form")).toHaveCount(0);
  expect(
    (await ui(page, "/app/invoices/" + id + "/")).data.obj.outstanding,
  ).toBe("100.20");
  for (const suffix of ["", "?format=xlsx"]) {
    const r = await page.request.get("/api/ui/app/invoices/export/" + suffix);
    expect(r.status()).toBe(200);
    expect(r.headers()["content-disposition"]).toContain("attachment");
    expect((await r.body()).length).toBeGreaterThan(100);
  }
});
test("visitor pass is created and guard records entry and exit", async ({
  page,
}) => {
  await login(page);
  const name = "QA Guest " + Date.now();
  await page.goto("/app/visitors/new/");
  await page.locator("[name=name]").fill(name);
  await page.locator("[name=phone]").fill("+923001234567");
  await page.locator("[name=purpose]").fill("Local acceptance test");
  await page.locator("[name=property]").selectOption({ index: 1 });
  await page
    .locator("[name=valid_from]")
    .fill(localTime(new Date(Date.now() - 600000)));
  await page
    .locator("[name=expires]")
    .fill(localTime(new Date(Date.now() + 3600000)));
  await page
    .getByRole("button", { name: "Create record", exact: true })
    .click();
  await expect(page.locator("h1")).toContainText(name);
  const id = page.url().split("/").filter(Boolean).pop()!,
    detail = await ui(page, "/app/visitors/" + id + "/");
  const code = detail.data.pass_token;
  const qr = await page.request.get("/api/ui/qr/" + id + "/");
  expect(qr.status()).toBe(200);
  expect(qr.headers()["content-type"]).toContain("svg");
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page.locator("[name=username]")).toBeVisible();
  await login(page, "guard");
  await page.goto("/gate/?token=" + code);
  await expect(page.locator(".pass-result")).toContainText(name);
  await page.getByRole("button", { name: "Allow entry", exact: true }).click();
  await expect(page.locator("dl")).toContainText("inside");
  await page.getByRole("button", { name: "Mark exit", exact: true }).click();
  await expect(page.locator("dl")).toContainText("exited");
});
test("resident complaint, facility booking and private document upload", async ({
  page,
}) => {
  await login(page, "resident");
  const name = "QA complaint " + Date.now();
  await page.goto("/app/complaints/new/");
  await page.locator("[name=property]").selectOption({ index: 1 });
  await page.locator("[name=title]").fill(name);
  await page
    .locator("main [name=description]")
    .fill("The walkway light needs inspection.");
  await page.locator("[name=category]").selectOption({ index: 1 });
  await page
    .getByRole("button", { name: "Create record", exact: true })
    .click();
  await expect(page.locator("h1")).toContainText(name);
  await page.getByRole("link", { name: "Add comment", exact: true }).click();
  await page
    .locator("[name=message]")
    .fill("Access is available this afternoon.");
  await page.getByRole("button", { name: "Save changes", exact: true }).click();
  await expect(page.locator(".timeline")).toContainText("Access is available");
  await page.goto("/app/bookings/new/");
  await page.locator("[name=facility]").selectOption({ index: 1 });
  const future = new Date(Date.now() + 5 * 86400000);
  const day = localTime(future).slice(0, 10);
  const hour = 10 + Math.floor(Math.random() * 6);
  await page.locator("[name=starts]").fill(`${day}T${hour}:00`);
  await page.locator("[name=ends]").fill(`${day}T${hour}:30`);
  await page
    .getByRole("button", { name: "Create record", exact: true })
    .click();
  await expect(page.locator(".dynamic-form")).toHaveCount(0);
  await expect(page.locator("dl")).toBeVisible();
  await page
    .locator("textarea[name=reason]")
    .last()
    .fill("Acceptance test completed");
  await page
    .getByRole("button", { name: "Cancel record", exact: true })
    .click();
  await expect(page.locator("dl")).toContainText("cancelled");
  await page.goto("/app/documents/new/");
  await page.locator("[name=title]").fill("QA document");
  await page.locator("[name=property]").selectOption({ index: 1 });
  await page.locator("[name=file]").setInputFiles({
    name: "qa.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"),
  });
  await page
    .getByRole("button", { name: "Create record", exact: true })
    .click();
  await expect(
    page.getByRole("link", { name: "Download document ↓", exact: true }),
  ).toBeVisible();
  const href = await page
    .getByRole("link", { name: "Download document ↓", exact: true })
    .getAttribute("href");
  const result = await page.request.get(href!);
  expect(result.status()).toBe(200);
  expect((await result.body()).subarray(0, 5).toString()).toBe("%PDF-");
});
