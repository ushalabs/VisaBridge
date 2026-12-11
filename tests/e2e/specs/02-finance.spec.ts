import path from "node:path";
import { expect, test } from "@playwright/test";
import { collectErrors, signUpAndIn, uniqueEmail } from "./helpers";

const FIX = path.resolve(__dirname, "../../../fixtures/synthetic");

test("financial scenarios, tax extraction with correction, and report export", async ({ page }) => {
  const errors = collectErrors(page);
  await signUpAndIn(page, uniqueEmail("fin"));
  await page.goto("/app/cases/new");
  await page.getByLabel("Case name").fill("E2E finance case");
  await page.getByLabel("Priority date").fill("2008-03-15");
  await page.getByRole("button", { name: "Create case" }).click();
  await expect(page.getByRole("heading", { name: "E2E finance case" })).toBeVisible();
  await page.getByRole("link", { name: "Family" }).click();
  await page.getByLabel("Given name").fill("Ayesha");
  await page.getByLabel("Family name").fill("Synthetic");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("cell", { name: /Ayesha Synthetic/ })).toBeVisible();
  await page.getByLabel("Given name").fill("Omar");
  await page.getByLabel("Family name").fill("Synthetic");
  await page.getByLabel("Date of birth").fill("2012-01-01");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("cell", { name: /Omar Synthetic/ })).toBeVisible();

  await page.getByRole("link", { name: "Finance" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Petitioner household");
  await page.getByRole("button", { name: "Add household" }).click();
  await page.getByRole("link", { name: "Petitioner household" }).click();

  await page.getByLabel("Current annual income (USD)").fill("30000");
  await page.getByLabel("Expected to continue?").selectOption("yes");
  await page.getByLabel("Lives (is domiciled) in the US?").selectOption("yes");
  await page.getByLabel("Sponsor is 18 or older?").selectOption("yes");
  await page.getByLabel("Sponsor is a US citizen?").selectOption("yes");
  await page.getByRole("button", { name: "Save facts" }).click();
  await expect(page.getByText(/Saved\. Previous results were superseded/)).toBeVisible();

  await page.getByLabel("Description").fill("Synthetic savings");
  await page.getByLabel("Value").fill("25000");
  await page.getByLabel("Valuation date").fill("2026-11-01");
  await page.getByLabel("Convertible to cash within one year?").selectOption("yes");
  await page.getByRole("button", { name: "Add asset" }).click();
  await expect(page.getByRole("cell", { name: "Synthetic savings" })).toBeVisible();

  await page.getByRole("button", { name: "Run calculation" }).click();
  const table = page.getByRole("table", { name: "Scenario comparison" });
  await expect(table).toContainText("$34,150.00");
  await expect(table).toContainText("$20,750.00");
  await expect(page.getByText("Assets cover the shortfall").first()).toBeVisible();
  await expect(page.getByText(/us\.i864p v2026-03-01/)).toBeVisible();

  // Upload synthetic IRS transcript, review extracted value, correct it.
  await page.getByLabel("Document type").selectOption("tax_transcript");
  await page.getByLabel(/^File/).setInputFiles(path.join(FIX, "irs_transcript_2025_joint_85000.pdf"));
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByText(/Uploaded\. Text extraction runs/)).toBeVisible();
  await expect(async () => {
    await page.reload();
    await expect(page.getByRole("button", { name: "Review values" })).toBeVisible({ timeout: 2000 });
  }).toPass({ timeout: 30_000 });
  await page.getByRole("button", { name: "Review values" }).click();
  const form = page.getByRole("form", { name: "Review extracted values" });
  await expect(form.getByLabel("Total income")).toHaveValue("85000.00");
  await form.getByLabel("Total income").fill("84500.00");
  await form.getByRole("button", { name: "Confirm values" }).click();
  await expect(page.getByText(/Confirmed\. Tax record updated/)).toBeVisible();
  await expect(page.getByRole("cell", { name: "$84,500.00" })).toBeVisible();
  await expect(page.getByText(/last result was superseded/)).toBeVisible();

  // Report export is a source-linked document
  const resp = await page.request.get(page.url().replace(/\/app\/cases\/([^/]+)\/finance.*/, "/api/cases/$1/finance/report"));
  expect(resp.status()).toBe(200);
  const body = await resp.text();
  expect(body).toContain("Not a government document");
  expect(errors).toEqual([]);
});
