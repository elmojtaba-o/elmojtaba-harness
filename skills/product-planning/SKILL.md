---
name: product-planning
description: Translate product-owner specifications into acceptance criteria, an appropriate technology decision and deliverable slices within the general harness.
---

# Product planning

Use the existing docs/product brief, architecture decision and delivery plan.
For an existing repository, inspect its implementation and tests before proposing
new infrastructure. For a new product, extract users, core journey, constraints,
success conditions and exclusions from the provided specifications.

Give acceptance criteria stable IDs with observable outcomes. Resolve material
ambiguities in business behavior early. State reversible assumptions and proceed
with authorized work; do not impose a new approval gate at each planning stage.

When no technology is chosen, select an approach from the requirements and
record the rationale. Consider team experience, deployment constraints, data,
integrations, cost and maintainability. Research current official sources when
making version, pricing or compatibility claims. Do not default every product to
a web app, a particular language, framework, database or ERP. If options differ
materially for the owner, explain the business tradeoff and recommend one.

Plan vertical slices with acceptance IDs, dependencies and meaningful checks.
Do not generate a large speculative backlog. Record the runtime contract in the
architecture document: install, start/stop, isolated test data, any required
ports, test tools and supported environment. Configure harness.json with actual
check argument arrays after choosing the tools. Empty checks deliberately fail.

Do not create accounts, incur charges, publish specifications or deploy merely
because those actions appear in a plan. Use the authorization already supplied.
