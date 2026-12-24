"""StatTrick's own price network, and the blend that prices players.

Boosted trees learn from today's ~2,400 prices only. The network goes to school first: it learns how stats turned into
prices at the end of each past season (about 6,700 player-seasons), then fine-tunes on today's prices. On its own it
is as good as the three tree models together, and because it is wrong about different players, the two combined beat
either one. Every run reports all three on the same held-out players (model_parts_r2_log in data/model_metrics.json).

Small on purpose: two hidden layers in plain numpy, trained in about a second, averaged over a few random starts.
A player's own past prices are never used to price him: see `without` in PriceModel.fit.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

NET_SHARE = 0.4                        # of the final estimate; the trees make up the rest
KNOTS = np.array([-1.5, -0.75, 0.0, 0.75, 1.5])
STARTS, EPOCHS, HIDDEN = 5, 20, (128, 64)
DROP, L2, BATCH = 0.1, 0.5, 128


class Encoder:
    """Each stat becomes its place in the crowd (a normal score), a few hinges so the network can bend the curve
    anywhere, and a flag for "not recorded"."""

    def fit(self, X: pd.DataFrame):
        from sklearn.preprocessing import QuantileTransformer
        self.q = QuantileTransformer(output_distribution="normal", n_quantiles=min(200, len(X))).fit(X.to_numpy(float))
        self.n = X.shape[1]
        self.owner = np.concatenate([np.arange(self.n), np.arange(self.n), np.repeat(np.arange(self.n), len(KNOTS))])
        return self

    def __call__(self, X: pd.DataFrame) -> np.ndarray:
        M = X.to_numpy(float)
        gone = np.isnan(M)
        z = np.nan_to_num(np.clip(self.q.transform(M), -3, 3))
        hinges = 0.7 * np.maximum(z[..., None] - KNOTS, 0) * ~gone[..., None]
        return np.concatenate([z, gone, hinges.reshape(len(z), -1)], axis=1).astype("float32")


class Net:
    """input -> 128 -> 64 -> price, ReLU, Adam with a cosine schedule."""

    def __init__(self, n_in: int, seed: int):
        self.rng = np.random.default_rng(seed)
        sizes = [n_in, *HIDDEN, 1]
        self.p = []
        for a, b in zip(sizes, sizes[1:]):
            lim = np.sqrt(6 / (a + b))
            self.p += [self.rng.uniform(-lim, lim, (a, b)).astype("float32"), np.zeros(b, "float32")]
        self.m, self.v, self.t = [np.zeros_like(p) for p in self.p], [np.zeros_like(p) for p in self.p], 0

    def forward(self, A):
        W1, b1, W2, b2, W3, b3 = self.p
        h1 = np.maximum(A @ W1 + b1, 0)
        h2 = np.maximum(h1 @ W2 + b2, 0)
        return h1, h2, (h2 @ W3 + b3)[:, 0]

    def predict(self, A):
        return self.forward(A)[2]

    def input_gradient(self, A):
        W1, _, W2, _, W3, _ = self.p
        h1, h2, _ = self.forward(A)
        return (((h2 > 0) * W3[:, 0]) @ W2.T * (h1 > 0)) @ W1.T

    def train(self, A, y, epochs: int, rate: float):
        n = len(y)
        for e in range(epochs):
            lr = rate * 0.5 * (1 + np.cos(np.pi * e / epochs)) + 1e-6
            seen = A * (self.rng.random(A.shape, dtype="float32") > DROP) / np.float32(1 - DROP)
            order = self.rng.permutation(n)
            for s in range(0, n, BATCH):
                i = order[s:s + BATCH]
                self._step(seen[i], y[i], lr)
        return self

    def _step(self, A, y, lr):
        W1, _, W2, _, W3, _ = self.p
        h1, h2, out = self.forward(A)
        n = len(y)
        d3 = ((out - y) / n)[:, None].astype("float32")
        d2 = (d3 @ W3.T) * (h2 > 0)
        d1 = (d2 @ W2.T) * (h1 > 0)
        grads = [A.T @ d1 + L2 / n * W1, d1.sum(0), h1.T @ d2 + L2 / n * W2, d2.sum(0), h2.T @ d3 + L2 / n * W3, d3.sum(0)]
        self.t += 1
        fix = lr * np.sqrt(1 - 0.999 ** self.t) / (1 - 0.9 ** self.t)
        for p, g, m, v in zip(self.p, grads, self.m, self.v):
            m += 0.1 * (g - m)
            v += 0.001 * (g * g - v)
            p -= (fix * m / (np.sqrt(v) + 1e-8)).astype("float32")


class PriceNet:
    """The averaged networks. history: (X, y) of past seasons to learn from first, or None."""

    def fit(self, X: pd.DataFrame, y: np.ndarray, history: tuple | None = None):
        y = np.asarray(y, float)
        self.enc = Encoder().fit(X)
        self.mu, self.sd = y.mean(), y.std() or 1.0
        A, t = self.enc(X), ((y - self.mu) / self.sd).astype("float32")
        self.nets = [Net(A.shape[1], seed) for seed in range(STARTS)]
        if history is not None and len(history[1]):
            B, u = self.enc(history[0][X.columns]), ((np.asarray(history[1], float) - self.mu) / self.sd).astype("float32")
        for net in self.nets:
            if history is not None and len(history[1]):
                net.train(B, u, EPOCHS, 1e-3).train(A, t, EPOCHS, 5e-4)
            else:
                net.train(A, t, EPOCHS, 1e-3)
        self.background = A[np.random.default_rng(0).permutation(len(A))[:24]]
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        A = self.enc(X)
        return np.mean([n.predict(A) for n in self.nets], axis=0) * self.sd + self.mu

    def contributions(self, X: pd.DataFrame, steps: int = 8) -> np.ndarray:
        """One column per feature plus the baseline, rows summing to predict(). Expected gradients: walk from typical
        players to this one and add up how much each input moved the price on the way."""
        A = self.enc(X)
        push, base = np.zeros((len(A), self.enc.n)), 0.0
        for net in self.nets:
            base += net.predict(self.background).mean()
            for b in self.background:
                g = sum(net.input_gradient(b + (k + 0.5) / steps * (A - b)) for k in range(steps)) / steps
                np.add.at(push.T, self.enc.owner, (g * (A - b)).T)
        push *= self.sd / (len(self.nets) * len(self.background))
        base = base / len(self.nets) * self.sd + self.mu
        # the walk is taken in steps, so a little is left over: share it out by size
        left = self.predict(X) - base - push.sum(axis=1)
        size = np.abs(push) + 1e-9
        push += size / size.sum(axis=1, keepdims=True) * left[:, None]
        return np.column_stack([push, np.full(len(A), base)])


class PriceModel:
    """Trees and network together: what every price in the app comes from."""

    def fit(self, X: pd.DataFrame, y: np.ndarray, history: dict | None = None, without=()):
        """history: {"X", "y", "pkey"} from valuation_model.past_prices. without: players whose past prices must stay
        out, because this model is about to price them."""
        from src.valuation_model import Blend
        self.trees = Blend().fit(X, y)
        past = None
        if history is not None:
            keep = ~np.isin(history["pkey"], list(without))
            past = (history["X"][keep], history["y"][keep])
        self.net = PriceNet().fit(X, y, past)
        return self

    def predict(self, X):
        return (1 - NET_SHARE) * self.trees.predict(X) + NET_SHARE * self.net.predict(X)

    def contributions(self, X):
        return (1 - NET_SHARE) * self.trees.contributions(X) + NET_SHARE * self.net.contributions(X)

    def gain(self):
        """Split gain exists only for the trees."""
        return self.trees.gain()
