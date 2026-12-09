"""The owner's word, 2026-12-09: he names places by voice — «look in el cases», «in people», «in someday», «look in howto
how it is done» — before the agent has run el, and el never hears him. The block in the agent's instruction file is the
only thing the agent holds at that moment, so it carries the address of each word and what to do there.
"""
import unittest
from pathlib import Path

from elephant import knowledge


def prose(text: str) -> str:
    return " ".join(text.split())  # read as prose: a phrase may wrap


class TheBlockNamesThePlaces(unittest.TestCase):
    def test_each_spoken_word_has_its_address(self):
        block = prose(knowledge.ONBOARDING_BLOCK)
        for word, address in (("«el cases»", "`.cases/`"), ("«people»", "`.cases/people/`"),
                              ("«howto»", "`.howto/`"), ("«someday»", "`.someday/`")):
            self.assertIn(f"{word}", block, word)
            line = block[block.index(word):]
            self.assertIn(address, line[:120], f"{word} is followed by its address {address}")

    def test_the_words_are_read_as_dictated(self):
        block = prose(knowledge.ONBOARDING_BLOCK)
        self.assertIn("в любом написании распознавания", block, "the owner dictates: «хау ту» is howto too")

    def test_look_in_howto_means_follow_the_recipe(self):
        block = prose(knowledge.ONBOARDING_BLOCK)
        self.assertIn("«Посмотри в howto, как это делается» — открой рецепт и иди по нему", block)

    def test_the_places_come_before_the_work(self):
        block = knowledge.ONBOARDING_BLOCK
        self.assertLess(block.index("**Места — словами владельца.**"), block.index("**Работа — пункт за пунктом.**"),
                        "the owner speaks from the first turn: the words are read before the rhythm of work")

    def test_the_dose_and_the_rules_say_it_too(self):
        self.assertIn("the owner's place words", prose(knowledge.resolve("onboarding")))
        rules = Path(__file__).resolve().parent.parent / ".cases" / "RULES.md"
        if rules.exists():
            self.assertIn("Слова владельца о местах", rules.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
