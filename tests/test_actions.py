import unittest

from freefall_omarchy.actions import ActionError, parse_action


class ParseActionTests(unittest.TestCase):
    def test_parses_valid_type_and_scroll(self):
        self.assertEqual(parse_action('{"action":"type","text":"hello"}').arguments, {"text": "hello"})
        self.assertEqual(
            parse_action('{"action":"scroll","direction":"down","amount":4,"x":10,"y":20}').arguments,
            {"direction": "down", "amount": 4, "x": 10, "y": 20},
        )

    def test_rejects_shell_and_unknown_actions(self):
        with self.assertRaises(ActionError):
            parse_action('{"action":"shell","command":"rm -rf /"}')
        with self.assertRaises(ActionError):
            parse_action("not json")

    def test_rejects_invalid_coordinates_and_limits(self):
        for content in (
            '{"action":"click","x":-1,"y":3}',
            '{"action":"click","x":true,"y":3}',
            '{"action":"type","text":"' + ("x" * 2001) + '"}',
            '{"action":"scroll","direction":"up","amount":21}',
            '{"action":"scroll","direction":[]}',
        ):
            with self.subTest(content=content[:60]), self.assertRaises(ActionError):
                parse_action(content)


if __name__ == "__main__":
    unittest.main()
