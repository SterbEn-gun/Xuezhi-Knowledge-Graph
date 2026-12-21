import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

test("本机课程从上传笔记、保存知识点到复习与原文反馈", async ({ page }) => {
  test.setTimeout(90_000);
  const id = randomUUID();
  const nickname = "学习者" + id.slice(0, 6);
  const course = "数据结构实践";
  const point = "二叉搜索树的中序遍历";
  const note = "二叉搜索树的中序遍历依次访问左子树、根节点和右子树，得到有序序列。";
  const nav = page.getByRole("navigation");
  const prompt = page.locator(".el-message-box:visible");
  const confirm = prompt.getByRole("button", { name: /^确\s*定$/ });
  const drawer = page.locator(".el-drawer:visible");

  await test.step("用独立账号注册并创建课程", async () => {
    await page.goto("/");
    await page.getByRole("button", { name: "还没有账号？注册" }).click();
    await page.getByPlaceholder("name@example.com").fill(`e2e-${id}@example.com`);
    await page.getByLabel("昵称").fill(nickname);
    await page.getByPlaceholder("至少 10 位").fill(randomUUID());
    await page.getByRole("button", { name: "注册并登录" }).click();
    await expect(page.locator(".profile strong")).toHaveText(nickname);
    await page.getByRole("button", { name: "新建课程", exact: true }).click();
    await prompt.getByRole("textbox").fill(course);
    await confirm.click();
    await expect(page.locator(".page-kicker")).toContainText(course);
  });

  await test.step("从解析后的文本保存带原文出处的知识点", async () => {
    const filename = "搜索树笔记.txt";
    await page.getByLabel("上传资料").setInputFiles({
      name: filename,
      mimeType: "text/plain",
      buffer: Buffer.from(note, "utf8"),
    });
    const row = page.locator(".material-row").filter({ hasText: filename });
    await expect(row.locator(".status")).toHaveText("就绪", { timeout: 25_000 });
    await row.getByRole("button", { name: "查看片段" }).click();
    await expect(drawer.locator("mark")).toContainText(note);
    await drawer.getByRole("button", { name: "保存为知识点" }).click();
    await prompt.getByPlaceholder("输入知识点名称").fill(point);
    await confirm.click();
    await expect(page.getByText("已保存，可在知识图谱中编辑和添加关系")).toBeVisible();
    await drawer.locator(".el-drawer__close-btn").click();
    await expect(drawer).toHaveCount(0);
  });

  await test.step("核实图谱中的知识点和关联来源", async () => {
    await nav.getByRole("link", { name: /知识图谱/ }).click();
    await expect(page.locator(".graph-canvas canvas").first()).toBeVisible();
    await page.getByRole("button", { name: new RegExp(point) }).click();
    await expect(page.getByRole("heading", { name: point, exact: true })).toBeVisible();
    const citation = page.locator(".node-panel details.citation");
    await citation.locator("summary").click();
    await expect(citation.locator("p")).toHaveText(note);
  });

  await test.step("完成一条学习任务并刷新确认保存", async () => {
    await nav.getByRole("link", { name: "学习计划" }).click();
    await page.getByRole("button", { name: "生成学习计划", exact: true }).click();
    const card = page.locator(".task-card").filter({ hasText: point }).first();
    const checkbox = card.getByRole("checkbox");
    await expect(checkbox).not.toBeChecked();
    await card.locator(".el-checkbox").click();
    // 组件仅在 PATCH 成功后才给任务卡添加 done，避免刷新打断提交。
    await expect(card).toHaveClass(/\bdone\b/);
    await page.reload();
    await expect(checkbox).toBeChecked();
    await expect(page.locator(".page-kicker")).toContainText(course);
  });

  await test.step("通过资料问答找到同一段原文并提交反馈", async () => {
    await nav.getByRole("link", { name: "资料问答" }).click();
    await page.locator(".chat-compose textarea").fill(point);
    await page.getByRole("button", { name: /^发\s*送$/ }).click();
    const reply = page.locator(".message.assistant");
    await expect(reply.locator(".answer-text")).toContainText("[S1]");
    await expect(reply.locator(".answer-text")).toContainText(note);
    await reply.getByRole("button", { name: /\[S1\]/ }).click();
    await expect(drawer.locator("mark")).toContainText(note);
    await drawer.locator(".el-drawer__close-btn").click();
    await expect(drawer).toHaveCount(0);
    const [feedback] = await Promise.all([
      page.waitForResponse((r) =>
        r.request().method() === "POST" && r.url().endsWith("/qa/feedback"),
      ),
      page.getByRole("button", { name: "有帮助", exact: true }).click(),
    ]);
    expect(feedback.ok()).toBe(true);
    expect(feedback.request().postDataJSON()).toMatchObject({
      helpful: true,
      answer_id: expect.any(String),
    });
  });
});
