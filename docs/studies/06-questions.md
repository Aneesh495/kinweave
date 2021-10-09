# Question utility with missing responses

An adaptive question order depends on earlier answers. Its value cannot be evaluated by treating the answers it requested as an independent sample. Here each synthetic pair has a frozen set of potential answers. The adaptive and fixed policies consume the same evidence under a three-question ceiling. The primary endpoints are log loss on the verified synthetic class and recorded question burden. The practical improvement threshold is 0.02 average log-loss units.

The ranking computes expected information before asking. A skip can yield less utility than predicted, especially among families missing records. The questionnaire leaves skipped answers neutral and allows correction. In the pilot the adaptive policy asked fewer burden units on average and had lower log loss than fixed order. Its signal reflects the same synthetic distributions used to judge the pipeline and needs confirmation in the frozen larger run.

Question burden is an explicit weight and not a measured human response time. Human review would need consent and an independently assessed usability protocol. [Experiment plan](../EXPERIMENT_PLAN.md), [selection](../../kinweave/inference.py), [comparisons](../../kinweave/evaluate.py).
