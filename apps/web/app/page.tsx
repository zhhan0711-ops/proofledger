import Link from "next/link";
import { getCases } from "../lib/api";
export default async function Dashboard() {
  const cases = await getCases();
  return <main className="mx-auto max-w-6xl px-6 py-10"><div className="flex items-start justify-between gap-4"><div><p className="mb-2 text-sm font-semibold text-indigo-700">MVP · 确定性证据工作台</p><h1 className="text-3xl font-bold">沙盒争议案件</h1></div><Link href="/cases/new" className="rounded bg-indigo-700 px-4 py-2 text-sm font-semibold text-white">+ 新建案件</Link></div><p className="mt-2 max-w-3xl text-slate-600">审核合成或手动录入的沙盒“未收到商品”案件。此处不连接真实数据、支付或区块链。</p><div className="mt-8 grid gap-4 md:grid-cols-3">{cases.map((item) => <Link key={item.id} href={`/cases/${item.id}`} className="rounded-xl border bg-white p-5 shadow-sm transition hover:border-indigo-400 hover:shadow"><div className="flex items-start justify-between gap-3"><p className="font-mono text-xs text-slate-500">{item.id}</p><span className="rounded-full bg-slate-100 px-2 py-1 text-xs">{item.data_origin === "manual_sandbox" ? "手动沙盒" : "示例案件"}</span></div><h2 className="mt-3 text-lg font-bold">{item.title}</h2><p className="mt-3 text-sm text-slate-600">{item.claimant_statement}</p><p className="mt-4 text-sm font-medium text-indigo-700">查看案件 →</p></Link>)}</div></main>;
}

