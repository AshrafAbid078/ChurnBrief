import Link from "next/link";
import { PublicHeader } from "@/components/PublicHeader";
import { HomeFeedbackForm } from "@/components/forms/HomeFeedbackForm";
import { BatchesIcon, CampaignsIcon, CustomersIcon } from "@/components/ui/Icons";
import { formatInteger, formatProbability } from "@/lib/format";
import { EVIDENCE_LABELS, RISK_TIER_LABELS } from "@/lib/labels";
import "./home.css";

const demoTiers = [
  { tier: "high", count: 1506 },
  { tier: "medium", count: 1532 },
  { tier: "low", count: 4005 },
] as const;

const demoTotal = demoTiers.reduce((total, entry) => total + entry.count, 0);

const features = [
  {
    title: "Upload a customer file",
    description: "Check column mappings before scoring. ChurnBrief flags invalid rows so you can fix them first.",
    icon: BatchesIcon,
  },
  {
    title: "See who’s at risk and why",
    description: "Start with high-risk customers. Open a profile to see which factors raise or lower their score.",
    icon: CustomersIcon,
  },
  {
    title: "Compare retention plans",
    description: "Compare reach and cost side by side, then send a plan for manager approval.",
    icon: CampaignsIcon,
  },
];

const questions = [
  {
    question: "What does the demo show?",
    answer: "The IBM Telco benchmark contains 7,043 customers in one snapshot. The risk tiers illustrate model predictions. Campaign previews use assumed save rates, costs, and margins to estimate what a plan could achieve.",
  },
  {
    question: "Which files can I upload?",
    answer: "Download the template from Batches and upload a CSV with up to 50,000 rows and a file size of 20 MB. The import preview helps match renamed columns and shows rows that need fixing before scoring.",
  },
  {
    question: "How can I measure campaign outcomes?",
    answer: "After approval, run a pilot with a holdout group. Track outreach, offers accepted, and follow-up churn to compare outcomes across the groups.",
  },
];

export default function HomePage() {
  return (
    <div className="home-page">
      <a href="#home-content" className="skip-link">Skip to content</a>
      <PublicHeader>
        <a href="#how-it-works" className="home-nav-link">How it works</a>
        <Link href="/documentation" className="home-nav-link">Documentation</Link>
        <a href="#feedback" className="home-nav-link">Feedback</a>
      </PublicHeader>

      <main id="home-content" tabIndex={-1}>
        <section aria-labelledby="home-heading" className="home-hero">
          <div className="home-container home-hero-layout">
            <div>
              <h1 id="home-heading" className="home-headline">
                See which customers <em>might leave.</em>
              </h1>
              <p className="home-intro">
                Upload your customer data, see what’s driving churn risk, and compare
                retention plans before deciding who to contact.
              </p>
              <div className="home-actions">
                <Link href="/dashboard" className="home-primary">
                  Open demo dashboard <span aria-hidden="true">→</span>
                </Link>
              </div>
            </div>

            <figure className="home-preview" aria-labelledby="preview-heading">
              <figcaption className="home-preview-header">
                <div>
                  <h2 id="preview-heading">Churn risk by tier</h2>
                  <p>IBM Telco benchmark · Example snapshot</p>
                </div>
                <span className="home-evidence">{EVIDENCE_LABELS.predicted}</span>
              </figcaption>
              <div className="home-preview-body">
                <p className="home-preview-total">
                  <strong className="tabular-nums">{formatInteger(demoTotal)}</strong>
                  <span>scored customers</span>
                </p>
                <div className="home-distribution" aria-hidden="true">
                  {demoTiers.map(({ tier, count }) => (
                    <span key={tier} data-tier={tier} style={{ flexGrow: count }} />
                  ))}
                </div>
                <dl className="home-preview-stats">
                  {demoTiers.map(({ tier, count }) => (
                    <div key={tier} className="home-preview-stat">
                      <dt><span data-tier={tier} aria-hidden="true" />{RISK_TIER_LABELS[tier]}</dt>
                      <dd>
                        <strong className="tabular-nums">{formatInteger(count)}</strong>
                        <span className="tabular-nums">{formatProbability(count / demoTotal)}</span>
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            </figure>
          </div>
        </section>

        <section id="how-it-works" aria-labelledby="features-heading" className="home-features">
          <div className="home-container">
            <h2 id="features-heading">How it works</h2>
            <ul className="home-feature-list">
              {features.map(({ title, description, icon: Icon }) => (
                <li key={title}>
                  <Icon className="home-feature-icon" />
                  <h3>{title}</h3>
                  <p>{description}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section aria-labelledby="workspace-details-heading" className="home-details">
          <div className="home-container home-details-layout">
            <div>
              <h2 id="workspace-details-heading">What your team can do</h2>
              <dl className="home-roles">
                <div>
                  <dt>Analysts</dt>
                  <dd>Score customer batches, explore risk by segment, and compare campaign previews before requesting approval.</dd>
                </div>
                <div>
                  <dt>Managers</dt>
                  <dd>Review campaign assumptions, request revisions, approve a plan, and export the approved assignments or a PDF summary.</dd>
                </div>
              </dl>
            </div>
            <div className="home-questions">
              <h3>Common questions</h3>
              {questions.map(({ question, answer }) => (
                <details key={question}>
                  <summary>{question}</summary>
                  <p>{answer}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        <section id="feedback" aria-labelledby="feedback-heading" className="home-feedback">
          <div className="home-container">
            <div className="home-feedback-panel">
              <div>
                <h2 id="feedback-heading">Send us feedback</h2>
                <p>Tell us what was hard to use, report an issue, or suggest a feature. Your message goes to the ChurnBrief team’s inbox.</p>
              </div>
              <HomeFeedbackForm />
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
