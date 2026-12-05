# ForgeryLens — Authorship and AI-Assistance Disclosure

AI341 Deep Neural Networks · Ghulam Ishaq Khan Institute

## Authors

| Name | Registration number | Individual contribution |
| --- | --- | --- |
| Mohsin Saeed | 2024307 | Coordinated the project, proposed the idea, and chose the model architecture. |
| Hamza Sami | 2024212 | Ran the experiments and recorded the results. |
| M. Taha | 2024475 | Prepared the documentation and performed quality assurance. |

## AI-assistance disclosure

OpenAI Codex assisted with implementing the ForgeryLens prototype, running and analyzing documented experiments, building and testing the Reference Studio demonstration, and drafting technical documentation. The project’s phase reports and experiment records document that involvement. This disclosure covers both engineering and writing assistance.

Anthropic's Claude Code later assisted with the Phase 5 verification in the [audit and fix plan](AUDIT_AND_FIX_PLAN.md): checking private artifacts, reproducibility fixes, the five-fold baselines and the full-cohort TruFor run. It also assisted with the Phase 6 follow-ups (the dense mask-supervised detector, the TruFor ensemble, and the stride and int8 latency studies), the [project guide](GUIDE.md), and updates to the documentation, course report and studio. Its commits are marked with a `Co-Authored-By` line.

## Evidence for the submission

- The [Phase H research report](https://github.com/marbo786/DL_Project/blob/3cc83b8a7bf5588c46981d2589f70b7203f49c41/docs/FINAL_RESEARCH_REPORT.md) records the experiments, findings, and AI assistance for the merged research release.
- The [experiment summary](https://github.com/marbo786/DL_Project/blob/3cc83b8a7bf5588c46981d2589f70b7203f49c41/docs/EXPERIMENT_SUMMARY.md) links the phase evidence. The [presentation outline](https://github.com/marbo786/DL_Project/blob/3cc83b8a7bf5588c46981d2589f70b7203f49c41/docs/PRESENTATION_OUTLINE.md) records the course disclosure guidance available to the project.
- The submission should describe the application as a research prototype for inspecting visible document changes. The latest project handoff records fresh shifted evaluation as pending. The full-cohort TruFor comparison is now complete for the receipt splits, and the Phase 6 follow-ups are recorded; see the [follow-up results](NEXT_EXPERIMENTS.md#where-phase-5-and-6-leave-the-project).
