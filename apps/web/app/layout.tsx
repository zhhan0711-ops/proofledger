import "./globals.css";
import Link from "next/link";
export const metadata = { title: "ProofLedger 争议证据工作台", description: "沙盒争议证据工作台" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="zh-CN"><body><header className="border-b bg-slate-950 text-white"><div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4"><Link href="/" className="text-xl font-semibold">ProofLedger</Link><span className="rounded bg-amber-300 px-2 py-1 text-xs font-bold text-slate-950">沙盒模式 · 合成数据</span></div></header>{children}</body></html>;
}

