"""Distributed average consensus over an overlay graph (Olfati-Saber et al.).

Agents exchange local estimates x_i of the per-resource load vectors through
the MQTT broker and apply
    x_i <- x_i + sum_{j in N(i)} w_ij (x_j - x_i),
with Metropolis weights w_ij = 1 / (1 + max(deg_i, deg_j)), which are
symmetric and doubly stochastic, hence converge to the exact average on a
connected graph.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import networkx as nx
import numpy as np
import scipy.sparse as sp


def make_overlay(n: int, degree: int = 4, rewire: float = 0.1, seed: int = 0) -> nx.Graph:
    """Connected small-world overlay among agents (neighbour relation of the consensus)."""
    if n <= degree + 1:
        return nx.complete_graph(n)
    return nx.connected_watts_strogatz_graph(n, degree, rewire, tries=200, seed=seed)


class ConsensusAlgorithm(ABC):
    """Strategy-pattern interface for the agreement step."""

    @abstractmethod
    def weights(self, graph: nx.Graph) -> dict[int, dict[int, float]]:
        """Mixing weights {i: {j: w_ij}} including the self weight w_ii."""

    @abstractmethod
    def local_update(self, x_i: np.ndarray, nbr: dict[int, np.ndarray], w_i: dict[int, float], i: int) -> np.ndarray:
        """One agent-side update using the latest received neighbour estimates."""

    def run(self, x0: np.ndarray, graph: nx.Graph, rounds: int) -> tuple[np.ndarray, list[float]]:
        """Synchronous reference implementation (matrix form). Returns states and error trace."""
        w = self.weights(graph)
        n = x0.shape[0]
        rows, cols, vals = [], [], []
        for i, row in w.items():
            for j, v in row.items():
                rows.append(i); cols.append(j); vals.append(v)
        W = sp.csr_matrix((vals, (rows, cols)), shape=(n, n))
        x = x0.astype(float).copy()
        mean = x0.mean(axis=0)
        trace = [float(np.abs(x - mean).max())]
        for _ in range(rounds):
            x = W @ x
            trace.append(float(np.abs(x - mean).max()))
        return x, trace


class AverageConsensus(ConsensusAlgorithm):
    def weights(self, graph: nx.Graph) -> dict[int, dict[int, float]]:
        deg = dict(graph.degree())
        out: dict[int, dict[int, float]] = {}
        for i in graph.nodes:
            row = {}
            for j in graph.neighbors(i):
                row[j] = 1.0 / (1.0 + max(deg[i], deg[j]))
            row[i] = 1.0 - sum(row.values())
            out[i] = row
        return out

    def local_update(self, x_i, nbr, w_i, i):
        new = w_i[i] * x_i
        for j, xj in nbr.items():
            new = new + w_i[j] * xj
        return new


def rounds_to_tolerance(trace: list[float], tol: float) -> int:
    for k, e in enumerate(trace):
        if e <= tol:
            return k
    return len(trace)
