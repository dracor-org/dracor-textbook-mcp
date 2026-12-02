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

# Self-Test: Corpus Building in DraCor

````{admonition} Note
:class: note
This assessment helps you check your understanding of the chapter *Corpus Building in DraCor*.

- There is no grading and nothing is stored.
- Read the feedback for each option carefully, even if you answered correctly.

Estimated time: 10–20 minutes.
````

## Exercise 1: Imported and In-House Corpora

Determine if a corpus has been imported, built in-house, or follows a mixed approach as of 2026.

```{code-cell} ipython3
:tags: [remove-input]
from jupyterquiz import display_quiz

q1 = [
  {
    "question": "French Drama Corpus",
    "type": "multiple_choice",
    "answers": [
      {"answer": "imported", "correct": True, "feedback": "Correct!"},
      {"answer": "in-house", "correct": False,  "feedback": "Incorrect."},
      {"answer": "mixed", "correct": False, "feedback": "Incorrect."}
    ]
  }
]

display_quiz(q1, max_width=1000)
```

```{code-cell} ipython3
:tags: [remove-input]
from jupyterquiz import display_quiz

q2 = [
  {
    "question": "Polish Drama Corpus",
    "type": "multiple_choice",
    "answers": [
      {"answer": "imported", "correct": False, "feedback": "Incorrect."},
      {"answer": "in-house", "correct": True,  "feedback": "Correct!"},
      {"answer": "mixed", "correct": False, "feedback": "Incorrect."}
    ]
  }
]

display_quiz(q2, max_width=1000)
```

## Exercise 2: Selection Criteria in Corpus Building

Assign the corpus building criteria to the DraCor corpora. Select the **primary selection criterion** for each corpus. You may select up to two primary selection criteria per corpus.

```{code-cell} ipython3
:tags: [remove-input]
from jupyterquiz import display_quiz

q1 = [
  {
    "question": "Polish Drama Corpus",
    "type": "many_choice",
    "answers": [
      {"answer": "language focus", "correct": True, "feedback": "Correct!"},
      {"answer": "period focus", "correct": False,  "feedback": "Incorrect."},
      {"answer": "region focus", "correct": False, "feedback": "Incorrect."},
      {"answer": "author focus", "correct": False, "feedback": "Incorrect."}
    ]
  }
]

display_quiz(q1, max_width=1000)
```
