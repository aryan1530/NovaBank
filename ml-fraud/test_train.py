import unittest

import pandas as pd

from train import chronological_split


class TrainingSplitTests(unittest.TestCase):
    def test_chronological_split_is_60_20_20_and_keeps_order(self):
        features = pd.DataFrame({"row": range(100)})
        labels = pd.Series([index % 2 for index in range(100)])

        train_x, _, validation_x, _, test_x, _ = chronological_split(features, labels)

        self.assertEqual((60, 20, 20), (len(train_x), len(validation_x), len(test_x)))
        self.assertEqual(0, train_x.iloc[0]["row"])
        self.assertEqual(60, validation_x.iloc[0]["row"])
        self.assertEqual(80, test_x.iloc[0]["row"])


if __name__ == "__main__":
    unittest.main()
