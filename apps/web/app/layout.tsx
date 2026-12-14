import "./globals.css";
import Link from "next/link";
export const metadata = { title: "ProofLedger｜退换货与争议证据审核工作台", description: "退换货与争议证据审核工作台" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="zh-CN"><body><header className="border-b bg-slate-950 text-white"><div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4"><div><Link href="/" className="text-xl font-semibold">ProofLedger</Link><p className="text-xs text-slate-300">退换货与争议证据审核工作台</p></div><span className="rounded bg-amber-100 px-2 py-1 text-xs font-medium text-amber-950">演示环境 · 已脱敏示例数据</span></div></header><div className="border-b bg-amber-50 px-6 py-2 text-center text-xs text-amber-950">仅支持匿名化或合成数据。系统提供证据整理与资格判断建议，所有结果均需人工确认；不会自动退款、发货、锁库或修改库存。</div>{children}</body></html>;
}

