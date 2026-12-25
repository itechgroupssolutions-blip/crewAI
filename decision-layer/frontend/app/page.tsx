import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Decision Layer — Financial Intelligence for Your Organization",
  description:
    "Enterprise financial intelligence and decision-support platform. Specialist AI agents investigate and recommend. Code calculates. People approve.",
};

const CAPABILITIES = [
  {
    title: "Evidence-backed investigations",
    body: "Data, contract, financial and revenue-assurance agents turn raw records into cases with verifiable evidence and calculations — never decorative summaries.",
  },
  {
    title: "Deterministic financial engines",
    body: "Calculations, reconciliation, risk scoring and scenario simulation run in deterministic code with stored inputs, never in a language model.",
  },
  {
    title: "Independent verification",
    body: "A dedicated verification agent challenges every finding before it becomes a conclusion — and failed checks return work for correction.",
  },
  {
    title: "Human-controlled decisions",
    body: "No consequential action is approved by the system. Proposers, approvers and receipt confirmations are separated, logged and hash-linked.",
  },
];

const STAGES = ["Draft", "Data Ready", "Findings", "Action Proposed", "Approval", "In Progress", "Money Received", "Closed"];

export default function HomePage() {
  return (
    <div className="min-h-screen">
      {/* Public header — deliberately no authenticated application navigation */}
      <header className="sticky top-0 z-10 border-b border-line bg-white/90 backdrop-blur">
        <div className="page-shell flex h-16 items-center justify-between">
          <span className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-md bg-navy text-cream text-sm font-bold" aria-hidden="true">DL</span>
            <span className="font-display text-lg font-bold text-navy">Decision Layer</span>
          </span>
          <nav className="flex items-center gap-3" aria-label="Public">
            <Link href="/sign-in" className="btn-secondary !px-4 !py-2 text-sm">Sign in</Link>
            <Link href="/sign-up" className="btn-primary !px-4 !py-2 text-sm">Get started</Link>
          </nav>
        </div>
      </header>

      {/* Hero */}
      <section className="border-b border-line bg-navy text-cream">
        <div className="page-shell py-20 md:py-28">
          <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-teal/40 bg-teal/15 px-4 py-1 text-xs font-semibold uppercase tracking-[0.18em] text-teal">
            Enterprise multi-agent financial intelligence
          </p>
          <h1 className="max-w-3xl font-display text-4xl font-bold leading-[1.12] md:text-6xl">
            From messy financial records to <span className="text-gold">verified decisions</span>.
          </h1>
          <p className="mt-6 max-w-2xl text-lg text-mist/90">
            Decision Layer coordinates specialised agents — data intelligence, financial analysis, revenue assurance,
            investigation, risk, forecasting and reporting — so every finding links to source records and every
            number links to its calculation.
          </p>
          <div className="mt-8 flex flex-wrap gap-4">
            <Link href="/sign-up" className="btn-primary !bg-gold !text-navy hover:!bg-cream">
              Create your workspace
            </Link>
            <Link href="/sign-in" className="btn-secondary !text-navy">Sign in</Link>
          </div>
          <dl className="mt-10 grid max-w-3xl grid-cols-2 gap-6 text-sm md:grid-cols-4">
            <div>
              <dt className="stat-label !text-mist/60">Data</dt>
              <dd className="mt-1 text-mist">CSV · Excel · contracts</dd>
            </div>
            <div>
              <dt className="stat-label !text-mist/60">Evidence</dt>
              <dd className="mt-1 text-mist">Traceable to source records</dd>
            </div>
            <div>
              <dt className="stat-label !text-mist/60">Control</dt>
              <dd className="mt-1 text-mist">Human approval gates</dd>
            </div>
            <div>
              <dt className="stat-label !text-mist/60">Audit</dt>
              <dd className="mt-1 text-mist">Append-only Decision Ledger</dd>
            </div>
          </dl>
        </div>
      </section>

      {/* How it works */}
      <section className="page-shell py-16">
        <h2 className="font-display text-2xl font-bold text-navy md:text-3xl">How the system works</h2>
        <p className="mt-3 max-w-2xl text-slate-600">
          Agents coordinate through structured contracts, deterministic engines do the real work, and humans
          approve consequential actions.
        </p>
        <ol className="mt-8 grid gap-4 md:grid-cols-3">
          {CAPABILITIES.map((item, i) => (
            <li key={item.title} className="card p-6">
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-teal">Step {String(i + 1).padStart(2, "0")}</p>
              <h3 className="mt-3 font-display text-lg font-bold text-navy">{item.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{item.body}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Case lifecycle — illustrative */}
      <section className="border-y border-line bg-cream">
        <div className="page-shell py-16">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <h2 className="font-display text-2xl font-bold text-navy md:text-3xl">Your case lifecycle</h2>
              <p className="mt-2 text-slate-600">
                Every investigation moves through an explicit, append-only stage machine. Each stage is recorded.
              </p>
            </div>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-teal">Illustrative — not live data</p>
          </div>
          <ol className="mt-8 flex flex-wrap gap-2" aria-label="Case stage flow">
            {STAGES.map((stage, i) => (
              <li key={stage} className="flex items-center gap-2">
                <span className="rounded-full border border-teal/30 bg-white px-4 py-2 text-sm font-semibold text-navy">{stage}</span>
                {i < STAGES.length - 1 && <span className="text-teal" aria-hidden="true">→</span>}
              </li>
            ))}
          </ol>
          <p className="mt-6 max-w-2xl text-sm text-slate-600">
            Stage names are illustrative of the workflow; your real stages are governed by the case they were
            created in. Nothing on this page is real customer data.
          </p>
        </div>
      </section>

      {/* Trust and security */}
      <section className="page-shell py-16">
        <div className="grid gap-6 md:grid-cols-2">
          <div className="card p-6">
            <h3 className="font-display text-lg font-bold text-navy">Company isolation</h3>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              Every record carries a company identifier. Enforcement lives in the backend and the database —
              not in interface code. Nobody sees another company&apos;s data.
            </p>
          </div>
          <div className="card p-6">
            <h3 className="font-display text-lg font-bold text-navy">Human-controlled approvals</h3>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              Identified exposure, approved actions and money received are never combined. The proposer cannot
              approve their own action. Receipts require evidence. The Decision Ledger is append-only and hash-linked.
            </p>
          </div>
        </div>
      </section>

      {/* Closing CTA */}
      <section className="border-t border-line bg-navy">
        <div className="page-shell py-16 text-center">
          <h2 className="font-display text-2xl font-bold text-white md:text-4xl">
            Investigate first. Decide after verification.
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-mist/80">
            Start with a company workspace, add your team, and open your first case.
          </p>
          <div className="mt-8 flex justify-center gap-4">
            <Link href="/sign-up" className="btn-primary !bg-gold !text-navy">Get started</Link>
            <Link href="/sign-in" className="btn-secondary">Sign in</Link>
          </div>
        </div>
      </section>

      <footer className="bg-navy pb-10 pt-6 text-mist/60 text-sm">
        <div className="page-shell flex flex-wrap items-center justify-between gap-4 border-t border-mist/10 pt-6">
          <p>Decision Layer — financial intelligence and decision operations</p>
          <Link href="/sign-in" className="text-mist/80 hover:text-white">Sign in</Link>
        </div>
      </footer>
    </div>
  );
}
