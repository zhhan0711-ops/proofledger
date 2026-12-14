export const text: Record<string,string> = {
  item_not_received:"未收到货", return_request:"退货", exchange_request:"换货",
  evidence_ready:"待审核", human_review_required:"待人工确认", needs_more_evidence:"待补充证据", brief_confirmed:"已完成", reviewed:"已审核",
  eligible:"符合资格", ineligible:"不符合资格", insufficient_evidence:"证据不足", manual_review_required:"需要人工审核",
  imported:"已导入", imported_with_errors:"导入存在异常", preview_ready:"待确认导入", rejected:"已拒绝", failed:"失败",
  confirm_for_brief:"确认生成案件摘要", request_more_evidence:"要求补充证据", escalate:"升级处理",
};
export const zh = (value:string|undefined|null) => text[value || ""] || value || "无数据";
export const safety = "仅支持匿名化或合成数据。系统提供证据整理与资格判断建议，所有结果均需人工确认；不会自动退款、发货、锁库或修改库存。";
