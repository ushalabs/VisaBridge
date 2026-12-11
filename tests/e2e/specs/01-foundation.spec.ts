import { expect, test } from "@playwright/test";
import { collectErrors, signUpAndIn, uniqueEmail } from "./helpers";

test("sign up, verify, onboard, create case and family @mobile", async ({ page }) => {
  const errors = collectErrors(page);
  await signUpAndIn(page, uniqueEmail("owner"));
  await page.goto("/app/onboarding");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(/\/app$/);

  await page.goto("/app/cases/new");
  await page.getByLabel("Case name").fill("E2E synthetic F4 family");
  await page.getByLabel("Priority date").fill("2008-03-15");
  await page.getByLabel("USCIS receipt number").fill("IOE0912345678");
  await page.getByRole("button", { name: "Create case" }).click();
  await expect(page.getByRole("heading", { name: "E2E synthetic F4 family" })).toBeVisible();
  await expect(page.getByText("•••••••••5678")).toBeVisible();
  await expect(page.getByText("Add the principal beneficiary")).toBeVisible();

  await page.getByRole("link", { name: "Family" }).click();
  await page.getByLabel("Given name").fill("Ayesha");
  await page.getByLabel("Family name").fill("Synthetic");
  await page.getByLabel("Date of birth").fill("1980-05-01");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("cell", { name: /Ayesha Synthetic/ })).toBeVisible();

  await page.getByLabel("Relationship").selectOption("child");
  await page.getByLabel("Given name").fill("Sara");
  await page.getByLabel("Family name").fill("Synthetic");
  await page.getByLabel("Date of birth").fill("2004-06-30");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("cell", { name: /Sara Synthetic/ })).toBeVisible();

  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page.getByText("Child derivative is 18 or older: run the CSPA worksheet")).toBeVisible();
  expect(errors).toEqual([]);
});

test("unauthenticated users are redirected and keyboard navigation works", async ({ page }) => {
  await page.goto("/app");
  await expect(page).toHaveURL(/\/login/);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
});
