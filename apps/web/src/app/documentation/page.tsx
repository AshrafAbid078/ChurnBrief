import type { Metadata } from "next";
import Link from "next/link";
import { PublicHeader } from "@/components/PublicHeader";
import { EVIDENCE_LABELS, EXPOSURE_LABELS, PROFILE_LABELS } from "@/lib/labels";
import { DocumentationContents } from "./DocumentationContents";
import "../home.css";
import "./documentation.css";

export const metadata: Metadata = {
  title: "Documentation | ChurnBrief",
  description: "Learn how to score customer batches, interpret churn risk, and review retention campaigns in ChurnBrief.",
};

export default function DocumentationPage() {
  return (
    <div className="home-page">
      <a href="#documentation-content" className="skip-link">Skip to content</a>
      <PublicHeader>
        <Link href="/#feedback" className="home-nav-link">Feedback</Link>
      </PublicHeader>

      <main id="documentation-content" tabIndex={-1}>
        <div className="docs-hero">
          <div className="home-container">
            <h1>Documentation</h1>
            <p>Learn what each part of ChurnBrief does, how to read the numbers, and how to go from a customer CSV to an approved retention plan.</p>
          </div>
        </div>

        <div className="home-container docs-layout">
          <DocumentationContents />

          <article className="docs-article" aria-label="ChurnBrief user guide">
            <section id="start-here">
              <h2>Start here</h2>
              <p>ChurnBrief helps your team decide which customers to review for retention outreach. A <strong>batch</strong> is one uploaded snapshot of customer records. Select the same batch as you move between workspace screens.</p>
              <ol>
                <li>Upload and score a CSV in <a href="#batches">Batches</a>.</li>
                <li>Review your batch in <a href="#dashboard">Dashboard</a>, then use <a href="#customers">Customers</a> or <a href="#segments">Segments</a> to narrow the list.</li>
                <li>Build a plan in <a href="#campaigns">Campaigns</a>, review the preview, and approve it before export.</li>
              </ol>
              <dl className="docs-roles">
                <div>
                  <dt>Analyst</dt>
                  <dd>Uploads batches, investigates churn risk, creates and previews plans, and records pilot outcomes.</dd>
                </div>
                <div>
                  <dt>Manager</dt>
                  <dd>Reviews predictions and campaign previews, requests revisions or approves plans, and reads visitor feedback.</dd>
                </div>
              </dl>
              <p>This guide is public. Sign in with a workspace account to work with batches, customer records, and campaigns.</p>
            </section>

            <section id="batches">
              <h2>Batches</h2>
              <p>Start here when you have a new file to score or want to see whether an upload is ready to review.</p>
              <ol>
                <li>Download the Telco CSV template from <strong>Batches</strong>. The standard upload limits are 20 MB and 50,000 rows.</li>
                <li>Use the import preview to match renamed columns and review validation errors. It also flags a file that exactly matches an earlier upload.</li>
                <li>Submit the corrected CSV and wait for <strong>Completed</strong>. A completed batch can open in the dashboard. A validation failure has a downloadable report showing what to fix.</li>
              </ol>
              <p>Each batch keeps the model version used for scoring. Analysts can retry failed scoring from the batch list.</p>
            </section>

            <section id="dashboard">
              <h2>Dashboard</h2>
              <p>Use the batch picker to see how risk is distributed in one completed upload. The header numbers help decide where to investigate first.</p>
              <dl className="docs-definitions">
                <div><dt>Scored customers</dt><dd>How many customer records have a prediction in the selected batch.</dd></div>
                <div><dt>Average churn probability</dt><dd>The mean predicted risk across customers in the batch.</dd></div>
                <div><dt>High-risk customers</dt><dd>How many customers meet the high-risk threshold, along with their share of the batch.</dd></div>
                <div><dt>{EXPOSURE_LABELS.revenueAtRiskTitle}</dt><dd>For each customer, multiply predicted churn probability by monthly charges and by 12, then sum across the batch. Use it to compare subscription revenue exposure across groups.</dd></div>
              </dl>
              <p>The histogram shows the distribution across probability ranges and marks the medium and high thresholds. Open a risk tier or use <strong>Explore customers</strong> to see the underlying records.</p>
            </section>

            <section id="customers">
              <h2>Customers</h2>
              <p>Use Customer Risk Explorer to find a customer by ID or narrow a batch by risk tier, contract, and tenure. Open a customer profile when you need to understand an individual prediction.</p>
              <p>The profile shows predicted probability, billing details, and a SHAP chart. The chart explains how each factor moved the model’s raw score, measured in log-odds. The <strong>{PROFILE_LABELS.appearancesTitle}</strong> section shows other uploads containing the same customer ID.</p>
            </section>

            <section id="segments">
              <h2>Segments</h2>
              <p>Use Segments to compare named groups based on contract type, tenure, and predicted risk. Group size, average predicted risk, and annualized revenue exposure help decide which audience to investigate or include in a plan.</p>
              <p>Open matching customers to inspect the group, or use <strong>Draft campaign</strong> as an analyst to carry its eligibility filters into a new plan.</p>
            </section>

            <section id="campaigns">
              <h2>Campaigns</h2>
              <p>Use Campaigns to plan who should receive an offer or outreach, estimate the budget, and agree on the final assignment list.</p>
              <h3>Build and preview</h3>
              <p>Choose a completed batch. Enter the budget, margin, and planning period, then add actions with costs, assumed save rates, eligibility rules, and capacity. A preview shows which customers could be assigned an action, estimated spend, and calculated net gain.</p>
              <h3>Compare two plans</h3>
              <p>Duplicate a plan to try another budget or action. Select two up-to-date previews from the same batch and model to compare reach, customer overlap, spend, and calculated gain.</p>
              <h3>Review, approve, and export</h3>
              <p>A manager can return a preview with a comment or approve it. If an analyst changes the plan, run a fresh preview before approval. Approval freezes the assignments and assumptions. Use the approved CSV for the assignment list and the one-page PDF to share a summary. Archiving closes these exports.</p>
            </section>

            <section id="pilot-outcomes">
              <h2>Pilot outcomes</h2>
              <p>After approval, an analyst can start a pilot with a treatment group and a holdout group. Send outreach to the treatment group and use the holdout group as the comparison group. Record outreach, offer acceptance, and follow-up churn as they occur.</p>
              <p>The pilot report compares dated follow-up outcomes within the configured window. Check how many customers in each group have completed follow-up before interpreting the observed retention lift.</p>
            </section>

            <section id="model-info">
              <h2>Model Info</h2>
              <p>Use Model Info to see which model is active and which features influenced predictions most across evaluated records. The calibration chart compares predicted probabilities with the churn rates observed in similar score ranges on the test data.</p>
              <p>The IBM Telco benchmark is one snapshot. Evaluation describes performance on held-out benchmark records. A pilot with actual follow-up data can help your team learn about outcomes for its own customers.</p>
              <dl className="docs-definitions">
                <div><dt>{EVIDENCE_LABELS.predicted}</dt><dd>A model estimate, such as churn probability or risk tier.</dd></div>
                <div><dt>{EVIDENCE_LABELS.assumed}</dt><dd>A planning input such as a save rate, cost, or margin.</dd></div>
                <div><dt>{EVIDENCE_LABELS.calculatedScenario}</dt><dd>A campaign estimate based on predictions and the plan’s assumptions.</dd></div>
              </dl>
            </section>

            <section id="feedback">
              <h2>Feedback</h2>
              <p>Send questions, report issues, or suggest improvements from the homepage. Managers can find visitor messages in the workspace Feedback inbox.</p>
              <Link className="workspace-button" href="/#feedback">Send homepage feedback</Link>
            </section>
          </article>
        </div>
      </main>
    </div>
  );
}
