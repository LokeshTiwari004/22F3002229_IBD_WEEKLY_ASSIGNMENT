"""PySpark Decision Tree training on MNIST, tuned with CrossValidator.

Adapted from the Databricks Decision Trees notebook:
https://docs.databricks.com/_extras/notebooks/source/decision-trees.html

The original notebook manually sweeps ``maxDepth`` and ``maxBins``. This
version uses ``CrossValidator`` + ``ParamGridBuilder`` to autotune both
hyperparameters, reports the best parameters, retrains the Decision Tree
with them, evaluates on the held-out test set and saves the final
``PipelineModel`` artifact to GCS.

Example Dataproc submission::

    spark-submit main.py \
        --train-path gs://<bucket>/week-9/input/mnist.bz2 \
        --test-path  gs://<bucket>/week-9/input/mnist.t.bz2 \
        --model-output gs://<bucket>/week-9/models/decision_tree_mnist \
        --cv-folds 3
"""

import os
import argparse
from pyspark.ml import Pipeline
from pyspark.ml.classification import DecisionTreeClassificationModel, DecisionTreeClassifier
from pyspark.ml.evaluation import MulticlassClassificationEvaluator
from pyspark.ml.feature import StringIndexer
from pyspark.ml.tuning import CrossValidator, ParamGridBuilder
from pyspark.sql import SparkSession


# Default destination for the trained model artifact (GCS bucket from .env).
_DEFAULT_BUCKET = os.environ.get("BUCKET_NAME", "ibd-3t26-22f3002229")
_DEFAULT_PREFIX = os.environ.get("GCS_PREFIX", "week-9")

DEFAULT_TRAIN_PATH = f"gs://{_DEFAULT_BUCKET}/{_DEFAULT_PREFIX}/input/mnist.bz2"
DEFAULT_TEST_PATH = f"gs://{_DEFAULT_BUCKET}/{_DEFAULT_PREFIX}/input/mnist.t.bz2"
DEFAULT_MODEL_OUTPUT = f"gs://{_DEFAULT_BUCKET}/{_DEFAULT_PREFIX}/models/decision_tree_mnist"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Decision Trees for handwritten digit recognition (MNIST) in PySpark."
    )
    parser.add_argument(
        "--train-path",
        default=DEFAULT_TRAIN_PATH,
        help="Path to the MNIST training dataset in bz2 compressed LibSVM format "
        "(local or gs://).",
    )
    parser.add_argument(
        "--test-path",
        default=DEFAULT_TEST_PATH,
        help="Path to the MNIST test dataset in bz2 compressed LibSVM format "
        "(local or gs://).",
    )
    parser.add_argument(
        "--model-output",
        default=DEFAULT_MODEL_OUTPUT,
        help="Destination for the final trained PipelineModel (gs:// on Dataproc, "
        "or a local directory for smoke tests). Default: %(default)s",
    )
    parser.add_argument(
        "--cv-folds",
        type=int,
        default=3,
        help="Number of folds for CrossValidator. Default: %(default)s",
    )
    parser.add_argument(
        "--parallelism",
        type=int,
        default=2,
        help="Number of models to train in parallel during cross-validation. "
        "Default: %(default)s",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for the train/validation splits. Default: %(default)s",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    spark = (
        SparkSession.builder.appName("DecisionTreesMNIST-CrossValidator")
        .getOrCreate()
    )

    try:
        # 1. Load MNIST training and test datasets in LibSVM format.
        training = spark.read.format("libsvm").load(args.train_path)
        test = spark.read.format("libsvm").load(args.test_path)

        # Cache data for multiple uses (cross-validation reads it repeatedly).
        training.cache()
        test.cache()

        print(
            f"There are {training.count()} training images and {test.count()} test images."
        )
        training.show()

        # 2. Build the ML Pipeline.
        # StringIndexer: annotate the digit labels as categorical values.
        indexer = StringIndexer(inputCol="label", outputCol="indexedLabel")
        # DecisionTreeClassifier: predict "indexedLabel" from "features".
        dtc = DecisionTreeClassifier(labelCol="indexedLabel")
        pipeline = Pipeline(stages=[indexer, dtc])

        # Metric used to rank models: "weightedPrecision" is equivalent to
        # 0-1 accuracy for multiclass problems (as in the original notebook).
        evaluator = MulticlassClassificationEvaluator(
            labelCol="indexedLabel",
            metricName="weightedPrecision",
        )

        # 3. Autotune maxDepth and maxBins with CrossValidator.
        param_grid = (
            ParamGridBuilder()
            .addGrid(dtc.maxDepth, [2, 4, 6, 8])
            .addGrid(dtc.maxBins, [8, 16, 32])
            .build()
        )

        cross_validator = CrossValidator(
            estimator=pipeline,
            estimatorParamMaps=param_grid,
            evaluator=evaluator,
            numFolds=args.cv_folds,
            parallelism=args.parallelism,
            seed=args.seed,
        )

        cv_model = cross_validator.fit(training)

        # 4. Report the best performing parameters.
        best_tree: DecisionTreeClassificationModel = cv_model.bestModel.stages[-1]
        best_max_depth = int(best_tree.getMaxDepth())
        best_max_bins = int(best_tree.getMaxBins())
        best_score = max(float(m) for m in cv_model.avgMetrics)

        print("=" * 60)
        print("CrossValidator results")
        print(f"  best maxDepth : {best_max_depth}")
        print(f"  best maxBins  : {best_max_bins}")
        print(f"  best {evaluator.getMetricName()} : {best_score:.4f}")
        print("=" * 60)
        print(best_tree.toDebugString)

        # Persist the tuning report next to the model artifact.
        metric_rows = [
            (
                int(param_map[dtc.maxDepth]),
                int(param_map[dtc.maxBins]),
                float(metric),
            )
            for param_map, metric in zip(param_grid, cv_model.avgMetrics)
        ]
        metrics_df = spark.createDataFrame(
            metric_rows, ["maxDepth", "maxBins", evaluator.getMetricName()]
        )
        metrics_df.orderBy("maxDepth", "maxBins").show()
        metrics_df.coalesce(1).write.mode("overwrite").option("header", True).csv(
            f"{args.model_output.rstrip('/')}_cv_metrics"
        )

        # 5. Retrain the Decision Tree using the best hyperparameters.
        final_dtc = DecisionTreeClassifier(
            labelCol="indexedLabel",
            maxDepth=best_max_depth,
            maxBins=best_max_bins,
        )
        final_pipeline = Pipeline(stages=[indexer, final_dtc])
        final_model = final_pipeline.fit(training)

        # Evaluate the retrained model on the held-out test set.
        predictions = final_model.transform(test)
        test_score = float(evaluator.evaluate(predictions))
        print(f"Retrained model test {evaluator.getMetricName()}: {test_score:.4f}")

        # 6. Save the final trained PipelineModel artifact (to GCS on Dataproc).
        final_model.write().overwrite().save(args.model_output)
        print(f"Saved final model to {args.model_output}")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
