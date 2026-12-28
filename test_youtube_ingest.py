"""Regression checks for the bounded downloader; no actual media fetched."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from youtube_ingest import build_download_command, classify_error, download_youtube_fragment, YoutubeDownloadError

class YoutubeIngestTests(unittest.TestCase):
    def test_command_preserves_range_and_limits(self):
        command=build_download_command("jNQXAC9IVRw",15,29,Path("/tmp/lab/input"))
        self.assertEqual(command[-1], "https://www.youtube.com/watch?v=jNQXAC9IVRw")
        self.assertEqual(command[command.index("--download-sections")+1],"*15-44")
        self.assertEqual(command[command.index("--js-runtimes")+1],"node")
        self.assertIn("+ba/b",command[command.index("-f")+1])
        self.assertEqual(command[command.index("--max-filesize")+1],"100M")
        self.assertEqual(command[command.index("-o")+1],"/tmp/lab/youtube.%(ext)s")
        self.assertIn("--no-playlist",command)
        for start,duration in [(-1,29),(0,1801),(0,0),(float("inf"),1)]:
            with self.assertRaises(ValueError): build_download_command("jNQXAC9IVRw",start,duration,Path("/tmp/input"))
        with self.assertRaises(ValueError): build_download_command("../invalid",0,15,Path("/tmp/input"))
    def test_error_categories(self):
        for message,expected in [
            ("ERROR: Sign in to confirm you're not a bot","access_required"),
            ("ERROR: This video is unavailable","unavailable"),
            ("ERROR: Requested format is not available","formats"),
            ("No supported JavaScript runtime could be found","runtime"),
            ("No supported JavaScript runtime could be found; Requested format is not available","runtime"),
            ("File is larger than max-filesize","size"),
            ("ERROR: HTTP Error 403: Forbidden","network"),
            ("ERROR: read timed out","timeout"),
            ("Video does not pass filter !is_live","live"),
        ]:
            self.assertEqual(classify_error(message.encode()),expected)
    def test_separate_streams_output(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"LAB_TOKEN":"test-only","OPENAI_API_KEY":"test-only"}):
            destination=Path(d)/"input"
            def run(command,**kwargs):
                self.assertNotIn("LAB_TOKEN",kwargs["env"])
                self.assertNotIn("OPENAI_API_KEY",kwargs["env"])
                self.assertEqual(kwargs["timeout"],180)
                file=Path(d)/"youtube.mkv"
                file.write_bytes(b"fixture")
                return subprocess.CompletedProcess(command,0,b"/tmp/youtube.mkv",b"")
            with patch("youtube_ingest.subprocess.run",side_effect=run):
                self.assertEqual(download_youtube_fragment("jNQXAC9IVRw",15,29,destination), destination)
                self.assertEqual(destination.read_bytes(),b"fixture")
                self.assertFalse((Path(d)/"youtube.mkv").exists())
    def test_failures(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"input"
            for error,code in [(subprocess.CalledProcessError(1,["yt-dlp"],stderr=b"ERROR: This video is unavailable"),"unavailable"),(subprocess.TimeoutExpired(["yt-dlp"],180),"timeout"),(FileNotFoundError(),"runtime")]:
                with patch("youtube_ingest.subprocess.run",side_effect=error), self.assertRaises(YoutubeDownloadError) as ctx:
                    download_youtube_fragment("jNQXAC9IVRw",0,20,dest)
                self.assertEqual(ctx.exception.code,code)
            with patch("youtube_ingest.subprocess.run",return_value=subprocess.CompletedProcess([],0,b"",b"")), self.assertRaises(YoutubeDownloadError) as ctx:
                download_youtube_fragment("jNQXAC9IVRw",0,20,dest)
            self.assertEqual(ctx.exception.code,"output")
    def test_size_guard(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"input"
            def run(command,**kwargs):
                (Path(d)/"youtube.webm").write_bytes(b"12345")
                return subprocess.CompletedProcess(command,0,b"",b"")
            with patch("youtube_ingest.MAX_BYTES",4),patch("youtube_ingest.subprocess.run",side_effect=run),self.assertRaises(YoutubeDownloadError) as ctx:
                download_youtube_fragment("jNQXAC9IVRw",0,20,dest)
            self.assertEqual(ctx.exception.code,"size")
if __name__ == "__main__": unittest.main()
