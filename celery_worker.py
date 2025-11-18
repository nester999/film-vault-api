from celery import Celery
import urllib.request
import os
import whisper
import re
from datetime import datetime
from xml.etree import ElementTree
from shared import MovieReference, extract_movies
import tempfile
import json

celery_app = Celery('tasks', broker='redis://localhost:6379/0', backend='redis://localhost:6379/0')

model = whisper.load_model("base")

@celery_app.task
def transcribe_audio_task(audio_url, episode_number):
    if not audio_url:
        return None
    try:
        with tempfile.NamedTemporaryFile(delete=False) as temp_audio_file:
            print(f"Downloading audio from {audio_url}")
            urllib.request.urlretrieve(audio_url, temp_audio_file.name)

            print("Transcribing audio...")
            result = model.transcribe(temp_audio_file.name)

            transcript = result['text']
            movies = [ref.to_dict() for ref in extract_movies(transcript)]

            output = {'transcript': transcript, 'movies': movies, 'episode_number': episode_number}

            with open(f'episode_{episode_number}_transcript.json', 'w') as f:
                json.dump(output, f)

            return output
    except Exception as e:
        print(f"Error transcribing audio: {str(e)}")
        return None
    finally:
        if os.path.exists(temp_audio_file.name):
            os.remove(temp_audio_file.name)
