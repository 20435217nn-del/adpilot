import { expect, test } from "@playwright/test";

test("CPA alert to evidence, action, replay and review", async ({ page, browser }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "投放总览" })).toBeVisible();
  const lead = page.getByRole("region", { name: "最新异常" });
  await expect(lead).toContainText("成交 CPA");
  await page.getByRole("button", { name: "短视频放量｜温和洁面", exact: true }).click();
  await expect(page.getByRole("heading", { name: "素材表现" })).toBeVisible();
  await page.getByRole("button", { name: "返回计划" }).click();
  await lead.getByRole("button", { name: "查看诊断" }).click();
  const drawer = page.getByRole("dialog", { name: "AI 异常诊断" });
  await expect(drawer.getByText("素材影响排序")).toBeVisible();
  await drawer.getByRole("button", { name: "原始报表行" }).first().click();
  await expect(drawer.getByText("原始报表 · 第")).toBeVisible();
  await drawer.getByRole("button", { name: "创建任务", exact: true }).first().click();
  await drawer.getByRole("button", { name: "确认创建" }).click();
  await drawer.getByRole("button", { name: "前往策略任务" }).click();
  await page.getByRole("button", { name: "记录已执行" }).click();
  await page.getByRole("button", { name: "保存记录" }).click();
  await expect(page.getByText("待到齐 · 行动前")).toBeVisible();
  await page.getByRole("button", { name: "推进回放 3 天" }).click();
  await expect(page.getByRole("button", { name: "完成复查" })).toBeEnabled();
  await page.getByRole("button", { name: "完成复查" }).click();
  await page.getByRole("button", { name: "保存复查结果" }).click();
  await expect(page.locator(".task-card").getByText("已复查", { exact: true })).toBeVisible();
  const guest = await browser.newContext();
  const other = await guest.newPage();
  await other.goto("/strategy");
  await expect(other.getByText("当前范围没有任务。", { exact: false })).toBeVisible();
  await expect(other.getByRole("button", { name: "推进回放 3 天" })).toBeEnabled();
  await guest.close();
});

test("CSV mapping, deduplication, commit and switching to the new dataset", async ({ page }) => {
  await page.goto("/sources");
  await expect(page.getByRole("heading", { name: "数据接入" })).toBeVisible();
  const csv = "日期,账户ID,项目ID,计划ID,素材ID,费用待映射,曝光量,点击量,支付订单数\n2026-12-01,A,P,C,S,75,1200,35,3\n2026-12-01,A,P,C,S,75,1200,35,3";
  await page.getByLabel("选择 CSV 文件").setInputFiles({ name: "mapping.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
  await page.getByRole("button", { name: "开始预检" }).click();
  await expect(page.getByText("请选择「消耗（元）」对应的 CSV 列。", { exact: false })).toBeVisible();
  await page.getByLabel("消耗（元）对应列").selectOption("费用待映射");
  await page.getByRole("button", { name: "重新预检" }).click();
  await expect(page.getByText("有效 1 行 · 重复 1 行", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "确认入库" }).click();
  await page.getByRole("link", { name: "查看导入后的看板" }).click();
  await expect(page.getByRole("heading", { name: "投放总览" })).toBeVisible();
  await expect(page.locator(".kpi-card").filter({ hasText: "成交 CPA" })).toContainText("¥25.00");
});

test("creative preview, script labels, and filtered competitor briefing", async ({ page }) => {
  await page.goto("/creatives");
  await page.getByRole("button", { name: "预览 洗完脸还紧绷？", exact: true }).click();
  const asset = page.getByRole("dialog", { name: "洗完脸还紧绷？" });
  await expect(asset.locator("video")).toBeVisible();
  await asset.getByRole("button", { name: "分析脚本" }).click();
  const analyzer = page.getByRole("dialog", { name: "分析素材脚本" });
  await analyzer.getByRole("button", { name: "提取脚本标签" }).click();
  await expect(analyzer.getByRole("region", { name: "脚本分析结果" })).toContainText("问题式钩子");
  await analyzer.getByRole("button", { name: "关闭", exact: true }).last().click();
  await asset.getByRole("button", { name: "关闭", exact: true }).click();
  await page.getByRole("button", { name: "竞品素材", exact: true }).click();
  await page.getByLabel("品牌", { exact: true }).selectOption("泊雾");
  await page.getByRole("button", { name: "生成竞品简报" }).click();
  await expect(page.getByRole("region", { name: "竞品简报" })).toContainText("筛选命中 2 条样例");
});

test("report download and alert rules", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "日报", exact: true }).click();
  await expect(page.getByRole("heading", { name: "投放日报" })).toBeVisible();
  const downloading = page.waitForEvent("download");
  await page.getByRole("link", { name: "导出日报" }).click();
  expect((await downloading).suggestedFilename()).toContain("adpilot-daily");
  await page.getByRole("link", { name: "异常中心", exact: true }).click();
  await page.getByRole("button", { name: "预警规则" }).click();
  const modal = page.getByRole("dialog", { name: "预警规则" });
  await modal.getByLabel("相对阈值（%）").fill("900");
  await modal.getByRole("button", { name: "保存规则" }).click();
  await expect(page.getByRole("row").filter({ hasText: "成交 CPA升高" })).toHaveCount(0);
  await expect(page.getByRole("row").filter({ hasText: "消耗升高" })).toHaveCount(1);
});
