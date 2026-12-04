---
jupytext:
  formats: md:myst
  text_representation:
    extension: .md
    format_name: myst
kernelspec:
  display_name: Python 3
  language: python
  name: python3
---

# Self-Test: Infrastructure

## Question 1

Match each component of the DraCor system with its role (section 4.2).

```{code-cell} ipython3
:tags: [remove-input]
import sys
sys.path.append("..")
from assessment import DragDropQuiz

quiz = DragDropQuiz()
quiz.create_matching_quiz(
    title="Components of the DraCor system",
    descriptions=[
        "Corpus repositories on GitHub",
        "Metrics Service",
    ],
    options=[
        "Hold the TEI source files under version control",
        "Calculates the network metrics of each play, written in Python",
    ],
    correct_mapping={
        "Corpus repositories on GitHub": "Hold the TEI source files under version control",
        "Metrics Service": "Calculates the network metrics of each play, written in Python",
    },
)
```

## Question 2

Pick any play in any corpus and write a reproducible “record note” with:

- corpus name and corpus ID
- DraCor play ID from the header
- one observation that can be verified

```{code-cell} ipython3
:tags: [remove-input]
import sys
sys.path.append("..")
from assessment import create_answer_box

create_answer_box(
    "record-note",
    rows=6,
    placeholder="Example: Corpus: … | Play ID: … | Tab: … | Observation: …",
)
```

````{admonition} Example answer (for self-check)
:class: tip dropdown
Corpus: Calderón Drama Corpus (CalDraCor, `cal`)
Play ID: `cal000037`
Tab: Network
Observation: The interface constructs edges by co-occurrence within segments.
````

## Exercise 1: Sort the Table

The following code loads the metadata of all plays as a table. Run it, then sort it by word count.

```{code-cell} ipython3
import pandas as pd

print(plays.shape)
```

:::{dropdown} Solution
```python
metadata_df.sort_values(by="wordCountText", ascending=False)
```
:::
