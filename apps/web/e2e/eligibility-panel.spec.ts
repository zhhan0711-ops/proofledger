/* Run with: E2E_API_URL=http://localhost:8000 npx playwright test e2e */
import { expect, test } from "@playwright/test";

const api = process.env.E2E_API_URL || "http://localhost:8000";
async function createCase(request: any, withConditionEvidence: boolean) {
  const id = `RET-E2E-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
  const created = await request.post(`${api}/api/cases`, { data: { case_reference:id, dispute_type:"return_request", customer_claim:"已脱敏示例退货申请", order_reference:`PL-${id}`, amount:10, currency:"CNY", fulfillment_status:"fulfilled", evidence:[{type:withConditionEvidence ? "item_condition" : "order_record",source:withConditionEvidence ? "商品验货记录" : "订单系统导入",title:withConditionEvidence ? "商品状态照片" : "订单与履约记录",captured_at:new Date().toISOString(),reliability:"high",content:{},notes:"已脱敏示例材料"}] } });
  expect(created.ok()).toBeTruthy();
  const item = await request.post(`${api}/api/cases/${id}/order-items`, { data: {sku:`SKU-${id}`,product_name:"E2E Return Item",quantity:1,unit_price:10,purchased_at:new Date().toISOString(),final_sale:false,returnable:true} });
  expect(item.ok()).toBeTruthy();
  return id;
}

test("a Case without Order Items cannot submit", async ({ page }) => {
  await page.goto("/cases/SBX-NRD-001");
  await expect(page.getByText("此案件没有可选的 Order Items")).toBeVisible();
  await expect(page.getByRole("button", { name:"Create request and run eligibility decision" })).toBeDisabled();
});

test("no condition evidence produces insufficient_evidence", async ({ page, request }) => {
  const caseId = await createCase(request, false);
  await page.goto(`/cases/${caseId}`);
  await page.getByLabel("Order Item").selectOption({ index:1 });
  await expect(page.getByRole("textbox", { name:"SKU" })).toHaveAttribute("readonly", "");
  await expect(page.getByRole("textbox", { name:"Product Name" })).toHaveAttribute("readonly", "");
  await page.getByRole("button", { name:"Create request and run eligibility decision" }).click();
  await expect(page.getByText("insufficient_evidence")).toBeVisible();
});

test("a selected item with condition evidence can generate eligibility", async ({ page, request }) => {
  const caseId = await createCase(request, true);
  await page.goto(`/cases/${caseId}`);
  await page.getByLabel("Order Item").selectOption({ index:1 });
  const evidence = page.getByLabel("商品状态证据");
  await expect(evidence).toContainText("Condition inspection photo");
  await expect(evidence).not.toContainText("Order paid and fulfilled");
  await evidence.selectOption({ index:1 });
  await page.getByRole("button", { name:"Create request and run eligibility decision" }).click();
  await expect(page.getByText("eligible")).toBeVisible();
});
