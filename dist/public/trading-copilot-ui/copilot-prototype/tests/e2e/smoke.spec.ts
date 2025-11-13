import { test, expect } from '@playwright/test';

const USER_PROMPT = 'تست دود چت';

test.describe('Chat smoke journey', () => {
  test('user can start a new conversation and receive mock AI acknowledgement', async ({ page }) => {
  await page.goto('/');

    const newChatButton = page.getByTestId('new-chat-button');
    if (await newChatButton.count()) {
      await newChatButton.first().click();
    }

    const promptInput = page.getByPlaceholder('هرچیزی بپرسید...');
    await promptInput.fill(USER_PROMPT);
    await promptInput.press('Enter');

    await expect(
      page.getByText(`درخواست «${USER_PROMPT}» دریافت شد؛ تحلیل اولیه آماده است.`),
    ).toBeVisible();
  });
});
