import json
import shutil
from pathlib import Path

import pandas as pd
from pyspark.ml import Pipeline
from pyspark.ml.classification import RandomForestClassifier
from pyspark.ml.evaluation import BinaryClassificationEvaluator
from pyspark.ml.feature import Imputer, VectorAssembler
from pyspark.ml.functions import vector_to_array
from pyspark.sql import SparkSession, functions as F

from .config import (
    FEATURE_COLUMNS,
    LABEL_COLUMN,
    METRICS_PATH,
    MODEL_PATH,
    RANDOM_FOREST_MAX_BINS,
    RANDOM_FOREST_MAX_DEPTH,
    RANDOM_FOREST_TREES,
    RANDOM_SEED,
    RESULTS_DIR,
    TEST_PREDICTIONS_PATH,
    TRAINING_DATASET_PATH,
)


def chronological_split(pdf):
    pdf = pdf.sort_values("event_time_ms").reset_index(drop=True)
    n = len(pdf)
    train_end = int(n * 0.70)
    valid_end = int(n * 0.85)
    train = pdf.iloc[:train_end].copy()
    valid = pdf.iloc[train_end:valid_end].copy()
    test = pdf.iloc[valid_end:].copy()
    return train, valid, test


def class_weighted(df):
    counts = {int(r["label"]): int(r["count"]) for r in df.groupBy("label").count().collect()}
    if 0 not in counts or 1 not in counts:
        raise ValueError(
            f"Le split d'entraînement doit contenir les deux classes. Comptages observés : {counts}. "
            "Téléchargez une période plus longue ou réexaminez les seuils."
        )
    total = counts[0] + counts[1]
    w0 = total / (2.0 * counts[0])
    w1 = total / (2.0 * counts[1])
    return df.withColumn(
        "classWeight",
        F.when(F.col("label") == 1.0, F.lit(w1)).otherwise(F.lit(w0))
    )


def confusion_metrics(predictions):
    rows = predictions.groupBy("label", "prediction").count().collect()
    counts = {(int(r["label"]), int(r["prediction"])): int(r["count"]) for r in rows}
    tn = counts.get((0, 0), 0)
    fp = counts.get((0, 1), 0)
    fn = counts.get((1, 0), 0)
    tp = counts.get((1, 1), 0)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tn": tn, "fp": fp, "fn": fn, "tp": tp,
        "precision": precision, "recall": recall, "f1_at_0_5": f1
    }


def main():
    if not TRAINING_DATASET_PATH.exists():
        raise FileNotFoundError(f"Dataset introuvable : {TRAINING_DATASET_PATH}. Lancez d'abord src.features.")

    pdf = pd.read_csv(TRAINING_DATASET_PATH)
    required = set(FEATURE_COLUMNS + [LABEL_COLUMN, "event_time_ms", "event_id"])
    missing = required - set(pdf.columns)
    if missing:
        raise ValueError(f"Colonnes manquantes dans le dataset : {sorted(missing)}")
    pdf = pdf.dropna(subset=["label", "event_time_ms"])
    if len(pdf) < 100:
        raise ValueError(f"Dataset trop petit pour une première évaluation fiable : {len(pdf)} exemples.")

    train_pdf, valid_pdf, test_pdf = chronological_split(pdf)
    if min(len(train_pdf), len(valid_pdf), len(test_pdf)) == 0:
        raise ValueError("Un des splits est vide.")

    spark = (
        SparkSession.builder
        .appName("USGS-Aftershock-Forecasting-ML")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    train = spark.createDataFrame(train_pdf)
    valid = spark.createDataFrame(valid_pdf)
    test = spark.createDataFrame(test_pdf)

    test_classes = {int(r["label"]) for r in test.select("label").distinct().collect()}
    if test_classes != {0, 1}:
        raise ValueError(
            f"Le split test doit contenir les deux classes pour calculer les métriques. "
            f"Classes observées : {sorted(test_classes)}. "
            "Téléchargez une période plus longue ou réexaminez les seuils."
        )

    # Vérifier que le train possède les deux classes avant de calculer les poids.
    train_weighted = class_weighted(train)

    imputer = Imputer(
        inputCols=FEATURE_COLUMNS,
        outputCols=[f"{c}_imputed" for c in FEATURE_COLUMNS],
        strategy="median"
    )
    assembler = VectorAssembler(
        inputCols=[f"{c}_imputed" for c in FEATURE_COLUMNS],
        outputCol="features",
        handleInvalid="error"
    )
    classifier = RandomForestClassifier(
        labelCol=LABEL_COLUMN,
        featuresCol="features",
        predictionCol="prediction",
        probabilityCol="probability",
        rawPredictionCol="rawPrediction",
        weightCol="classWeight",
        numTrees=RANDOM_FOREST_TREES,
        maxDepth=RANDOM_FOREST_MAX_DEPTH,
        maxBins=RANDOM_FOREST_MAX_BINS,
        seed=RANDOM_SEED,
        featureSubsetStrategy="auto"
    )

    pipeline = Pipeline(stages=[imputer, assembler, classifier])
    model = pipeline.fit(train_weighted)

    valid_weighted = class_weighted(valid) if set(r["label"] for r in valid.select("label").distinct().collect()) == {0.0, 1.0} else valid
    valid_predictions = model.transform(valid_weighted)
    test_predictions = model.transform(test)

    evaluator_pr = BinaryClassificationEvaluator(
        labelCol=LABEL_COLUMN, rawPredictionCol="rawPrediction", metricName="areaUnderPR"
    )
    evaluator_roc = BinaryClassificationEvaluator(
        labelCol=LABEL_COLUMN, rawPredictionCol="rawPrediction", metricName="areaUnderROC"
    )

    test_with_prob = test_predictions.withColumn(
        "positive_probability", vector_to_array("probability")[1]
    )
    brier = test_with_prob.select(
        F.avg(F.pow(F.col("positive_probability") - F.col(LABEL_COLUMN), 2)).alias("brier")
    ).first()["brier"]

    metrics = confusion_metrics(test_predictions)
    metrics.update({
        "test_pr_auc": float(evaluator_pr.evaluate(test_predictions)),
        "test_roc_auc": float(evaluator_roc.evaluate(test_predictions)),
        "test_brier_score": float(brier),
        "train_rows": len(train_pdf),
        "validation_rows": len(valid_pdf),
        "test_rows": len(test_pdf),
        "dataset_rows": len(pdf),
        "positive_rate_dataset": float(pdf[LABEL_COLUMN].mean()),
        "positive_rate_train": float(train_pdf[LABEL_COLUMN].mean()),
        "positive_rate_test": float(test_pdf[LABEL_COLUMN].mean()),
        "validation_pr_auc": float(evaluator_pr.evaluate(valid_predictions)),
        "definition": {
            "anchor_min_magnitude": 4.0,
            "future_min_magnitude": 2.5,
            "radius_km": 50.0,
            "horizon_hours": 24
        },
        "model": {
            "algorithm": "Spark MLlib RandomForestClassifier",
            "numTrees": RANDOM_FOREST_TREES,
            "maxDepth": RANDOM_FOREST_MAX_DEPTH,
            "seed": RANDOM_SEED
        }
    })

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    if MODEL_PATH.exists():
        shutil.rmtree(MODEL_PATH)
    model.write().overwrite().save(str(MODEL_PATH))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    (
        test_with_prob
        .select("event_id", "event_time", LABEL_COLUMN, "prediction", "positive_probability")
        .orderBy("event_time")
        .toPandas()
        .to_csv(TEST_PREDICTIONS_PATH, index=False)
    )

    print("\n=== Résultats du test chronologique ===")
    print(json.dumps(metrics, indent=2))
    print(f"\nPipelineModel sauvegardé : {MODEL_PATH}")
    print(f"Métriques : {METRICS_PATH}")
    print("Note : le split validation est réservé au contrôle; le test reste la mesure finale.")

    spark.stop()


if __name__ == "__main__":
    main()
