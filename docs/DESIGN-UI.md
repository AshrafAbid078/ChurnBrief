# ChurnBrief UI design

The public pages explain how ChurnBrief turns a customer CSV into a prioritized retention list. The signed-in workspace puts the current batch, its predicted risk, and the next available actions in view first.

## Appearance

| Surface | Light | Dark |
| --- | --- | --- |
| Workspace canvas | #f6f7f9 | #0e141e |
| Workspace cards and tables | #ffffff | #171f2b |
| Workspace secondary surfaces | #eef1f4 | #222c39 |
| Sidebar | #1e2b3b | #1e2b3b |
| Primary text | #19263a | #eff4ff |
| Secondary text | #354861 | #d2dff2 |
| Muted text | #50627a | #aabedc |
| Action blue | #2856c0 | #a8c2ff |
| Interactive borders | #7b879e | #8194b1 |

Use the tokens in `apps/web/src/app/globals.css` for page surfaces, text, focus outlines, controls, and charts. The home preview uses a navy gradient. Dashboard cards use a shared surface, with coral reserved for the high-risk number and warning icon. Risk pills pair **High** with coral, **Medium** with amber, and **Low** with teal. Status badges carry full text labels.

The homepage, documentation, sign-in, and workspace use the blue and teal interlocking CB mark beside the ChurnBrief wordmark. The collapsed and narrow workspace header can show the mark on its own. The browser favicon uses the blue app tile with the white and teal version of the monogram.

The sun and moon control is present on the homepage, sign-in screen, and signed-in utility bar. The first visit follows the device appearance. An explicit choice is saved in the browser under `churnbrief-theme` and applied before paint. The control has a visible keyboard focus ring and exposes the dark-mode state through `aria-pressed`.

## Public homepage and sign-in

- Introduce the retention workflow with an example benchmark snapshot, followed by analyst and manager capabilities and expandable answers about the demo, CSV imports, and pilot outcomes.
- Put the public navigation links and sign-in action inside the header menu on small screens. Keep the theme control in the header. Link to the public Documentation page from the homepage and the workspace help link. The guide has a sticky desktop table of contents and a compact **On this page** menu on narrow screens.
- Link to the feedback form from the homepage navigation. Accept a short message, confirm receipt after the API saves it, and keep the draft on submission errors. Managers access the inbox through **Feedback** in workspace navigation.
- Mask passwords by default. The sign-in form has a keyboard-accessible eye button that shows or hides the current value, then masks the field again when credentials are submitted.

## Typography and copy

- Use locally hosted Instrument Serif for the home and sign-in headlines. Use system sans-serif for workspace headings, controls, table labels, and descriptions. Use monospace for technical identifiers.
- Workspace page titles use 28-34 px bold text. Descriptions use 16 px, control and body copy normally uses 15 px, and secondary labels use 13 px. Dashboard numbers use 24-36 px with tabular numerals.
- On the dashboard, the page title remains available to assistive technology and the batch picker leads visually. Other workspace pages retain visible titles and short descriptions. Use verbs for actions and describe what each chart answers.
- Use the evidence constants in `apps/web/src/lib/labels.ts`. **Predicted** identifies model output. **Assumed, not measured** identifies scenario inputs. **Calculated scenario** identifies campaign estimates. **Synthetic / simulated** identifies simulated evidence.
- Display **Annualized revenue exposure** for churn probability multiplied by monthly charges and 12. Describe SHAP contributions in raw model-score log-odds and label cross-batch customer records **Appearances across uploaded batches**.

## Dashboard and responsive layout

- Use a dark slate sidebar in both themes with a shaded active link, help link, and signed-in account. Desktop users can collapse it to icons while retaining accessible navigation labels. The mobile menu exposes the same destinations.
- Put the selected batch and **Explore customers** action above the four KPI cards. Use two columns from 360 px and one below that. Use the **Active batch** badge on the scored-customer card. The shared utility header and dashboard KPIs omit the model version label.
- Put the full-width blue risk histogram below the metrics. Draw the configured medium and high thresholds as dashed and dotted lines with labeled legend entries. Put contract exposure, the risk tiers, and the high-risk customer table below. The exposure card shows the selected batch value. Calibration uses a solid observed line and a dashed ideal line. SHAP bars show direction through their position relative to zero and explicit text in the detail view.
- Use the shared `ChartTooltip` for value text, tooltip surfaces, and wrapping on narrow charts. Match hover highlights to the active theme. Tables scroll inside their own region when they are wider than the viewport. Use labeled controls, visible focus outlines, keyboard-accessible navigation, and reduced-motion styles.

## Data states

- Keep loading, empty, and error states visible where the data would appear. Give the next available action when a user can resolve the issue.
- Preserve the destination through sign-in and use role-aware controls. Show a readiness warning when the service is degraded. A model version mismatch shows the expected and loaded versions when the API supplies them.
- Unfinished batches continue to show scoring status. Campaign approval, revision conflicts, and frozen results remain distinguished in the workflow.

The user's light and dark mockup defines the sidebar, batch toolbar, KPI cards, and histogram layout. Theme and control behavior draws on Vercel's interface guidelines. [Vercel Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines)
