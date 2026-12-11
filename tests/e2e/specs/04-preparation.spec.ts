import path from "node:path";
import { expect, test } from "@playwright/test";
import { collectErrors, signUpAndIn, uniqueEmail } from "./helpers";

const FIX = path.resolve(__dirname, "../../../fixtures/synthetic");

test("DS-260 worksheet, civil document audit, interview checklist, guidance and notifications", async ({ page }) => {
  const errors = collectErrors(page);
  await signUpAndIn(page, uniqueEmail("prep"));
  await page.goto("/app/cases/new");
  await page.getByLabel("Case name").fill("E2E preparation case");
  await page.getByRole("button", { name: "Create case" }).click();
  await expect(page.getByRole("heading", { name: "E2E preparation case" })).toBeVisible();
  // Pakistan chargeability shows the sourced, unverified policy notice
  await expect(page.getByText(/Reported pause on immigrant visa issuance/)).toBeVisible();

  await page.getByRole("link", { name: "Family" }).click();
  await page.getByLabel("Given name").fill("Muhammad");
  await page.getByLabel("Family name").fill("Example");
  await page.getByLabel("Date of birth").fill("1980-05-01");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("cell", { name: /Muhammad Example/ })).toBeVisible();

  await page.getByRole("link", { name: "DS-260" }).click();
  await page.getByRole("button", { name: "Add entry" }).first().click();
  await page.getByLabel("addresses 1 description").fill("Lahore (synthetic)");
  await page.getByLabel("addresses 1 start").fill("1996-05-01");
  await page.getByRole("button", { name: "Save worksheet" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await page.getByRole("button", { name: "I have checked this section" }).click();
  await expect(page.getByText("1 of 6 sections confirmed by you.")).toBeVisible();

  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByLabel("Document type").selectOption("passport");
  await page.getByLabel("Family member").selectOption({ label: "Muhammad Example" });
  await page.getByLabel(/^File/).setInputFiles(path.join(FIX, "passport_synthetic.pdf"));
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByText("Uploaded and stored privately.")).toBeVisible();
  await page.getByRole("button", { name: "Enter details shown on document" }).click();
  await page.getByLabel("Name exactly as printed").fill("Mohammed Example");
  await page.getByLabel("Expiry date (if any)").fill("2020-01-01");
  await page.getByRole("button", { name: "Save details" }).click();
  await expect(page.getByText(/Name spelling differs in a way common for transliteration/)).toBeVisible();
  await expect(page.getByText("Document has expired.")).toBeVisible();

  await page.getByRole("link", { name: "Interview & arrival" }).click();
  await page.getByLabel("Medical exam with an embassy-approved panel physician for Muhammad Example").click();
  await expect(page.getByText("Done (your record)").first()).toBeVisible();

  await page.getByRole("link", { name: "Guidance" }).click();
  await expect(page.getByText("Your current stage")).toBeVisible();

  await page.getByRole("link", { name: "Notifications" }).click();
  await expect(page.getByRole("heading", { name: "Notifications" })).toBeVisible();
  expect(errors).toEqual([]);
});
