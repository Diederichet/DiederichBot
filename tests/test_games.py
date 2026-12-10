import unittest

from diederich.games import QUESTIONS, matches_author, roll_dice, select_question


class GamesTests(unittest.TestCase):
    def test_author_matches_words_and_full_name(self):
        self.assertTrue(matches_author("  WALTER white! ", "Walter White"))
        self.assertTrue(matches_author("Saul", "Saul Goodman"))
        self.assertFalse(matches_author("whiteness", "Walter White"))
        self.assertFalse(matches_author("", "Walter White"))

    def test_dice_notation(self):
        rolls, modifier = roll_dice(" 2D6-2 ")
        self.assertEqual(len(rolls), 2)
        self.assertTrue(all(1 <= roll <= 6 for roll in rolls))
        self.assertEqual(modifier, -2)
        for invalid in ("0d6", "d1", "21d6", "2d6evil", "d10000"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                roll_dice(invalid)

    def test_each_trivia_filter_has_distinct_choices_and_replays(self):
        for question in QUESTIONS:
            self.assertEqual(len({question.answer, *question.distractors}), 4)
            self.assertTrue(all(len(choice) <= 80 for choice in question.distractors))
        for category in ("science", "culture", "geography"):
            for difficulty in ("easy", "hard"):
                first = select_question(category, difficulty)
                second = select_question(category, difficulty, first)
                self.assertNotEqual(first, second)
                self.assertEqual(
                    (second.category, second.difficulty), (category, difficulty)
                )
