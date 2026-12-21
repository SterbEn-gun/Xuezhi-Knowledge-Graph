import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("教师创建班级，学生加入后共享图谱只读", async ({ page, browser }) => {
  const account = process.env.XUEZHI_TEST_TEACHER;
  const password = process.env.XUEZHI_TEST_PASSWORD;
  test.skip(!account || !password, "需要独立测试库中的教师账号");
  const id = randomUUID().slice(0, 6);
  const course = "网络原理" + id;
  await page.goto("/");
  await page.getByPlaceholder("name@example.com").fill(account!);
  await page.getByPlaceholder("至少 10 位").fill(password!);
  await page.getByRole("button", { name:/^登\s*录$/ }).click();
  await page.getByRole("button", {name:"新建课程"}).click();
  const prompt=page.locator(".el-message-box:visible");
  await prompt.getByRole("textbox").fill(course);
  await prompt.getByRole("button", {name:/^确\s*定$/}).click();
  await expect(page.locator(".page-kicker")).toContainText(course);
  await page.getByRole("link", {name:/知识图谱/}).first().click();
  for (const text of ["数据包","路由"]) {
    await page.getByRole("button",{name:"新建知识点"}).first().click();
    await page.getByPlaceholder("输入知识点名称").fill(text);
    await page.locator(".el-dialog:visible").getByRole("button",{name:/^保\s*存$/}).click();
    await expect(page.locator(".node-panel h2")).toHaveText(text);
  }
  await page.getByRole("button",{name:"添加关系"}).click();
  const rel=page.locator(".el-dialog:visible");
  await rel.locator(".el-select").last().click();
  await page.locator(".el-select-dropdown__item:visible").filter({hasText:"数据包"}).first().click();
  await rel.getByRole("button",{name:/^保\s*存$/}).click();
  await expect(page.getByText("关系已添加")).toBeVisible();
  await page.getByRole("link",{name:"班级概览"}).click();
  await page.getByRole("button",{name:"创建班级"}).click();
  await page.locator(".el-dialog:visible input").fill("小组 A");
  await page.getByRole("button",{name:"确认创建"}).click();
  await expect(page.locator(".invite-code")).toBeVisible();
  const code=await page.locator(".invite-code").innerText();
  const student=await browser.newPage();
  try{
    await student.goto(page.url().split("#")[0]!);
    await student.getByRole("button",{name:"还没有账号？注册"}).click();
    await student.getByPlaceholder("name@example.com").fill("class-"+id+"@example.com");
    await student.getByLabel("昵称").fill("同学");
    await student.getByPlaceholder("至少 10 位").fill(randomUUID());
    await student.getByRole("button",{name:"注册并登录"}).click();
    await student.getByRole("button",{name:"加入班级",exact:true}).click();
    const join=student.locator(".el-message-box:visible");
    await join.getByRole("textbox").fill(code);
    await join.getByRole("button",{name:/^确\s*定$/}).click();
    await expect(student.locator(".page-kicker")).toContainText(course);
    await student.getByRole("navigation").getByRole("link",{name:/知识图谱/}).click();
    await expect(student.locator(".node-list")).toContainText("数据包");
    await expect(student.getByRole("button",{name:"新建知识点"})).toHaveCount(0);
    await page.getByRole("button",{name:/^刷\s*新$/}).click();
    await expect(page.locator(".room-details")).toContainText("1 位学生");
  }finally{await student.close()}
});
