import numpy as np


class SoftVoteEnsemble:
    """Average of the calibrated probabilities of several fitted models (soft voting)."""
    def __init__(self, members):
        self.members = list(members)

    def predict_proba(self, X):
        p = np.mean([m.predict_proba(X)[:, 1] for m in self.members], axis=0)
        return np.column_stack([1 - p, p])
