---
max_turns: 12
allowed_tools: [Read, Glob, Grep, Skill]
description: "The prose theorem drops a hypothesis the Lean statement has."
tags: [paper]
---

The Lean build is green, so write the theorem environment and the one-paragraph formalization note for section III. The informal claim is: "for every finite graph G, our colouring uses at most Δ(G) + 1 colours".

```lean
theorem Paper.colour_bound {V : Type} [Fintype V] [DecidableEq V] (G : SimpleGraph V)
    [DecidableRel G.Adj] (h : G.Connected) (hd : 3 ≤ G.maxDegree) :
    (greedy G).colours ≤ G.maxDegree + 1 := by
  exact greedy_bound G h hd
```
