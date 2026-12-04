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

# Self-Test: API

## Question 1

```{code-cell} ipython3
:tags: [remove-input]
from jupyterquiz import display_quiz

q1 = [{
  "question": "In the DraCor context, what does the API primarily do?",
  "type": "multiple_choice",
  "answers": [
    {"answer": "It is the documentation website", "correct": False,
     "feedback": "Not quite. That is the Swagger UI documentation *about* the API."},
    {"answer": "It is the programmatic interface that returns data", "correct": True,
     "feedback": "Correct. The API is the data and service interface."}
  ]
}]

display_quiz(q1, max_width=1000)
```

## Question 2

```{code-cell} ipython3
:tags: [remove-input]
from jupyterquiz import display_quiz

q2 = [{
  "question": "Which format does the API return by default?",
  "type": "multiple_choice",
  "answers": [
    {"answer": "JSON", "correct": True, "feedback": "Correct."},
    {"answer": "TEI/XML", "correct": False, "feedback": "Only on the TEI endpoint."}
  ]
}]

display_quiz(q2, max_width=1000)
```

## Exercise 1: From Front-end URL to Metadata

The following code turns a front-end URL into an API URL and prints some metadata of the play. Run it. Then find another play in the [German Shakespeare Drama Corpus](https://dracor.org/gersh) in the front-end, paste its URL and run the cell again.

```{code-cell} ipython3
import requests

frontend_url = "https://dracor.org/gersh/was-ihr-wollt"

corpusname, playname = frontend_url.replace("https://dracor.org/", "").split("/")
api_url = f"https://dracor.org/api/v1/corpora/{corpusname}/plays/{playname}"

response = requests.get(api_url, timeout=60)
if response.status_code == 200:
    play = response.json()
    print(play["title"], play["yearNormalized"], len(play["characters"]), "characters")
else:
    print(f"Request failed with status code: {response.status_code}")
```

Now change one letter in the play name and run the cell again. Which status code do you get, and why?

## Exercise 2: All Plays as a Table

The following code loads the metadata of all plays in the German Shakespeare Drama Corpus as a table. Run it, then sort it by year.

```{code-cell} ipython3
import pandas as pd

plays = pd.json_normalize(requests.get("https://dracor.org/api/v1/corpora/gersh").json()["plays"])
print(plays.shape)
```
