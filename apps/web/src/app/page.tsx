import Link from "next/link";
import { CustomersIcon, DashboardIcon, ModelIcon } from "@/components/ui/Icons";
import { formatInteger, formatProbability } from "@/lib/format";
import { EVIDENCE_LABELS, EXPOSURE_LABELS, RISK_TIER_LABELS } from "@/lib/labels";
import "./home.css";

const demoTiers = [
  { tier: "high", count: 1506 },
  { tier: "medium", count: 1532 },
  { tier: "low", count: 4005 },
] as const;

const demoTotal = demoTiers.reduce((total, entry) => total + entry.count, 0);

const features = [
  {
    title: "Spot churn risk",
    description: `See how risk is distributed across a customer batch and compare ${EXPOSURE_LABELS.revenueAtRiskTitle.toLowerCase()} by contract.`,
    icon: DashboardIcon,
  },
  {
    title: "Understand each score",
    description: "Filter customers by risk or contract and see which factors push a customer’s score up or down.",
    icon: CustomersIcon,
  },
  {
    title: "Review the model",
    description: "Check how the model performed on held-out data, how well its probabilities are calibrated, and where the results have limits.",
    icon: ModelIcon,
  },
];

export default function HomePage() {
  return (
    <div className="home-page">
      <a href="#home-content" className="skip-link">Skip to content</a>
      <header className="home-header">
        <div className="home-container">
          <Link href="/" className="home-brand">
            <span className="brand-mark" aria-hidden="true">CB</span>
            <span translate="no">ChurnBrief</span>
          </Link>
          <nav aria-label="Main navigation" className="home-nav">
            <a href="#how-it-works" className="home-nav-link">How it works</a>
            <Link href="/login" className="workspace-button">Sign in</Link>
          </nav>
        </div>
      </header>

      <main id="home-content" tabIndex={-1}>
        <section aria-labelledby="home-heading" className="home-hero">
          <div className="home-container home-hero-layout">
            <div>
              <h1 id="home-heading" className="home-headline">
                See which customers <span>might leave.</span>
              </h1>
              <p className="home-intro">
                ChurnBrief helps retention teams find customers at risk, see what drives their
                scores, and estimate the subscription revenue exposed to churn.
              </p>
              <Link href="/dashboard" className="home-primary">
                Open demo dashboard <span aria-hidden="true">→</span>
              </Link>
            </div>

            <figure className="home-preview" aria-labelledby="preview-heading">
              <figcaption className="home-preview-header">
                <div>
                  <h2 id="preview-heading">Churn risk by tier</h2>
                  <p>IBM Telco benchmark · Model v1 demo</p>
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
      </main>
    </div>
  );
}
