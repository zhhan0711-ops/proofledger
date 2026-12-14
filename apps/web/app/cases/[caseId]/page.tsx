import Link from "next/link";
import {getAnalysis,getAuditLogs,getCase} from "../../../lib/api";
import {WorkflowSteps} from "../../../components/workflow-steps";
import {CaseMaterials} from "../../../components/case-materials";
import {EligibilityDecisionPanel} from "../../../components/eligibility-decision-panel";
import {ReviewWorkspace} from "../../../components/review-workspace";

const audit:any={manual_sandbox_case_created:"系统已创建案件",return_exchange_order_item_created:"系统已添加订单商品",return_exchange_request_created:"审核员已创建退换货申请",eligibility_confirm:"审核员已确认资格判断",review_confirm_for_brief:"审核员已确认案件摘要",case_seeded:"系统已创建演示案件"};

export default async function Page({params}:{params:Promise<{caseId:string}>}) {
  const {caseId}=await params;
  const [c,a,logs]=await Promise.all([getCase(caseId),getAnalysis(caseId),getAuditLogs(caseId)]);
  const returning=c.dispute_type!=="item_not_received";
  const missing=returning?"商品状态照片、验货记录或退回商品检查记录":"物流轨迹、签收或投递证明";
  const action=c.status==="needs_more_evidence"?"补充缺失材料":returning?"运行资格判断":"运行证据分析";
  const target=c.status==="needs_more_evidence"?"#case-materials":returning?"#eligibility-decision":"#review-workspace";
  return <main className="mx-auto max-w-6xl px-6 py-8"><Link href="/" className="text-blue-700">← 返回运营工作台</Link><WorkflowSteps status={c.status} disputeType={c.dispute_type}/><section className="mt-4 rounded-xl border bg-white p-6"><p className="font-mono text-xs">Case ID：{c.id}</p><h1 className="text-3xl font-bold">{c.title}</h1><p className="text-slate-600">{c.claimant_statement}</p></section><section className="mt-6 rounded-xl border border-amber-200 bg-amber-50 p-6"><h2 className="text-xl font-bold">案件状态摘要</h2><p className="mt-2"><b>当前处理进度：</b>{c.status==="needs_more_evidence"?"待补充审核材料":c.status==="human_review_required"?"待人工确认":c.status==="brief_confirmed"?"已完成":returning?"待运行资格判断":"待运行证据分析"}</p><p className="mt-1 text-sm">已具备：{c.evidence.length} 项审核材料。仍需关注：{missing}。</p><a href={target} className="mt-3 inline-block rounded bg-blue-700 px-4 py-2 text-white">{action}</a></section><CaseMaterials caseId={caseId} evidence={c.evidence} timeline={a.event_timeline}/><section className="mt-6 rounded-xl border bg-white p-6"><h2 className="text-xl font-bold">操作记录</h2>{logs.map(x=><article key={x.id} className="mt-3 border-l-2 border-slate-300 pl-3"><p>{audit[x.action]||"系统已记录案件操作"}</p><p className="text-xs text-slate-500">{new Date(x.created_at).toLocaleString("zh-CN")} · {x.actor_id}</p><details className="text-xs"><summary>查看完整技术记录</summary>Audit Event Code：{x.action}</details></article>)}</section><EligibilityDecisionPanel caseId={caseId} evidence={c.evidence.map(x=>({id:x.id,type:x.type,title:x.title}))}/><ReviewWorkspace caseId={caseId}/></main>;
}
