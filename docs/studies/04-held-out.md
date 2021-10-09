# Training and whole-family holdout

Random pair splits can assign nearly identical examples involving the same people or ancestors to different partitions. In this study family components, each with anonymous generated identities, are the unit of assignment. No ancestor from an authored component appears in another component. Sampling 80 pairs per family gives multiple related outcomes, so grouped uncertainty uses family blocks.

A single 24-unit hidden layer fits from three independent random starts per feature set. Momentum, model parameters, random-number state and completed epochs are stored in an atomic checkpoint. Scaling uses the training components. Calibration searches a temperature grid on the validation components. The held-out set enters after checkpoint selection. The verifier replays the saved network with scalar arithmetic and separately checks scoring.

Repeated seeds characterize fitting variability across the same simulated data. They do not give nine independent estimates of performance in the population. The data generator uses a deliberately bounded structure and reweights classes before selecting pairs. An independently verified corpus might require a different structural model and abstention policy. [Frozen protocol](../EXPERIMENT_PLAN.md), [fit source](../../kinweave/learn.py), [replay](../../kinweave/verify.py).
