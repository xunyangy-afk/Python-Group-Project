import unittest

from dashboard_evidence import focus_filing_date, news_sections, source_preview


class EvidenceReaderTests(unittest.TestCase):
    def test_preview_uses_opening_text_without_partial_words(self):
        self.assertEqual(source_preview('Apple shares rose.\n\n- Wedbush commentary'), 'Apple shares rose.…')
        self.assertEqual(source_preview('Apple shares rose sharply.', limit=16), 'Apple shares…')

    def test_news_sections_preserve_the_original_text(self):
        text = 'The stock moved after earnings.\n\nAnalyst views\n- Original analyst comment.\n\nOutlook\nOriginal outlook.'
        sections = news_sections(text)
        self.assertEqual([heading for heading, _ in sections], ['Overview', 'Analyst views', 'Outlook'])
        self.assertEqual(''.join(body for _, body in sections), text)

    def test_jump_changes_focus_without_changing_research_interval(self):
        state = {'start': '2026-01-05', 'end': '2026-03-31', 'scope': 'Selected interval',
                 'focus_date': '2026-03-31', 'focus': 'AAPL'}
        focus_filing_date(state, '2026-01-30')
        self.assertEqual(state, {'start': '2026-01-05', 'end': '2026-03-31', 'scope': 'Selected date',
                                 'focus_date': '2026-01-30', 'focus': 'AAPL'})
        previous = state.copy()
        with self.assertRaises(ValueError):
            focus_filing_date(state, '2026-04-01')
        self.assertEqual(state, previous)
