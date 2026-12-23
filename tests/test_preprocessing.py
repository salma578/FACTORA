import unittest

import pandas as pd

from backend.preprocessing import (
    _collapse_exact_duplicates,
    _find_near_duplicate_groups,
    combine_article_text,
    make_tfidf_pipeline,
    split_grouped,
    tokenize_classical_text,
)


class TextPreprocessingTests(unittest.TestCase):
    def test_removes_markup_and_leading_wire_attribution(self):
        combined = combine_article_text(
            "Headline",
            "<p>WASHINGTON (Reuters) - The report is not confirmed.</p>",
        )
        self.assertEqual(combined, "Headline\nThe report is not confirmed.")
        self.assertNotIn("Reuters", combined)

    def test_classical_tokens_preserve_negation(self):
        tokens = tokenize_classical_text("This is not false; no claim is certain.")
        self.assertIn("not", tokens)
        self.assertIn("no", tokens)

    def test_wire_source_mentions_are_removed_without_losing_negation(self):
        combined = combine_article_text(
            "Headline",
            "According to Reuters and the Associated Press, this claim is not verified.",
        )
        self.assertEqual(combined, "Headline\nthis claim is not verified.")
        self.assertNotIn("Reuters", combined)
        self.assertNotIn("Associated Press", combined)
        self.assertIn("not", tokenize_classical_text(combined))

    def test_exact_conflicting_labels_are_removed(self):
        articles = pd.DataFrame(
            [
                {
                    "record_id": "fake-row",
                    "headline": "Same story",
                    "bert_text": "Same story repeated report",
                    "_dedup_key": "same story repeated report",
                    "_source_file": "Fake.csv",
                    "_source_row": 0,
                    "label": 0,
                },
                {
                    "record_id": "real-row",
                    "headline": "Same story",
                    "bert_text": "Same story repeated report",
                    "_dedup_key": "same story repeated report",
                    "_source_file": "True.csv",
                    "_source_row": 0,
                    "label": 1,
                },
            ]
        )
        cleaned, stats, audit = _collapse_exact_duplicates(articles)
        self.assertTrue(cleaned.empty)
        self.assertEqual(stats["exact_conflict_groups"], 1)
        self.assertEqual(stats["exact_conflict_rows_removed"], 2)
        self.assertEqual(len(audit), 2)

    def test_near_duplicate_group_is_collapsed(self):
        words = [f"reportingword{index}" for index in range(120)]
        changed_words = list(words)
        changed_words[70] = "changedreportingword"
        articles = pd.DataFrame(
            [
                {
                    "record_id": f"row-{index}",
                    "headline": f"Report {index}",
                    "bert_text": " ".join(text_words),
                    "_dedup_key": " ".join(text_words),
                    "_source_file": "Fake.csv",
                    "_source_row": index,
                    "label": 0,
                }
                for index, text_words in enumerate((words, changed_words))
            ]
        )
        retained, stats, _ = _find_near_duplicate_groups(articles)
        self.assertEqual(len(retained), 1)
        self.assertEqual(stats["near_duplicate_rows_removed"], 1)
        self.assertEqual(retained["group_id"].nunique(), 1)

    def test_conflicting_near_duplicate_labels_are_excluded(self):
        words = [f"reportingword{index}" for index in range(120)]
        changed_words = list(words)
        changed_words[70] = "changedreportingword"
        articles = pd.DataFrame(
            [
                {
                    "record_id": f"row-{index}",
                    "headline": f"Report {index}",
                    "bert_text": " ".join(text_words),
                    "_dedup_key": " ".join(text_words),
                    "_source_file": source_file,
                    "_source_row": index,
                    "label": label,
                }
                for index, (text_words, source_file, label) in enumerate(
                    (
                        (words, "Fake.csv", 0),
                        (changed_words, "True.csv", 1),
                    )
                )
            ]
        )
        retained, stats, audit = _find_near_duplicate_groups(articles)
        self.assertTrue(retained.empty)
        self.assertEqual(stats["conflicting_near_duplicate_groups"], 1)
        self.assertEqual(stats["conflicting_near_duplicate_rows_removed"], 2)
        self.assertEqual(len(audit), 2)

    def test_grouped_split_keeps_groups_disjoint(self):
        articles = pd.DataFrame(
            {
                "label": [label for label in (0, 1) for _ in range(100)],
                "group_id": [f"group-{index}" for index in range(200)],
            }
        )
        splits = split_grouped(articles, random_state=42)
        group_sets = {
            name: set(frame["group_id"]) for name, frame in splits.items()
        }
        self.assertFalse(group_sets["train"] & group_sets["validation"])
        self.assertFalse(group_sets["train"] & group_sets["test"])
        self.assertFalse(group_sets["validation"] & group_sets["test"])
        for frame in splits.values():
            self.assertEqual(set(frame["label"]), {0, 1})

    def test_tfidf_is_unigram_bigram_and_does_not_remove_negation(self):
        pipeline = make_tfidf_pipeline()
        pipeline.fit(
            [
                "the claim is not verified common",
                "this report is not verified common",
            ]
        )
        vocabulary = pipeline.named_steps["tfidf"].vocabulary_
        self.assertIn("not", vocabulary)
        self.assertIn("not verified", vocabulary)
        self.assertEqual(pipeline.named_steps["tfidf"].ngram_range, (1, 2))
        transformed = pipeline.transform(["not verified common"])
        self.assertEqual(transformed.shape[0], 1)


if __name__ == "__main__":
    unittest.main()
