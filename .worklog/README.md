# Work log

Record the decisions that shaped your solution, and why you made them. Pick real choices you had to weigh, not every small step. Judges and reviewers read this alongside your code, demo and agent files.

Keep it short: a few lines per field is enough. Don't put your name or other personal details in this file.

## Linking decisions to your git history

Every decision must be traceable in your commits. Follow these three rules:

1. **Give each decision an ID**: `D1`, `D2`, `D3`, and so on, in the order you make them.
2. **Log it when you make it.** Add the entry to this file in the same commit as the first code that carries the decision out, or in an earlier commit. Don't write the log at the end.
3. **Tag every commit that carries the decision out** with a trailer on the last line of the commit message:

   ```
   Add retry wrapper for outbound HTTP calls

   Decision: D4
   ```

   A commit that carries out more than one decision gets one trailer line per decision.

Don't squash, rebase or force-push your history, because that removes the link between this log and your code.

Check your links before you submit:

```
git log --grep="Decision: D4" --oneline
git log --oneline -- .worklog/README.md
```

The first command should list the commits for that decision. The second should show this file growing over the five days, not appearing in one commit at the end.

## About your build

| | |
|---|---|
| Stack you built in | Python 3.12, FastAPI, SQLModel (SQLite), Pydantic |
| Interface (API, CLI, UI, other) | UI: server-rendered HTML pages, no JavaScript |
| Coding agent(s) and model(s) | Claude Code (Claude Fable 5.2) |
| LLM used in the agent feature | Claude Opus 5.5 through the Anthropic Python SDK |
| Extensions built, if any | Résumé import, job description to goal, AI hour estimates, study-time logging, hours by stack distance |

## Decisions

### D1. FastAPI with SQLModel as the application stack

- **When:** day 1
- **Area:** architecture
- **Context:** the project needed a Python web stack before any feature work could start, and it has to handle LLM output, forms and settings.
- **Options considered:** Django; Flask; FastAPI with SQLModel.
- **Choice:** FastAPI with SQLModel.
- **Why:** it is the simplest of the three to set up and reason about, and Pydantic validates LLM output, forms and settings with one tool. Trade-off: no built-in admin or batteries that Django would give.
- **Agent's role:** I chose the stack and asked the agent to scaffold the project skeleton (package with an app factory, settings, database session, a hello page, one test, ruff, `CLAUDE.md` rules) and move `skills.json` into the package's `data/` folder, without building any features yet.
- **Commits:** `bffb1db`, `bb2ea30`
- **Looking back:**

### D2. SQLite file, with the skill catalogue seeded into a table

- **When:** day 1
- **Area:** data
- **Context:** profiles and their skills must survive a server restart, and a profile may only hold skills that exist in `skills.json`.
- **Options considered:** a server database such as PostgreSQL; a SQLite file with the catalogue kept only in memory; a SQLite file with the catalogue copied into a table at startup.
- **Choice:** a single SQLite file. On every startup `skills.json` is validated and inserted or updated in a `skill` table. Each skill on a profile is one row keyed by the (profile, skill) pair.
- **Why:** a file on disk persists with nothing to install. With the catalogue in a table, profile skills point at real catalogue rows, and the pair key makes a duplicate skill on one profile impossible at the database level. Trade-offs: SQLite suits one server process only, and the JSON file is re-read on every start.
- **Agent's role:** I asked the agent to set up the database so data survives a restart and to choose the idiomatic way. It proposed and built this design, added a test that starts the app twice on the same file, and explained the choices, which I reviewed before logging them.
- **Commits:** `bb2ea30` (the code; tagged `Decision: D1` because this entry was logged one commit later), and the commit that adds this entry
- **Looking back:**

### D3. Pydantic form models, thin endpoints and a service layer

- **When:** day 1
- **Area:** architecture
- **Context:** the profile pages take input from plain HTML forms with no JavaScript, so every rule (level 1 to 5, required fields, known goal type) has to be enforced on the server.
- **Options considered:** hand-written checks inside each endpoint; one Pydantic model per form, with the logic in service functions that the endpoints call.
- **Choice:** one Pydantic model per form (create profile, add skill, change level). Endpoints only read the form, call one function in `services.py` and return a page or a redirect. A missing profile or skill raises one `NotFoundError` that is turned into a 404 page in one place, and every successful form post redirects back to the profile page.
- **Why:** the rules are declared once and bad input is rejected with a readable error page before any application code runs. Logic in services can be tested and reused without HTTP. The redirect stops a page refresh from resubmitting a form. Trade-off: more small files than putting everything in the endpoints, and invalid input shows a separate error page instead of the form with inline messages.
- **Agent's role:** I gave the agent the feature requirements and the `CLAUDE.md` rules (Pydantic for outside input, thin endpoints) and asked for the idiomatic approach. It built the forms, services, routes and tests, and explained its choices, which I reviewed before logging them.
- **Commits:** `bb2ea30` (the code; tagged `Decision: D1` because this entry was logged one commit later), and the commit that adds this entry
- **Looking back:**

### D4. Goal skills picked by the user, prerequisites from the graph

- **When:** day 1
- **Area:** architecture
- **Context:** the goal is free text, and `skills.json` has no roles or projects to map it to skills.
- **Options considered:** user picks goal skills from the graph; an LLM suggests them from the goal text.
- **Choice:** user picks; each pick also adds its ancestors in the graph as prerequisites, and any row can be removed. The comparison lives in pure functions in `gap.py`.
- **Why:** works with no LLM, so it is also the fallback for the later agent feature. Trade-off: the user must know what the goal needs.
- **Agent's role:** the agent laid out both options and recommended this one; I chose it and the agent built it.
- **Commits:** `d143ffb`
- **Looking back:**

### D5. Learning path computed on each view, hours by distance

- **When:** day 1
- **Area:** architecture
- **Context:** the path must order the missing skills and say how long they take; `skills.json` has no effort data.
- **Options considered:** store path steps as rows; compute the path from the gap on each view. For effort: fixed hours per skill; hours relative to what the learner knows; an LLM estimate.
- **Choice:** compute on each view in pure functions (`path.py`), prerequisites first. Hours depend on distance to the nearest known skill, from the skill graph and the organisers' stack tiers table: close 10, medium 20, far 30.
- **Why:** a derived path can never be out of date when skills or the goal change, and needs no sync code. Relative hours reward related knowledge. Trade-off: three coarse tiers.
- **Agent's role:** I asked the agent to pick the best options. It first built fixed hours (`093cadb`); I asked for hours relative to what the learner knows and pointed it to the stack tiers table.
- **Commits:** `093cadb`, `f3c8002`
- **Looking back:**

### D6. Progress as a confirmed plan compared with the live path

- **When:** day 1
- **Area:** architecture
- **Context:** progress must show done steps, the next step, and what happens when the path changes.
- **Options considered:** store the whole path and edit it on every change; store only the confirmed plan and compare it with the computed path.
- **Choice:** one `TrackedStep` row per confirmed step, with a completion time. A pure function compares it with the live path to find added and dropped steps. Finishing a step puts the skill on the profile.
- **Why:** the path stays derived, so a change shows up as a visible difference the user accepts. Trade-off: the user confirms changes by hand.
- **Agent's role:** the agent proposed and built it after I approved moving on to progress.
- **Commits:** `f3c8002`
- **Looking back:**

### D7. LLM suggests goal skills; the manual picker is the fallback

- **When:** day 1
- **Area:** agent feature
- **Context:** the goal is free text, so the user had to know which skills it needs. The feature must also survive a failed LLM call.
- **Options considered:** LLM estimates hours or writes study tips; LLM suggests goal skills from the goal text.
- **Choice:** Claude suggests catalogue skills with a reason each; the user ticks which to add. Output is a Pydantic model, ids outside the catalogue are dropped, and all LLM code is in `llm.py`.
- **Why:** it removes the hardest manual step and nothing depends on it: every failure becomes one `AdvisorError`, shown as a notice above the unchanged manual picker. Trade-off: one blocking call per request.
- **Agent's role:** the agent proposed the scope and built it with a fake LLM transport for tests; I chose Anthropic as the provider.
- **Commits:** `46b9dc4`
- **Looking back:**

### D8. Résumé fills in the create form for review, and is not stored

- **When:** day 1
- **Area:** agent feature
- **Context:** typing in every skill and level is the slowest part of starting a profile.
- **Options considered:** create the profile straight from the résumé; pre-fill the form and let the user review it.
- **Choice:** Claude reads a PDF or pasted text and pre-fills name, experience and catalogue skills with levels; the user checks them and saves. The résumé is read in memory only.
- **Why:** levels are a guess, so a person should confirm them, and a failed call just leaves the normal empty form. Trade-off: one extra screen.
- **Agent's role:** I proposed saving in one go; the agent argued for review first and I agreed.
- **Commits:** `36a9822`
- **Looking back:**

### D9. Optional AI hour estimates, stored, over the distance-based hours

- **When:** day 1
- **Area:** agent feature
- **Context:** distance-based hours (D5) are the same for every learner at the same distance.
- **Options considered:** ask the LLM on every path view; ask once on request and store the answer.
- **Choice:** an "Estimate hours with AI" button stores one estimate and reason per step; steps without one keep the D5 hours.
- **Why:** the path is recomputed on every view, so a call per view would be slow, costly and unstable. Stored estimates keep it fast, and a failed call changes nothing. Trade-off: estimates go stale until asked again.
- **Agent's role:** my idea; the agent pointed out the per-view problem and designed the stored version.
- **Commits:** `36a9822`
- **Looking back:**

---

### D10. Progress inside a step by logging study time

- **When:** day 1
- **Area:** interface
- **Context:** a step can take weeks, and "done or not done" showed nothing in between.
- **Options considered:** log study time per step; an LLM-written checklist of sub-topics per step.
- **Choice:** log minutes against the current step. Each step shows time logged against its estimate, and the weeks are planned from what is left.
- **Why:** no LLM, so it always works, and it suits short sessions. Trade-off: time logged is not proof of learning, so "Mark as done" stays manual.
- **Agent's role:** I asked for progress inside each step; the agent offered both options and built this one.
- **Commits:** `ae4ca68`
- **Looking back:**

### D11. Goal is its own step, and can be read from a job description

- **When:** day 1
- **Area:** interface
- **Context:** creating a profile asked for skills and goal at once, and a goal often starts as a job posting.
- **Options considered:** keep goal fields on the profile; a separate goal step with its own table.
- **Choice:** step 1 is the profile (by hand or from a résumé), step 2 is the goal in a `Goal` table (by hand or drafted by Claude from a pasted job description, with the skills it needs, for review).
- **Why:** each step has one job and one optional AI helper with the same review-then-save pattern. Trade-off: older databases must be recreated, since there are no migrations.
- **Agent's role:** my idea; the agent chose the one-goal-per-profile model and built it.
- **Commits:** `ae4ca68`
- **Looking back:**

---

## Anything else

Optional: known limitations, shortcuts you took because of the five-day window, or what you'd build next.
