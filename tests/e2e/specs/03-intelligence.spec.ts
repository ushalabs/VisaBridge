import { expect, test } from "@playwright/test";
import { collectErrors, signUpAndIn, uniqueEmail } from "./helpers";

test("visa bulletin, interview outlook, status sources and CSPA worksheet", async ({ page }) => {
  const errors = collectErrors(page);
  await signUpAndIn(page, uniqueEmail("intel"));
  await page.goto("/app/cases/new");
  await page.getByLabel("Case name").fill("E2E intelligence case");
  await page.getByLabel("Priority date").fill("2001-01-01");
  await page.getByLabel("Filing (receipt) date").fill("2001-01-01");
  await page.getByLabel("I-130 approval date").fill("2003-01-01");
  await page.getByRole("button", { name: "Create case" }).click();
  await expect(page.getByRole("heading", { name: "E2E intelligence case" })).toBeVisible();
  await page.getByRole("link", { name: "Family" }).click();
  await page.getByLabel("Given name").fill("Ayesha");
  await page.getByLabel("Family name").fill("Synthetic");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("cell", { name: /Ayesha Synthetic/ })).toBeVisible();
  await page.getByLabel("Relationship").selectOption("child");
  await page.getByLabel("Given name").fill("Sara");
  await page.getByLabel("Family name").fill("Synthetic");
  await page.getByLabel("Date of birth").fill("2005-06-30");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("cell", { name: /Sara Synthetic/ })).toBeVisible();

  await page.getByRole("link", { name: "Visa Bulletin" }).click();
  await expect(page.getByText("Demonstration data")).toBeVisible();
  await expect(page.getByText("Priority date is current").first()).toBeVisible();

  await page.getByRole("link", { name: "Interview outlook" }).click();
  await expect(page.getByText(/Requires input|documentarily-qualified/).first()).toBeVisible();

  await page.getByRole("link", { name: "Status", exact: true }).click();
  await expect(page.getByText("Requires approved USCIS developer access configured by the owner.")).toBeVisible();

  await page.getByRole("link", { name: "CSPA" }).click();
  await page.getByRole("button", { name: "Run worksheet" }).click();
  await expect(page.getByText("Petition pending time", { exact: true })).toBeVisible();
  await expect(page.getByText("730 days", { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});
