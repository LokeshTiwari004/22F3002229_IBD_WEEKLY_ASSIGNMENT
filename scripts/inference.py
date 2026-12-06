"""Run a saved Spark ML model on a test CSV and write the predictions."""

import argparse

from pyspark.ml import PipelineModel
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

        # A CSV is flat: assemble the feature columns the model expects.
        if "features" not in df.columns:
            feature_cols = [c for c in df.columns if c not in {"label", "indexedLabel"}]
            df = VectorAssembler(inputCols=feature_cols, outputCol="features").transform(df)
        if "label" not in df.columns:
            df = df.withColumn("label", F.lit(0.0))

        predictions = model.transform(df)

        # Map the indexed prediction back to the original digit label.
        labels = model.stages[0].labels
        label_map = F.create_map(
            [F.lit(v) for i, label in enumerate(labels) for v in (i, label)]
        )
        predictions = predictions.withColumn(
            "predictedLabel",
            F.element_at(label_map, F.col("prediction").cast("int")),
        )

        output = predictions.select("predictedLabel", "prediction")
        output.show()
        output.coalesce(1).write.mode("overwrite").option("header", True).csv(
            args.output_path
        )
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
