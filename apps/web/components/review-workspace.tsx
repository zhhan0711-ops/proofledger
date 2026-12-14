"use client";

import { useEffect, useState } from "react";

const api = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function ReviewWorkspace({ caseId }: { caseId: string }) {
  const [analysis, setAnalysis] = useState<any>(null);
  const [message, setMessage] = useState("");
  const [notes, setNotes] = useState("");
  const [reviewDecision, setReviewDecision] = useState("confirm_for_brief");
  const [drafts, setDrafts] = useState<any[]>([]);

  const load = () => {
    fetch(api + "/api/cases/" + caseId + "/agent-analyses/latest")
      .then(response => response.ok ? response.json() : null)
      .then(setAnalysis)
      .catch(() => setMessage("无法加载案件分析建议。"));
    fetch(api + "/api/cases/" + caseId + "/communication-drafts")
      .then(response => response.ok ? response.json() : {drafts:[]})
      .then(payload => setDrafts(payload.drafts || []));
  };
  useEffect(load, [caseId]);
  const run = () => {
    setMessage("正在整理案件材料…");
    fetch(api + "/api/cases/" + caseId + "/agent-analyses", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({mode:"sandbox"})})
      .then(response => { if (!response.ok) throw new Error(); setMessage("案件分析建议已生成。"); load(); })
      .catch(() => setMessage("案件分析未生成，请确认当前环境已启用分析功能。"));
  };
  const submitReview = async () => {
    if (!analysis?.id || !notes.trim()) { setMessage("请填写人工审核备注后再记录。"); return; }
    const response = await fetch(api + "/api/cases/" + caseId + "/reviews", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({analysis_id:analysis.id, decision:reviewDecision, notes:notes.trim()})});
    setMessage(response.ok ? "人工审核已记录；系统未触发退款、发货、库存或外部通知。" : "人工审核记录失败，请检查备注后重试。");
  };
  const advice = analysis?.business_advice;
  const facts = advice?.facts || [];
  const issues = advice?.issues || [];
  const actions = advice?.next_actions || [];
  const basis = advice?.basis || [];

  return <div id="review-workspace" className="mt-6 rounded-xl border bg-white p-6">
    <h2 className="text-xl font-bold">案件分析建议</h2>
    <p className="mt-1 text-sm text-slate-600">Agent 只负责整理材料、说明风险与建议下一步；资格判断以规则判断引擎为准，所有结果都需要人工确认。</p>
    {!analysis && <button onClick={run} className="mt-4 rounded bg-blue-700 px-4 py-2 text-white">生成案件分析建议</button>}
    {advice && <div className="mt-5 space-y-5">
      <div className="rounded border border-blue-200 bg-blue-50 p-4"><h3 className="font-semibold">当前结论</h3><p className="mt-1 font-medium">{advice.conclusion}</p><p className="mt-1 text-sm">{advice.conclusion_detail}</p></div>
      <div><h3 className="font-semibold">已确认事实</h3><ul className="mt-2 space-y-2">{facts.map((item:any, index:number) => <li key={index} className="rounded border p-3 text-sm"><b>{item.material_name}</b><p>{item.text}</p><a href="#case-materials" className="mt-1 inline-block text-blue-700 underline">查看关联审核材料</a></li>)}</ul></div>
      <div><h3 className="font-semibold">风险、冲突或缺失材料</h3><ul className="mt-2 space-y-2">{issues.map((item:any, index:number) => <li key={index} className="rounded border border-amber-200 bg-amber-50 p-3 text-sm"><b>{item.title}</b><p>{item.reason}</p><p className="text-xs text-slate-600">影响：{item.impact}</p><a href="#case-materials" className="mt-1 inline-block text-blue-700 underline">查看关联审核材料</a></li>)}</ul>{!issues.length && <p className="mt-2 text-sm">未发现需要额外说明的材料冲突或缺失。</p>}</div>
      <div><h3 className="font-semibold">建议下一步</h3><div className="mt-2 flex flex-wrap gap-2">{actions.map((item:any) => <a key={item.label} href={item.target} className="rounded bg-blue-700 px-3 py-2 text-sm text-white">{item.label}</a>)}</div></div>
      {drafts.length > 0 && <div><h3 className="font-semibold">补件沟通草稿</h3><p className="mt-1 text-xs text-slate-600">此功能仅生成草稿，不会自动向客户或外部平台发送消息。</p>{drafts.map((draft:any,index:number) => <article key={index} className="mt-2 rounded border p-3 text-sm"><b>{draft.audience}｜{draft.title}</b><p className="mt-1 whitespace-pre-wrap">{draft.body}</p><p className="mt-1 text-xs text-slate-600">依据：{draft.basis}</p><button onClick={()=>navigator.clipboard?.writeText(draft.body)} className="mt-2 text-blue-700 underline">复制草稿</button></article>)}</div>}
      <div><h3 className="font-semibold">分析依据</h3><ul className="mt-2 text-sm">{basis.map((item:any, index:number) => <li key={index}>{item.name}：{item.summary}</li>)}</ul><details className="mt-3 text-xs"><summary>查看技术追溯信息</summary><pre className="mt-2 overflow-auto rounded bg-slate-50 p-2">{JSON.stringify(advice.technical, null, 2)}</pre></details></div>
    </div>}
    {analysis && <div className="mt-6 border-t pt-5"><h2 className="text-xl font-bold">人工审核</h2><p className="mt-1 text-sm text-slate-600">人工决定是案件摘要的唯一确认入口，不会执行任何外部业务动作。</p><select value={reviewDecision} onChange={event=>setReviewDecision(event.target.value)} className="mt-3 rounded border p-2"><option value="confirm_for_brief">确认生成案件摘要</option><option value="request_more_evidence">要求补充证据</option><option value="escalate">升级处理</option></select><textarea value={notes} onChange={event => setNotes(event.target.value)} placeholder="必填：审核备注" className="mt-3 w-full rounded border p-2"/><button onClick={submitReview} className="mt-3 block rounded bg-indigo-700 px-4 py-2 text-white">记录人工审核</button></div>}
    {message && <p className="mt-3 text-sm text-slate-600">{message}</p>}
  </div>;
}
