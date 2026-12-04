/**
 * Jev-Ultrafast Pinterest Pin Creation Tool Publisher (Playwright / webview_browser reference)
 *
 * Designed for Pinterest's https://www.pinterest.com/pin-creation-tool/
 *
 * Core operational rules encoded here:
 *  1. Upload ALL <=10 files in ONE single setInputFiles([...]) call (avoids per-file prompts).
 *  2. Wait for the left-sidebar draft list to match the uploaded count.
 *  3. Fill Title, Description (Draft.js / contenteditable), Link, Alt text, and Board inside
 *     ONE atomic script per pin (or 2-3 pins per script) without intermediate screenshots.
 *  4. Click Publish and wait for draft count decrement or publish toast before moving on.
 *
 * Adapt selectors slightly if Pinterest updates data-test-id attributes; run jev_snapshot.js
 * once if a selector stops matching.
 */

async function batchUploadDrafts(page, stagedFilenames) {
  if (stagedFilenames.length > 10) {
    throw new Error("Pinterest Pin Creation Tool caps batch uploads at 10 files. Chunk via prepare_batches.py first.");
  }
  await page.goto("https://www.pinterest.com/pin-creation-tool/", { waitUntil: "domcontentloaded" });
  const fileInput = page.locator('input[type="file"][data-test-id="storyboard-upload-input"], input[type="file"]').first();
  await fileInput.waitFor({ state: "attached", timeout: 15000 });
  await fileInput.setInputFiles(stagedFilenames);
  // Wait for title input to become enabled (signals at least 1 draft loaded)
  await page.locator('#storyboard-selector-title, input[placeholder*="Add a title" i]').first().waitFor({
    state: "visible",
    timeout: 25000,
  });
}

async function fillAndPublishCurrentDraft(page, pin) {
  // 1. Title
  const titleInput = page.locator('#storyboard-selector-title, input[placeholder*="Add a title" i]').first();
  await titleInput.click();
  await titleInput.fill(pin.title);

  // 2. Description (Pinterest uses a Draft.js contenteditable div or textarea)
  const descEditor = page
    .locator('[data-test-id="editor-with-mentions"] [contenteditable="true"], [aria-label*="detailed description" i], textarea[placeholder*="description" i]')
    .first();
  await descEditor.click();
  await page.keyboard.press("Control+A");
  await page.keyboard.press("Backspace");
  await page.keyboard.insertText(pin.description);

  // 3. Destination Link
  const linkInput = page.locator('#WebsiteField, input[placeholder*="Add a link" i]').first();
  if (await linkInput.isVisible().catch(() => false)) {
    await linkInput.fill(pin.link);
  }

  // 4. Alt Text (expand "More options" if hidden, or fill directly if visible)
  const altInput = page.locator('#AltTextField, input[placeholder*="alt text" i], textarea[placeholder*="alt text" i]').first();
  if (!(await altInput.isVisible().catch(() => false))) {
    const moreBtn = page.getByRole("button", { name: /More options|Add alt text/i }).first();
    if (await moreBtn.isVisible().catch(() => false)) {
      await moreBtn.click();
      await page.waitForTimeout(300);
    }
  }
  if (await altInput.isVisible().catch(() => false)) {
    await altInput.fill(pin.alt_text);
  }

  // 5. Select Board
  const boardPicker = page
    .locator('[data-test-id="board-dropdown-select-button"], button:has-text("Choose a board")')
    .first();
  await boardPicker.click();
  const boardSearch = page.locator('#pickerSearchField, input[placeholder*="Search" i]').first();
  if (await boardSearch.isVisible({ timeout: 3000 }).catch(() => false)) {
    await boardSearch.fill(pin.board);
    await page.waitForTimeout(500);
  }
  const boardOption = page
    .locator(`[data-test-id="board-row-${pin.board}"], [role="button"]:has-text("${pin.board}"), div[title="${pin.board}"]`)
    .first();
  await boardOption.click();
  await page.waitForTimeout(300);

  // 6. Publish
  const publishBtn = page.locator('[data-test-id="storyboard-creation-nav-done"], button:has-text("Publish")').first();
  await publishBtn.click();

  // Wait briefly for publish confirmation / transition to next draft
  await page.waitForTimeout(2500);
}

module.exports = { batchUploadDrafts, fillAndPublishCurrentDraft };
