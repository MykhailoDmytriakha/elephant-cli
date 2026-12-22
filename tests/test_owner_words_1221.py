"""The owner's word, 2026-12-21: «it works, but sometimes I have to say all this». A month of live sessions: he asks what is
left instead of reading TODO, repeats «write it down» and «we settled this», and closes every session by hand. He says it in
chat, before any call of el, so the block carries what each word asks for — and no hint may promise that he reads TODO.
"""
import unittest
from pathlib import Path

from elephant import hints, knowledge


def prose(text: str) -> str:
    return " ".join(text.split())


class TheBlockSaysWhatHisWordsAskFor(unittest.TestCase):
    def test_each_word_has_its_action(self):
        block = prose(knowledge.ONBOARDING_BLOCK)
        said = block[block.index("**Его слова — что сделать.**"):block.index("**Работа — пункт за пунктом.**")]
        for word, action in (("«Что осталось»", "`el todo`"), ("«Запиши»", "сразу в дело"),
                             ("«в следующий раз»", "`el readme add context \"rule: …\"`"),
                             ("прежнее правило об этом же", "замени"),
                             ("Прежде чем спросить его", "`grep -ril \"<слово>\" .cases .howto`"), ("«Закрывай»", "«Конец» ниже")):
            self.assertIn(word, said, word)
            self.assertIn(action, said[said.index(word):][:260], f"{word} is followed by what to do")

    def test_the_end_it_points_to_is_below(self):
        block = knowledge.ONBOARDING_BLOCK
        self.assertLess(block.index("«Конец» ниже"), block.index("**Конец — снова `el`.**"))

    def test_no_hint_says_the_owner_reads_todo(self):
        text = Path(hints.__file__).read_text(encoding="utf-8")
        for claim in ("the owner will read", "the owner reads TODO", "where the owner looks"):
            self.assertNotIn(claim, text, "he may never open it: the next session is the reader el can promise")

    def test_the_dose_and_the_rules_say_it_too(self):
        self.assertIn("what his words ask for", prose(knowledge.resolve("onboarding")))
        rules = Path(__file__).resolve().parent.parent / ".cases" / "RULES.md"
        if rules.exists():
            self.assertIn("Слова владельца о деле", rules.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
