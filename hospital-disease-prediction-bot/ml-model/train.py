"""Train and compare Random Forest, Decision Tree and Naive Bayes (plan 4.2 - 4.6).

Usage:
    python train.py --dataset gretelai/symptom_to_diagnosis
    python train.py --dataset notlath/eng_dataset --text-col <col> --label-col <col>

Works with Hugging Face datasets that hold natural-language symptom descriptions
and a disease label (e.g. gretelai/symptom_to_diagnosis: input_text / output_text).
INSPECT THE DATASET FIRST (licence, size, synthetic vs real) and record it in
datasets/DATASET_SOURCES.md; this script writes datasets/dataset_info.json to help.

Outputs
  datasets/raw_dataset.csv, datasets/cleaned_dataset.csv, datasets/dataset_info.json
  reports/model_comparison.csv, reports/classification_report.txt,
  reports/confusion_matrix.png, reports/class_distribution.png
  trained-models/disease_model.joblib
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix,
                             precision_recall_fscore_support)
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

HERE = Path(__file__).parent
TEXT_CANDIDATES = ['input_text', 'text', 'symptoms', 'description', 'Symptoms']
LABEL_CANDIDATES = ['output_text', 'label', 'diagnosis', 'disease', 'Disease', 'prognosis']


def pick(df, given, candidates, what):
    if given:
        return given
    for c in candidates:
        if c in df.columns:
            return c
    raise SystemExit(f"Could not detect the {what} column in {list(df.columns)}. Pass --{what}-col.")


def load_hf(name):
    from datasets import load_dataset, load_dataset_builder
    ds = load_dataset(name)
    df = pd.concat([ds[s].to_pandas() for s in ds.keys()], ignore_index=True)
    info = load_dataset_builder(name).info
    meta = {'dataset': name, 'url': f'https://huggingface.co/datasets/{name}',
            'licence': info.license or 'NOT STATED - check the dataset card',
            'description': (info.description or '')[:500], 'splits': list(ds.keys())}
    return df, meta


def clean(df, text_col, label_col):
    df = df[[text_col, label_col]].rename(columns={text_col: 'text', label_col: 'label'})
    df = df.dropna()
    df['text'] = df['text'].astype(str).str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    df['label'] = df['label'].astype(str).str.strip()
    df = df[df['text'] != ''].drop_duplicates()                     # remove duplicate records
    conflicts = df.groupby('text')['label'].nunique()               # same text, different labels
    df = df[~df['text'].isin(conflicts[conflicts > 1].index)]
    counts = df['label'].value_counts()
    return df[df['label'].isin(counts[counts >= 5].index)].reset_index(drop=True)  # need >=5 for 3-way split


def models(seed):
    tfidf = lambda: TfidfVectorizer(ngram_range=(1, 2), stop_words='english', sublinear_tf=True)
    return {
        'Random Forest': Pipeline([('tfidf', tfidf()), ('clf', RandomForestClassifier(
            n_estimators=300, class_weight='balanced', random_state=seed, n_jobs=-1))]),
        'Decision Tree': Pipeline([('tfidf', tfidf()), ('clf', DecisionTreeClassifier(
            class_weight='balanced', random_state=seed))]),
        'Naive Bayes': Pipeline([('tfidf', tfidf()), ('clf', MultinomialNB(alpha=0.1))]),
    }


def scores(y_true, y_pred):
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, average='macro', zero_division=0)
    return {'accuracy': accuracy_score(y_true, y_pred), 'precision_macro': p, 'recall_macro': r, 'f1_macro': f}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dataset', default='gretelai/symptom_to_diagnosis')
    ap.add_argument('--text-col'); ap.add_argument('--label-col')
    ap.add_argument('--version', default='1.0'); ap.add_argument('--seed', type=int, default=42)
    a = ap.parse_args()

    for d in ('datasets', 'reports', 'trained-models'):
        (HERE / d).mkdir(exist_ok=True)

    raw, meta = load_hf(a.dataset)
    raw.to_csv(HERE / 'datasets' / 'raw_dataset.csv', index=False)
    df = clean(raw, pick(raw, a.text_col, TEXT_CANDIDATES, 'text'), pick(raw, a.label_col, LABEL_CANDIDATES, 'label'))
    df.to_csv(HERE / 'datasets' / 'cleaned_dataset.csv', index=False)
    meta.update(raw_records=len(raw), cleaned_records=len(df), classes=int(df['label'].nunique()),
                class_counts=df['label'].value_counts().to_dict(),
                TODO='Record: synthetic vs real data, collection method, limitations (plan 4.1)')
    (HERE / 'datasets' / 'dataset_info.json').write_text(json.dumps(meta, indent=2))
    print(f"Records: raw={len(raw)} cleaned={len(df)} classes={df['label'].nunique()}")

    # EDA: class distribution (plan 4.3)
    plt.figure(figsize=(8, max(4, 0.25 * df['label'].nunique())))
    df['label'].value_counts().plot.barh(); plt.title('Disease class distribution'); plt.tight_layout()
    plt.savefig(HERE / 'reports' / 'class_distribution.png', dpi=130); plt.close()

    # Split BEFORE fitting anything (no leakage): 70 / 15 / 15, stratified.
    X_tr, X_tmp, y_tr, y_tmp = train_test_split(df['text'], df['label'], test_size=0.30,
                                                stratify=df['label'], random_state=a.seed)
    X_val, X_te, y_val, y_te = train_test_split(X_tmp, y_tmp, test_size=0.50, stratify=y_tmp, random_state=a.seed)

    rows, fitted = [], {}
    for name, pipe in models(a.seed).items():
        pipe.fit(X_tr, y_tr)
        fitted[name] = pipe
        rows.append({'model': name, **scores(y_val, pipe.predict(X_val))})
    comp = pd.DataFrame(rows).sort_values(['recall_macro', 'f1_macro'], ascending=False)  # recall first (plan 4.5)
    comp.to_csv(HERE / 'reports' / 'model_comparison.csv', index=False)
    print(comp.to_string(index=False))

    best_name = comp.iloc[0]['model']
    best = fitted[best_name]
    pred = best.predict(X_te)                       # touched once, for the final report
    test = scores(y_te, pred)
    report = classification_report(y_te, pred, zero_division=0)
    (HERE / 'reports' / 'classification_report.txt').write_text(
        f"Selected model: {best_name}\nTest metrics: {json.dumps(test, indent=2)}\n\n{report}")

    labels = sorted(df['label'].unique())
    cm = confusion_matrix(y_te, pred, labels=labels)
    plt.figure(figsize=(max(6, 0.5 * len(labels)),) * 2)
    sns.heatmap(cm, annot=len(labels) <= 15, fmt='d', cmap='Blues', xticklabels=labels, yticklabels=labels)
    plt.xlabel('Predicted'); plt.ylabel('Actual'); plt.title(f'Confusion matrix - {best_name} (test set)')
    plt.tight_layout(); plt.savefig(HERE / 'reports' / 'confusion_matrix.png', dpi=130); plt.close()

    joblib.dump({'pipeline': best, 'version': a.version, 'model_name': best_name, 'labels': labels,
                 'dataset': a.dataset, 'test_metrics': test,
                 'trained_at': datetime.now(timezone.utc).isoformat()},
                HERE / 'trained-models' / 'disease_model.joblib')
    print(f"Selected {best_name}; test metrics: {test}\nSaved trained-models/disease_model.joblib")


if __name__ == '__main__':
    main()
