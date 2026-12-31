"""Lightweight model identifiers shared by training and inference modules."""

CLASS_NAMES = {0: "potentially_fake", 1: "potentially_real"}
MODEL_NAMES = {
    "logistic_regression": "Logistic Regression",
    "multinomial_naive_bayes": "Multinomial Naive Bayes",
    "linear_svm_calibrated": "Calibrated Linear SVM",
}
