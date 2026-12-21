import { test, expect } from "@playwright/test";
test("student learning path, persistence and responsive layout", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.getByRole("button", { name: "进入演示空间" }).click();
  await expect(
    page.getByRole("heading", { name: "每一点进步，都有迹可循。" }),
  ).toBeVisible();
  await page.screenshot({ path: "test-results/overview.png", fullPage: true });
  await page.getByRole("link", { name: "课程资料", exact: true }).click();
  await page.locator("input[type=file]").setInputFiles({
    name: "学习笔记.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("二叉树与递归"),
  });
  await expect(page.getByText("学习笔记.txt")).toBeVisible();
  await expect(
    page
      .locator(".material-row")
      .filter({ hasText: "学习笔记.txt" })
      .getByText("就绪", { exact: true }),
  ).toBeVisible({ timeout: 20000 });
  await page.reload();
  await expect(page.getByText("学习笔记.txt")).toBeVisible();
  await page
    .getByRole("link", { name: "知识图谱", exact: false })
    .first()
    .click();
  await expect(page.locator(".graph-canvas canvas").first()).toBeVisible();
  await page.getByRole("button", { name: "中序遍历", exact: false }).click();
  await expect(
    page.getByRole("heading", { name: "中序遍历", exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: "test-results/graph.png", fullPage: true });
  await page.getByRole("link", { name: "智能问答", exact: true }).click();
  await page
    .getByRole("button", { name: "为什么二叉搜索树的中序遍历有序？" })
    .click();
  await page.getByRole("button", { name: "[S1]", exact: false }).click();
  await expect(page.locator("mark")).toContainText("二叉搜索树");
  await page.getByRole("button", { name: "关闭此对话框" }).click();
  await page.getByRole("link", { name: "专项练习", exact: true }).click();
  await page.getByRole("button", { name: "生成练习", exact: true }).click();
  await expect(page.locator(".question-card")).toHaveCount(5);
  await page
    .locator(".question-card")
    .nth(0)
    .getByText("A. 递减序列", { exact: true })
    .click();
  await page
    .locator(".question-card")
    .nth(1)
    .getByText("C. 无限重复调用", { exact: true })
    .click();
  await page.getByRole("textbox", { name: "第 3 题答案" }).fill("根");
  await page.getByRole("textbox", { name: "第 4 题答案" }).fill("根左右");
  await page.getByRole("textbox", { name: "第 5 题答案" }).fill("7");
  await page.getByRole("button", { name: "提交答卷" }).click();
  await expect(page.locator(".result-banner")).toContainText("60");
  await expect(
    page.getByText("前置缺口：递归思想", { exact: false }).first(),
  ).toBeVisible();
  await page.getByRole("link", { name: "学习计划", exact: true }).click();
  await page.getByRole("button", { name: "生成学习计划" }).click();
  await expect(
    page.getByRole("heading", { name: "补齐前置：递归思想" }),
  ).toBeVisible();
  await page
    .locator(".task-card")
    .filter({ hasText: "补齐前置：递归思想" })
    .locator(".el-checkbox")
    .click();
  await page.reload();
  await expect(
    page.getByRole("checkbox", { name: "完成 补齐前置：递归思想" }),
  ).toBeChecked();
  await page.screenshot({ path: "test-results/plan.png", fullPage: true });
  await page.getByRole("link", { name: "学习报告", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "数据结构 · 学习回顾" }),
  ).toBeVisible();
  await page.screenshot({ path: "test-results/report.png", fullPage: true });
  await page.getByRole("link", { name: "学习计划", exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect
    .poll(() =>
      page
        .locator(".sidebar")
        .evaluate((el) => el.getBoundingClientRect().right),
    )
    .toBeLessThanOrEqual(0);
  await page.getByRole("button", { name: "打开导航" }).click();
  await expect(
    page.getByRole("link", { name: "学习报告", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "收起导航" }).click();
  await expect
    .poll(() =>
      page
        .locator(".sidebar")
        .evaluate((el) => el.getBoundingClientRect().right),
    )
    .toBeLessThanOrEqual(0);
  await page.screenshot({ path: "test-results/mobile.png", fullPage: true });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  expect(errors).toEqual([]);
});
test("teacher assignment persists and student cannot enter teacher route", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByText("教师空间", { exact: true }).click();
  await page.getByRole("button", { name: "进入演示空间" }).click();
  await page.getByRole("link", { name: "班级概览", exact: true }).click();
  await expect(page.locator(".heatmap tbody tr")).toHaveCount(10);
  await page.getByRole("button", { name: "下发练习", exact: true }).click();
  await page.getByRole("button", { name: "确认下发" }).click();
  await expect(
    page.getByText("二叉树遍历巩固练习", { exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByText("二叉树遍历巩固练习", { exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: "test-results/teacher.png", fullPage: true });
  await page.getByRole("button", { name: "退出登录" }).click();
  await page.getByRole("button", { name: "进入演示空间" }).click();
  await page.goto("/#/teacher");
  await expect(page).toHaveURL(/overview/);
});

test("new course is isolated and chat generation can be stopped", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "进入演示空间" }).click();
  await page.getByRole("link", { name: "智能问答", exact: true }).click();
  await page
    .getByRole("button", { name: "为什么二叉搜索树的中序遍历有序？" })
    .click();
  await page.getByRole("button", { name: "停止", exact: true }).click();
  await expect(page.getByText("已停止生成，可重新提问。")).toBeVisible();
  await page.getByRole("button", { name: "创建课程", exact: true }).click();
  await page.locator(".el-message-box input").fill("新课程测试");
  await page.getByRole("button", { name: "确定", exact: true }).click();
  await expect(page.locator(".page-kicker")).toContainText("新课程测试");
  await expect(
    page.getByText("还没有资料，试着上传第一份课件吧"),
  ).toBeVisible();
  await page
    .locator("input[type=file]")
    .setInputFiles({
      name: "不支持.exe",
      mimeType: "application/octet-stream",
      buffer: Buffer.from("test"),
    });
  await expect(page.getByText("不支持.exe：不支持的格式")).toBeVisible();
  await expect(page.locator(".material-row")).toHaveCount(0);
  await page
    .getByRole("link", { name: "知识图谱", exact: false })
    .first()
    .click();
  await expect(
    page.getByText("这里还是空的，先添加课程或资料吧。"),
  ).toBeVisible();
});
