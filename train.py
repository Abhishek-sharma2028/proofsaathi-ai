"""Export our tiny supervised model so production inference needs no SciPy."""

import json
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from engine import TYPES

x, y = zip(*[(s, k) for k, v in TYPES.items() for s in v])
tf = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
model = LinearSVC(random_state=1).fit(tf.fit_transform(x), y)
with open("model.json", "w") as out:
    json.dump(
        [
            model.classes_.tolist(),
            model.intercept_.tolist(),
            {k: [tf.idf_[i], *model.coef_[:, i]] for k, i in tf.vocabulary_.items()},
        ],
        out,
    )
