import { APIRequestContext, expect, Page } from "@playwright/test";

export const PASSWORD = "synthetic e2e passphrase 2026";

export function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1e6)}@e2e.example.com`;
}

export async function tokenFromMailbox(request: APIRequestContext, email: string, template: string): Promise<string> {
  for (let i = 0; i < 20; i++) {
    const r = await request.get(`/api/dev/mailbox?to=${encodeURIComponent(email)}`);
    const msgs = (await r.json()) as { template: string; body: string }[];
    const m = msgs.find((x) => x.template === template);
    if (m) return /token=([\w-]+)/.exec(m.body)![1];
    await new Promise((res) => setTimeout(res, 500));
  }
  throw new Error(`no ${template} mail for ${email}`);
}

export async function signUpAndIn(page: Page, email: string, name = "E2E Synthetic User") {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByLabel(/I accept the terms/).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  const token = await tokenFromMailbox(page.request, email, "verify_email");
  await page.goto(`/verify-email?token=${token}`);
  await expect(page.getByRole("heading", { name: "Email verified" })).toBeVisible();
  await signIn(page, email);
}

export async function signIn(page: Page, email: string, password = PASSWORD) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page).toHaveURL(/\/app/);
}

export async function signOut(page: Page) {
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login/);
}

export function collectErrors(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/status of 40[134]/.test(m.text())) errors.push(m.text()); });
  return errors;
}
