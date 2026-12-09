---
title: ignored front matter
---
<!-- a comment the draft drops -->
# Decay of a *driven* oscillator

## Abstract

We measure the decay rate $\gamma = 0.12$ [C-0001] of a driven oscillator.

## Introduction

Damping is *weak*, the drive is **strong**, and `x_0` is fixed.
See [the notes](https://example.org/notes?a=1#top) or <https://example.org/data>.
Earlier work [@smith2020; @doe2021] and [@smith2020, p. 3] set the scale,
at 20 °C ± 0.5 and λ ≈ 3 µm — “roughly”.
A line ends with a hard break\
and continues here.

### Model

$$
x(t) = A e^{-\gamma t}
$$

$$
E = \tfrac{1}{2} k A^2
$$ {#eq:energy}

$$
\begin{align}
F &= -k x \label{eq:pair} \\
p &= m v
\end{align}
$$

From @eq:energy and @eq:pair the decay in @fig:decay follows; @tab:params lists values.

#### Steps

- Prepare the oscillator.
  - Clamp the frame.
  - Zero the sensor.

  The clamp must be tight.
- Record the trace.

3. Fit the envelope.
4. Report $\gamma$.

> Measure twice, fit once.

| Parameter | Value |
|:----------|------:|
| $k$ | 2.0 |
| $m$ | 0.5 |

Table: Oscillator parameters. {#tab:params}

![Decay of x.](../figures/decay.pdf){#fig:decay}

```latex
\newcommand{\decay}{\gamma}
```

```python
gamma = 0.12  # per second
```

!include sections/methods.md
