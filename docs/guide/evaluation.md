# Evaluating an AI model against the people

`trapper_client.evaluation` scores what a model classified against the approved result of each resource, with no CSV in
between. **Trapper v2 only** (the new API is the one that links an AI classification to its resource).

```python
from trapper_client.evaluation import evaluate_ai

report = evaluate_ai(client, project=1, ai_provider=3)     # or ai_run="..."
print(report)
# 22 resources scored, 20 not predicted by the model, 1 left out without an approved result
# species                          precision  recall    f1  support
# <all>                                 1.00    0.09  0.17       22
# Lynx pardinus                         1.00    0.25  0.40        4
# ...

report.by_species        # a SpeciesScore per label: tp, fp, fn, precision, recall, f1, support
report.matrix            # a pandas DataFrame: the truth in the rows, the model's label in the columns
report.sweep([0.3, 0.5, 0.8])     # the scores at each confidence threshold
report.not_predicted     # the resources with a result that the model did not classify
report.no_truth          # the resources the model classified that have no approved result
```

The tables (`matrix`, `to_dataframe()`) need the `data` extra (`pip install "wildintel-trapper-sdk[data]"`); the rest is
plain Python. To score data you already have, `evaluate(truth, predictions)` takes the observations by resource.

## The criteria

These are decisions, not facts of Trapper. They are kept short on purpose; a different rule is a different report.

1. **The truth is the approved result.** Of each resource, what the project accepted as its classification (by
   consensus or by an expert: that is the project's business). A resource with none is **left out** of the scores and
   listed in `no_truth`. The SDK does no vote of its own.
2. **Resources are paired by resource, and one model at a time.** The AI classification is linked to the resource
   through its final classification. Give `ai_provider` or `ai_run`: the results of two models mixed would give a figure
   that means nothing. If the model has two classifications of a resource (two runs), the latest is used.
   A resource with a result that the model never classified is **not predicted**: it counts as a miss (it is not
   dropped, or recall would look better than it is) and is listed in `not_predicted`.
3. **A resource is scored by the species it has, not by count nor by animal.** For each resource, the *set* of labels of
   the truth against the set of the model: in both is a hit (`tp`), only in the model a false positive (`fp`), only in
   the truth a false negative (`fn`). Without boxes, pairing one animal of the model with one of the people would be a
   guess, and the counts differ even when the species agree. A resource with no observations, or an observation of
   type `blank`, is the label `blank`; `human` and `vehicle` are labels of their own.
4. **Species the model or the project does not have are rows of their own.** One the truth has and the model did not
   give is a false negative. One the model gave and the truth does not have is a false positive, with its own row.
   `normalize` maps the species to a higher rank before comparing, as a function you give:

   ```python
   evaluate_ai(client, 1, ai_provider=3, normalize=lambda name: name.split()[0])   # compare at the genus
   ```
5. **Confidence.** A prediction under `threshold` is no prediction. An observation without a confidence always passes.
   `sweep()` shows how precision and recall move as it rises.

## Reading the matrix

The rows are the truth and the columns the model's label. When a resource has **exactly one** wrong label on each side
(the people said lynx, the model fox) the cell `(lynx, fox)` is counted: there is nothing to guess. When there are more
on one side than on the other, nothing can be paired: each label the model missed goes to the column `<no prediction>`
and each one it added goes to the row `<not in truth>`. The scores of each label (`by_species`) do not depend on this
pairing; they come from the sets.

## What is left out

Scoring by box or by count, a truth other than the approved result (the annotation of one person), and videos.
