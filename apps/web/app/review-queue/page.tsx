"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

const api = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const labels: any = { quick_review:"可快速审核", needs_evidence:"待补充材料", manual_review:"异常待复核", data_resolution:"数据待处理", high:"高", medium:"中", low:"低" };
const reasonLabels: any = { manual_review:"发现材料冲突，建议人工复核", needs_evidence:"缺少关键审核材料", quick_review:"材料与规则结果较清晰", evidence_complete:"材料完整", evidence_or_linkage_review_required:"存在异常或边界条件", candidate_not_active:"订单、运单或客户关联尚未解决" };

export default function ReviewQueue() {
  const [data, setData] = useState<any>({items:[], total:0});
  const [resolution, setResolution] = useState<any>({items:[]});
  const [category, setCategory] = useState("");
  const [priority, setPriority] = useState("");
  const load = () => {
    const query = new URLSearchParams();
    if (category) query.set("triage_category", category);
    if (priority) query.set("priority", priority);
    fetch(api + "/api/review-queue?" + query).then(r=>r.json()).then(setData);
    fetch(api + "/api/review-queue/data-resolution").then(r=>r.json()).then(setResolution);
  };
  useEffect(load, []);
  const counts = (name:string) => data.items.filter((item:any)=>item.triage_category===name).length;
  return <main className="mx-auto max-w-7xl px-6 py-8">
    <div className="flex items-start justify-between gap-4"><div><h1 className="text-3xl font-bold">售后审核队列</h1><p className="mt-2 text-slate-600">批量导入后由确定性规则分流；仅提供审核建议，所有退款、换货与履约结果仍需人工确认。</p></div><span className="rounded bg-amber-100 px-2 py-1 text-xs">演示环境 · 已脱敏示例数据</span></div>
    <section className="mt-6 grid gap-3 md:grid-cols-5">{[["全部待处理",data.total],["可快速审核",counts("quick_review")],["待补充材料",counts("needs_evidence")],["异常待复核",counts("manual_review")],["数据待处理",resolution.items?.length||0]].map(([name,count])=><article key={String(name)} className="rounded-xl border bg-white p-4"><p className="text-sm text-slate-600">{name}</p><p className="mt-2 text-2xl font-bold">{count}</p></article>)}</section>
    <section className="mt-6 flex flex-wrap gap-3 rounded border bg-white p-4"><label>分流类别<select value={category} onChange={e=>setCategory(e.target.value)}><option value="">全部</option><option value="quick_review">可快速审核</option><option value="needs_evidence">待补充材料</option><option value="manual_review">异常待复核</option></select></label><label>优先级<select value={priority} onChange={e=>setPriority(e.target.value)}><option value="">全部</option><option value="high">高</option><option value="medium">中</option><option value="low">低</option></select></label><button onClick={load} className="rounded bg-blue-700 px-4 py-2 text-white">筛选</button></section>
    <div className="mt-6 overflow-x-auto rounded border bg-white"><table className="min-w-full text-sm"><thead className="bg-slate-50 text-left"><tr><th className="p-3">案件编号</th><th>订单号</th><th>售后金额</th><th>当前分流结果</th><th>优先级</th><th>当前问题 / 原因</th><th>建议下一步</th><th>操作</th></tr></thead><tbody>{data.items.map((item:any)=><tr key={item.id} className="border-t"><td className="p-3">{item.id.slice(-10)}</td><td>{item.order.reference}</td><td>¥{item.refund_request.amount}</td><td>{labels[item.triage_category]||"待评估"}</td><td>{labels[item.priority]}<p className="text-xs text-slate-500">{item.priority_reasons?.join("；")}</p></td><td>{(item.triage_reason_codes||[]).map((code:string)=>reasonLabels[code]||code.replace(/^missing_/,"缺少：")).join("；")||"材料完整"}</td><td>{item.suggested_next_action}</td><td><Link className="text-blue-700 underline" href={item.case_id ? "/cases/"+item.case_id : "/candidates/"+item.id}>继续审核</Link></td></tr>)}</tbody></table></div>
    <section className="mt-8 rounded border border-amber-200 bg-amber-50 p-5"><h2 className="text-xl font-bold">数据待处理</h2><p className="mt-1 text-sm">订单、运单或客户关联 ambiguous、unmatched、conflicting 的记录不会进入普通审核队列。</p>{resolution.items?.map((item:any)=><article key={item.id} className="mt-3 rounded border bg-white p-3"><b>{item.linkage_status}</b>：{item.blocking_reason||"需要处理关联关系"}</article>)||null}</section>
    <style jsx>{"label{display:flex;gap:.5rem;align-items:center;font-size:.875rem}select{border:1px solid #cbd5e1;border-radius:.375rem;padding:.45rem}"}</style>
  </main>;
}
