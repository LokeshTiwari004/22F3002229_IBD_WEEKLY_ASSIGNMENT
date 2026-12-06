"""Run a saved Spark ML model on a test CSV and write the predictions."""

import argparse

from pyspark.ml import PipelineModel
from pyspark.ml.evaluation import MulticlassClassificationEvaluator
from pyspark.ml.feature import VectorAssembler
from pyspark.sql import SparkSession
from pyspark.sql import functions as F


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Decision tree inference.")
    parser.add_argument("--model-path", required=True, help="Saved PipelineModel (gs:// or local).")
    parser.add_argument("--test-csv", required=True, help="Test CSV (gs:// or local, .csv/.bz2).")
    parser.add_argument("--output-path", required=True, help="Where to write predictions.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    spark = SparkSession.builder.appName("decision-tree-inference").getOrCreate()

    try:
        model = PipelineModel.load(args.model_path)
        df = (
            spark.read.option("header", True)
            .option("inferSchema", True)
            .csv(args.test_csv)
        )
        has_label = "label" in df.columns

        # A CSV is flat: assemble the feature columns the model expects.
        if "features" not in df.columns:
            feature_cols = [c for c in df.columns if c not in {"label", "indexedLabel"}]
            df = VectorAssembler(inputCols=feature_cols, outputCol="features").transform(df)
        if not has_label:
            df = df.withColumn("label", F.lit(0.0))

        predictions = model.transform(df)

        # Decode the class index back to the original digit. The mapping lives
        # in the saved model's StringIndexer stage; it is not written out.
        labels = model.stages[0].labels
        label_map = F.create_map(
            [F.lit(v) for i, label in enumerate(labels) for v in (i, label)]
        )
        predictions = predictions.withColumn(
            "predictedLabel",
            F.element_at(label_map, F.col("prediction").cast("int")),
        )

        output = predictions.select(
            *(["label"] if has_label else []), "predictedLabel"
        )
        output.show()
        output.coalesce(1).write.mode("overwrite").option("header", True).csv(
            args.output_path
        )

        if has_label:
            score = MulticlassClassificationEvaluator(
                labelCol="indexedLabel", metricName="weightedPrecision"
            ).evaluate(predictions)
            print(f"weightedPrecision: {score:.4f}")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
