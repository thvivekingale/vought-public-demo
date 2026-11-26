import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server

class YouTubeParsingTests(unittest.TestCase):
    def test_watch_url(self):
        self.assertEqual(server.youtube_ids('https://www.youtube.com/watch?v=dQw4w9WgXcQ')['video_id'], 'dQw4w9WgXcQ')

    def test_short_url(self):
        self.assertEqual(server.youtube_ids('https://youtu.be/dQw4w9WgXcQ?t=23')['video_id'], 'dQw4w9WgXcQ')

    def test_playlist_url(self):
        parsed = server.youtube_ids('https://www.youtube.com/playlist?list=PL1234567890')
        self.assertEqual(parsed['playlist_id'], 'PL1234567890')

    def test_mixed_video_and_playlist(self):
        parsed = server.youtube_ids('https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL1234567890')
        self.assertEqual(parsed['video_id'], 'dQw4w9WgXcQ')
        self.assertEqual(parsed['playlist_id'], 'PL1234567890')

    def test_reject_non_youtube(self):
        with self.assertRaises(ValueError):
            server.youtube_ids('https://example.com/watch?v=dQw4w9WgXcQ')

class TranscriptTests(unittest.TestCase):
    def test_vtt_timestamps(self):
        source = 'WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nHello this is a transcript.\n\n00:00:04.200 --> 00:00:05.600\nAnother segment is here.'
        text, segments = server.parse_transcript(source)
        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[0]['start'], 1.0)
        self.assertIn('Another segment', text)

    def test_plain_text(self):
        text, segments = server.parse_transcript('A plain transcript without timestamps.')
        self.assertEqual(len(segments), 1)
        self.assertIsNone(segments[0]['start'])
        self.assertIn('plain transcript', text)

    def test_empty_transcript_rejected(self):
        with self.assertRaises(ValueError):
            server.parse_transcript('   ')

class StudyPackTests(unittest.TestCase):
    def test_offline_pack_has_expected_shape(self):
        pack = server.offline_study_pack('Python is a programming language. Python supports reusable functions. Functions reduce repeated code. A list stores ordered values.')
        self.assertIn('summary', pack)
        self.assertEqual(pack['generation_mode'], 'offline-extractive')
        self.assertIsInstance(pack['flashcards'], list)
        self.assertIsInstance(pack['quiz'], list)

    def test_duration(self):
        self.assertEqual(server.iso_duration_seconds('PT1H2M3S'), 3723)
        self.assertEqual(server.iso_duration_seconds('PT45M'), 2700)

if __name__ == '__main__':
    unittest.main()
